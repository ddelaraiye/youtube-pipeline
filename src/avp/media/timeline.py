"""Versioned timeline documents built from validated manifests (M4 §4).

The timeline is a structured, deterministic JSON document - never a hand
assembled FFmpeg command. It is built ONLY from a validated manifest version
plus registered assets; every element records its source asset (id + sha256),
so dependencies are explicit and invalidation (§9) is computable.

Determinism: the document contains no volatile fields; its canonical JSON
hash (timeline content hash) is stable for the same inputs.

Document shape (timeline_schema_version "1.0"):
  output        width/height/fps/codecs/pixel format/audio config
  scenes[]      ordered, each with ordered shots[] (asset ref, in/out point,
                duration, transition) and per-scene subtitle cues ref
  audio_tracks[] narration/dialogue/music/ambience/sfx/native with start,
                duration, volume_db, fades
  subtitles     track ref (srt/vtt asset), burn_in, timing verification
  totals        scenes/shots/duration
  provenance    flat asset dependency list (asset_id + sha256 per element)
"""
from __future__ import annotations

import hashlib
import json
import sqlite3

from avp import errors
from avp.db import utc_now_iso
from avp.events import record_event
from avp.ids import new_id
from avp.logging_setup import get_logger, log
from avp.media.audio import AudioPlan
from avp.repos import AssetsRepo, ManifestsRepo

log_ = get_logger("avp.media.timeline")

TIMELINE_SCHEMA_VERSION = "1.0"
TIMELINE_BUILD_STATES = {"PLANNING", "ASSET_PRODUCTION"}
AUDIO_KINDS = {"NARRATION", "DIALOGUE", "MUSIC", "AMBIENCE", "SFX", "NATIVE"}
TRANSITIONS = {"cut", "fade", "dissolve"}

_RESOLUTIONS = {"480p": (854, 480), "720p": (1280, 720), "1080p": (1920, 1080)}
_ASPECTS = {"16:9": (1280, 720), "9:16": (720, 1280), "1:1": (1080, 1080),
            "4:3": (1440, 1080)}

# output encoding defaults - configurable via Settings overrides (§7)
DEFAULT_OUTPUT = {
    "video_codec": "libx264", "video_quality_crf": 20, "video_preset": "medium",
    "audio_codec": "aac", "audio_bitrate": "160k", "audio_sample_rate": 48000,
    "pixel_format": "yuv420p", "normalize_audio_lufs": -16.0,
    "movflags": "+faststart",
}


def canonical_hash(value) -> str:
    text = json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()


def _output_geometry(profile_def: dict, manifest: dict) -> tuple[int, int, float]:
    rr = (manifest.get("render_requirements") or {})
    aspect = str(profile_def.get("aspect_ratio") or "").strip()
    if aspect in _ASPECTS:
        w, h = _ASPECTS[aspect]
    else:
        w, h = _RESOLUTIONS.get(str(rr.get("resolution") or "720p"), (1280, 720))
    fps = float(rr.get("fps") or profile_def.get("fps") or 30)
    return w, h, fps


class TimelineBuilder:
    """Builds a validated timeline document from a validated manifest."""

    def __init__(self, conn: sqlite3.Connection, storage):
        self.conn = conn
        self.storage = storage
        self.assets = AssetsRepo(conn, storage)
        self.manifests = ManifestsRepo(conn, storage)

    # -- public ------------------------------------------------------------
    def build(self, job_id: str, *, audio_plan: AudioPlan | None = None,
              subtitle_track: dict | None = None,
              output_overrides: dict | None = None) -> dict:
        """Resolve the job's latest VALIDATED manifest and build the document.
        audio_plan/subtitle_track come from the audio/subtitle pipelines
        (measured timing only); output_overrides tweak the output block."""
        manifest = self._validated_manifest(job_id)
        content = self._manifest_content(manifest)
        doc = self.build_document(
            manifest, content,
            audio_plan=audio_plan, subtitle_track=subtitle_track,
            output_overrides=output_overrides)
        return doc

    def build_document(self, manifest: dict, content: dict, *,
                       audio_plan: AudioPlan | None = None,
                       subtitle_track: dict | None = None,
                       output_overrides: dict | None = None) -> dict:
        job_id = manifest["job_id"]
        profile_def = self._profile_def(content)
        w, h, fps = _output_geometry(profile_def, content)
        output = {**DEFAULT_OUTPUT, "width": w, "height": h, "frame_rate": fps,
                  "total_duration_seconds": self._total_duration(content)}
        if output_overrides:
            unknown = set(output_overrides) - set(DEFAULT_OUTPUT) | {"width", "height", "frame_rate"}
            unknown = {k for k in unknown
                       if k not in DEFAULT_OUTPUT and k not in {"width", "height", "frame_rate"}}
            if unknown:
                raise errors.InvalidStateValueError(
                    f"unknown output overrides: {sorted(unknown)}")
            output.update(output_overrides)

        scenes_out, asset_refs = [], []
        for scene in content.get("scenes") or []:
            shots_out = []
            for shot in scene.get("shots") or []:
                asset_ref = self._shot_asset(job_id, scene, shot)
                asset_refs.append(asset_ref)
                dur = (shot.get("duration_seconds")
                       or shot.get("estimated_duration_seconds")
                       or asset_ref.get("duration_seconds") or 3.0)
                transition = shot.get("transition") or {"type": "cut", "duration_seconds": 0.0}
                if transition.get("type") not in TRANSITIONS:
                    raise errors.TimelineInvalidError(
                        f"unknown transition type {transition.get('type')!r} on shot"
                        f" {shot.get('shot_id')}",
                        errors=[{"object_type": "shot", "object_id": shot.get("shot_id"),
                                 "field": "transition.type"}])
                shots_out.append({
                    "shot_id": shot["shot_id"],
                    "sequence": len(shots_out) + 1,
                    "asset": asset_ref,
                    "in_point": round(float(shot.get("in_point") or 0.0), 3),
                    "out_point": round(float(shot.get("out_point") or
                                             (asset_ref.get("duration_seconds") or dur)), 3),
                    "duration_seconds": round(float(dur), 3),
                    "transition": {"type": transition["type"],
                                   "duration_seconds": float(transition.get("duration_seconds") or 0.0)},
                })
            scenes_out.append({
                "scene_id": scene["scene_id"],
                "sequence": scene.get("sequence", len(scenes_out) + 1),
                "narrative_purpose": scene.get("narrative_purpose"),
                "estimated_duration_seconds": scene.get("estimated_duration_seconds"),
                "shots": shots_out,
            })
        if not scenes_out or not any(s["shots"] for s in scenes_out):
            raise errors.TimelineInvalidError(
                "manifest has no shots to build a timeline from",
                errors=[{"object_type": "manifest",
                         "object_id": manifest.get("manifest_id"),
                         "field": "scenes"}])

        tracks = [t.to_doc() if hasattr(t, "to_doc") else t
                  for t in (audio_plan.tracks if audio_plan else [])]
        for t in tracks:
            asset_refs.append({"element": "audio_track", "track_id": t["track_id"],
                               "asset_id": t["asset_id"], "sha256": t["sha256"]})
        subs = None
        if subtitle_track:
            refs = self._subtitle_refs(subtitle_track)
            asset_refs.append({"element": "subtitles", "track_id": refs["track_id"],
                               "asset_id": refs["asset_id"], "sha256": refs["sha256"]})
            subs = refs

        doc = {
            "timeline_schema_version": TIMELINE_SCHEMA_VERSION,
            "job": {"job_id": job_id, "title": (content.get("job") or {}).get("title")},
            "manifest": {"manifest_id": manifest["manifest_id"],
                         "version": manifest["version"]},
            "output": output,
            "scenes": scenes_out,
            "audio_tracks": tracks,
            "subtitles": subs,
            "totals": {
                "scenes": len(scenes_out),
                "shots": sum(len(s["shots"]) for s in scenes_out),
                "duration_seconds": output["total_duration_seconds"],
            },
            "provenance": {"source_assets": asset_refs},
        }
        validate_timeline_document(doc)
        return doc

    # -- helpers -------------------------------------------------------------
    def _validated_manifest(self, job_id: str) -> dict:
        manifests = self.manifests.list(job_id)
        validated = [m for m in manifests if m["validated"]]
        if not validated:
            raise errors.TimelineInvalidError(
                "no validated manifest for this job; a timeline can only be"
                " built from a validated manifest",
                errors=[{"object_type": "job", "object_id": job_id,
                         "field": "manifests"}])
        latest = validated[-1]
        return {"manifest_id": latest["manifest_id"], "version": latest["version"],
                "job_id": job_id}

    def _manifest_content(self, manifest: dict) -> dict:
        row = self.manifests.get(manifest["job_id"], manifest["manifest_id"])
        raw = self.storage.read_bytes(row["content_uri"])
        return json.loads(raw.decode("utf-8"))

    def _profile_def(self, content: dict) -> dict:
        return ((content.get("profile") or {}).get("definition") or {})

    def _shot_asset(self, job_id: str, scene: dict, shot: dict) -> dict:
        """Resolve the shot's visual source asset. Precedence:
        1. manifest required_assets entries carrying an IMAGE/VIDEO asset_id;
        2. content_references attached to the shot/scene (SCENE_IMAGE/ASSET,
           the M2/M3 integration surface) - non-superseded visual assets.
        Missing/invalid sources are actionable errors (never silently skipped)."""
        candidates = [
            ra for ra in ((shot.get("required_assets") or [])
                          + (scene.get("required_assets") or []))
            if ra.get("asset_id")
            and ra.get("asset_type", ra.get("resolved_kind")) in ("IMAGE", "VIDEO")
        ]
        if not candidates:
            rows = self.conn.execute(
                "SELECT asset_id FROM content_references WHERE job_id=?"
                " AND (scene_id=? OR shot_id=?)"
                " AND reference_kind IN ('SCENE_IMAGE','ASSET')"
                " AND asset_id IS NOT NULL ORDER BY created_at, reference_id",
                (job_id, scene.get("scene_id"), shot.get("shot_id"))).fetchall()
            candidates = [{"asset_id": r["asset_id"]} for r in rows]
        if not candidates:
            raise errors.TimelineInvalidError(
                f"shot {shot.get('shot_id')} has no IMAGE/VIDEO source asset;"
                " register generated or imported media and attach it to the"
                " scene (content_references) before rendering",
                errors=[{"object_type": "shot", "object_id": shot.get("shot_id"),
                         "field": "required_assets"}])
        asset = None
        for cand in candidates:
            row = self.assets.get(cand["asset_id"])  # NotFound is actionable
            if row["asset_type"] not in ("IMAGE", "VIDEO"):
                continue
            if row.get("superseded_by"):
                continue
            if row["job_id"] != job_id:
                raise errors.TimelineInvalidError(
                    f"asset {row['asset_id']} belongs to a different job",
                    errors=[{"object_type": "shot", "object_id": shot.get("shot_id"),
                             "field": "required_assets"}])
            asset = row
            break
        if asset is None:
            raise errors.TimelineInvalidError(
                f"shot {shot.get('shot_id')} resolves to no live IMAGE/VIDEO"
                " asset (only non-visual or superseded candidates)",
                errors=[{"object_type": "shot", "object_id": shot.get("shot_id"),
                         "field": "required_assets"}])
        return self._asset_ref(asset, element="shot", element_id=shot.get("shot_id"))

    def _asset_ref(self, asset: dict, *, element: str, element_id) -> dict:
        path = self.storage.local_path(asset["storage_uri"])
        return {"element": element, "element_id": element_id,
                "asset_id": asset["asset_id"], "asset_type": asset["asset_type"],
                "sha256": asset["sha256"], "storage_uri": asset["storage_uri"],
                "local_path": str(path),
                "width": asset.get("width"), "height": asset.get("height"),
                "frame_rate": asset.get("frame_rate"),
                "duration_seconds": asset.get("duration_seconds")}

    def _subtitle_refs(self, track: dict) -> dict:
        asset = self.assets.get(track["asset_id"])
        return {"track_id": track.get("subtitle_id") or track.get("track_id"),
                "asset_id": asset["asset_id"], "sha256": asset["sha256"],
                "storage_uri": asset["storage_uri"],
                "local_path": str(self.storage.local_path(asset["storage_uri"])),
                "format": track.get("format") or "srt",
                "burn_in": bool(track.get("burn_in", True)),
                "timing_source": track.get("timing_source"),
                "timing_verified": bool(track.get("timing_verified"))}

    @staticmethod
    def _total_duration(content: dict) -> float:
        total = 0.0
        for scene in content.get("scenes") or []:
            for shot in scene.get("shots") or []:
                total += float(shot.get("estimated_duration_seconds")
                               or shot.get("duration_seconds") or 0.0)
        return round(total, 3)


def validate_timeline_document(doc: dict) -> None:
    """Structural + semantic validation (§4/§13). Raises TimelineInvalidError
    with actionable errors identifying object and field."""
    errs: list[dict] = []

    def err(code, object_type, object_id, field, message, fix, severity="error"):
        errs.append({"code": code, "object_type": object_type,
                     "object_id": object_id, "field": field, "message": message,
                     "fix": fix, "severity": severity})

    for key in ("timeline_schema_version", "job", "manifest", "output",
                "scenes", "totals", "provenance"):
        if doc.get(key) in (None, "", [], {}):
            err("TIMELINE_FIELD_MISSING", "timeline", doc.get("job", {}).get("job_id"),
                key, f"required timeline field {key!r} missing", "rebuild the timeline")
    if doc.get("timeline_schema_version") != TIMELINE_SCHEMA_VERSION:
        err("TIMELINE_SCHEMA_VERSION", "timeline", None,
            "timeline_schema_version",
            f"expected {TIMELINE_SCHEMA_VERSION}", "rebuild the timeline")
    output = doc.get("output") or {}
    for key in ("width", "height", "frame_rate"):
        if not output.get(key):
            err("OUTPUT_FIELD_MISSING", "timeline", None, f"output.{key}",
                f"output.{key} required", "set the output block explicitly")
    fps = output.get("frame_rate")
    if fps and not (0.1 <= float(fps) <= 120):
        err("INVALID_FRAME_RATE", "timeline", None, "output.frame_rate",
            f"frame rate {fps} outside 0.1-120", "use a sane frame rate")

    seen_shots, total = set(), 0.0
    prev_scene_seq = 0
    for scene in doc.get("scenes") or []:
        seq = scene.get("sequence") or 0
        if seq <= prev_scene_seq:
            err("SCENE_ORDER", "scene", scene.get("scene_id"), "sequence",
                f"scene sequence {seq} not ascending", "rebuild the timeline")
        prev_scene_seq = seq
        prev_shot_seq = 0
        for shot in scene.get("shots") or []:
            sid = shot.get("shot_id")
            if sid in seen_shots:
                err("DUPLICATE_SHOT", "shot", sid, "shot_id",
                    "shot id appears twice", "rebuild the timeline")
            seen_shots.add(sid)
            sseq = shot.get("sequence") or 0
            if sseq <= prev_shot_seq:
                err("SHOT_ORDER", "shot", sid, "sequence",
                    f"shot sequence {sseq} not ascending", "rebuild the timeline")
            prev_shot_seq = sseq
            asset = shot.get("asset") or {}
            if not asset.get("asset_id") or not asset.get("sha256"):
                err("SHOT_ASSET_UNRESOLVED", "shot", sid, "asset",
                    "shot source asset not resolved (id+sha256 required)",
                    "register the source asset and rebuild")
            dur = shot.get("duration_seconds") or 0
            if dur <= 0:
                err("NON_POSITIVE_DURATION", "shot", sid, "duration_seconds",
                    f"duration {dur} must be > 0", "fix the shot duration")
            if shot.get("in_point", 0) < 0 or (shot.get("out_point") or 0) < (shot.get("in_point") or 0):
                err("BAD_IN_OUT_POINTS", "shot", sid, "in_point/out_point",
                    f"in/out points {shot.get('in_point')}->{shot.get('out_point')} invalid",
                    "set 0 <= in_point <= out_point")
            total += float(dur or 0)
    if not seen_shots:
        err("NO_SHOTS", "timeline", None, "scenes",
            "timeline has no shots", "build from a manifest with shots")

    seen_tracks = set()
    for t in doc.get("audio_tracks") or []:
        tid = t.get("track_id")
        if tid in seen_tracks:
            err("DUPLICATE_TRACK", "audio_track", tid, "track_id",
                "track id appears twice", "rebuild the audio plan")
        seen_tracks.add(tid)
        if t.get("kind") not in AUDIO_KINDS:
            err("UNKNOWN_TRACK_KIND", "audio_track", tid, "kind",
                f"kind {t.get('kind')!r} not in {sorted(AUDIO_KINDS)}",
                "use a known track kind")
        if not t.get("asset_id") or not t.get("sha256"):
            err("TRACK_ASSET_UNRESOLVED", "audio_track", tid, "asset_id",
                "audio source asset not resolved", "register the audio asset")
        if float(t.get("volume_db") or 0) > 12:
            err("VOLUME_TOO_HIGH", "audio_track", tid, "volume_db",
                f"volume_db {t.get('volume_db')} risks clipping (max +12dB)",
                "reduce the track volume")
        start = float(t.get("start_seconds") or 0)
        if start < 0:
            err("NEGATIVE_START", "audio_track", tid, "start_seconds",
                "start must be >= 0", "clamp the track start")
        end = start + float(t.get("duration_seconds") or 0)
        if total and end > total + 0.05:
            err("TRACK_OVERRUNS_TIMELINE", "audio_track", tid, "duration_seconds",
                f"track ends at {end:.2f}s but timeline is {total:.2f}s",
                "trim the track to the timeline duration")
        fade_in = float(t.get("fade_in_seconds") or 0)
        fade_out = float(t.get("fade_out_seconds") or 0)
        tdur = float(t.get("duration_seconds") or 0)
        if fade_in + fade_out > tdur:
            err("FADES_EXCEED_TRACK", "audio_track", tid, "fade_*_seconds",
                f"fades {fade_in}+{fade_out}s exceed track duration {tdur}s",
                "shorten the fades")

    subs = doc.get("subtitles")
    if subs:
        if subs.get("format") not in ("srt", "vtt", "ass"):
            err("UNSUPPORTED_SUBTITLE_FORMAT", "subtitles", subs.get("track_id"),
                "format", f"format {subs.get('format')!r} unsupported",
                "use srt or vtt")
        if subs.get("burn_in") and not subs.get("timing_verified"):
            err("SUBTITLE_TIMING_UNVERIFIED", "subtitles", subs.get("track_id"),
                "timing_verified",
                "burn-in subtitles require a measured/imported timing source;"
                " estimated timing is refused (directive §6)",
                "attach measured timing or import a timed track")

    if errs:
        raise errors.TimelineInvalidError(
            f"timeline validation failed with {len(errs)} error(s)",
            errors=errs)
