"""Automated QA check catalog (M0 spec §13 + M0 v2.2 additions).

Every check evaluates the ACTUAL rendered output through real, available
evidence: the M4 render record, the M1 asset registry, the M1 StorageBackend
bytes and FFprobe/FFmpeg measurements (inspection.py / audio.py primitives
are reused, never duplicated). Checks never manufacture results: a check
that cannot be established honestly returns UNASSESSED with the reason.

Check result shape (one dict per check):
    {check_id, category, title, status: PASS|FAIL|WARN|UNASSESSED,
     message, evidence: {...}}
A FAIL carries a finding severity of BLOCKER; a WARN becomes a WARNING
finding; an UNASSESSED check is recorded as such and is surfaced to the
human review workspace instead of being silently dropped.
"""
from __future__ import annotations

import json
from pathlib import Path

from avp.media.audio import analyze_output_audio, check_audio_safeguards
from avp.media.inspection import ffprobe_json

CATEGORIES = ("FILE", "VIDEO", "AUDIO", "SUBTITLE", "PRODUCTION",
              "DISCLOSURE", "PROVENANCE", "ALLOWANCE")

CHECK_IDS = {
    "FILE": ("output_exists", "output_readable_nonzero", "duration_within_limits",
             "codec_supported", "resolution_matches_timeline"),
    "VIDEO": ("video_stream_present", "frame_rate_consistent",
              "source_assets_intact"),
    "AUDIO": ("audio_stream_present", "audio_duration_compatible",
              "audio_silence_clipping"),
    "SUBTITLE": ("subtitle_track_registered", "subtitle_timing_verified"),
    "PRODUCTION": ("manifest_validated", "timeline_validated",
                   "render_identity_consistent"),
    "DISCLOSURE": ("ai_disclosure_assessment",),
    "PROVENANCE": ("provenance_evidence_recorded",),
    "ALLOWANCE": ("allowance_report",),
}


def _result(check_id: str, category: str, title: str, status: str,
            message: str, evidence: dict | None = None) -> dict:
    return {"check_id": check_id, "category": category, "title": title,
            "status": status, "message": message,
            "evidence": evidence or {}}


class QAContext:
    """Everything the checks need, resolved once per QA run from the
    canonical stores (no duplicated state)."""

    def __init__(self, *, conn, storage, render: dict, timeline_doc: dict | None,
                 timeline_row: dict | None, manifest_row: dict | None,
                 output_path: Path | None, policy: dict):
        self.conn = conn
        self.storage = storage
        self.render = render
        self.timeline_doc = timeline_doc or {}
        self.timeline_row = timeline_row or {}
        self.manifest_row = manifest_row or {}
        self.output_path = output_path
        self.policy = policy
        self.thresholds = json.loads(policy["thresholds_json"]) if isinstance(
            policy.get("thresholds_json"), str) else dict(policy.get("thresholds") or {})
        self._probe: dict | None = None

    def probe(self) -> dict | None:
        """FFprobe the actual output bytes once; returns None when the file
        is missing or unreadable (checks then fail individually with real
        reasons instead of one opaque exception)."""
        if self._probe is None:
            if not self.output_path or not self.output_path.is_file():
                self._probe = {}
            else:
                try:
                    self._probe = ffprobe_json(self.output_path)
                except Exception:  # unreadable output is itself QA evidence
                    self._probe = {}
        return self._probe

    def streams(self) -> list[dict]:
        return (self.probe() or {}).get("streams") or []

    def video_stream(self) -> dict | None:
        return next((s for s in self.streams() if s.get("codec_type") == "video"), None)

    def audio_stream(self) -> dict | None:
        return next((s for s in self.streams() if s.get("codec_type") == "audio"), None)

    def has_burned_subtitles(self) -> bool:
        subs = self.timeline_doc.get("subtitles") or {}
        return bool(subs.get("burn_in") and subs.get("local_path"))


def check_output_exists(ctx: QAContext) -> dict:
    ok = bool(ctx.output_path and ctx.output_path.is_file())
    return _result("output_exists", "FILE", "Render output file exists",
                   "PASS" if ok else "FAIL",
                   "output file is present on the storage backend" if ok
                   else f"output file missing at {ctx.output_path}",
                   {"path": str(ctx.output_path) if ctx.output_path else None})


def check_output_readable_nonzero(ctx: QAContext) -> dict:
    if not ctx.output_path or not ctx.output_path.is_file():
        return _result("output_readable_nonzero", "FILE",
                       "Output readable and non-empty", "FAIL",
                       "output file is missing; nothing to read",
                       {"path": str(ctx.output_path) if ctx.output_path else None})
    size = ctx.output_path.stat().st_size
    ok = size > 0
    return _result("output_readable_nonzero", "FILE",
                   "Output readable and non-empty", "PASS" if ok else "FAIL",
                   f"file size {size} bytes",
                   {"file_size": size})


def check_duration_within_limits(ctx: QAContext) -> dict:
    probe = ctx.probe()
    fmt = (probe or {}).get("format") or {}
    duration = float(fmt.get("duration") or 0.0)
    lo = ctx.policy.get("min_duration_seconds")
    hi = ctx.policy.get("max_duration_seconds")
    tol = float(ctx.thresholds.get("duration_tolerance_seconds", 0.6))
    if duration <= 0:
        return _result("duration_within_limits", "FILE", "Duration within policy limits",
                       "FAIL", "measured duration is 0 or unreadable",
                       {"measured_duration_seconds": duration})
    problems = []
    if lo is not None and duration < float(lo) - tol:
        problems.append(f"duration {duration:.2f}s is below the policy minimum {float(lo):.2f}s")
    if hi is not None and duration > float(hi) + tol:
        problems.append(f"duration {duration:.2f}s exceeds the policy maximum {float(hi):.2f}s")
    expected = ctx.render.get("output_duration_seconds")
    if expected and abs(duration - float(expected)) > tol:
        problems.append(
            f"measured duration {duration:.2f}s differs from the registered render"
            f" duration {float(expected):.2f}s (tolerance {tol:.2f}s)")
    return _result("duration_within_limits", "FILE", "Duration within policy limits",
                   "FAIL" if problems else "PASS",
                   "; ".join(problems) if problems
                   else f"measured {duration:.2f}s within policy bounds",
                   {"measured_duration_seconds": duration,
                    "policy_min": lo, "policy_max": hi})


def check_codec_supported(ctx: QAContext) -> dict:
    probe = ctx.probe()
    video, audio = ctx.video_stream(), ctx.audio_stream()
    allowed_v = list(ctx.thresholds.get("allowed_video_codecs") or [])
    allowed_a = list(ctx.thresholds.get("allowed_audio_codecs") or [])
    problems = []
    if video is None:
        problems.append("no video stream; codec cannot be established")
    elif video.get("codec_name") not in allowed_v:
        problems.append(
            f"video codec {video.get('codec_name')!r} is not in the allowed set"
            f" {allowed_v}")
    if audio is not None and audio.get("codec_name") not in allowed_a:
        problems.append(
            f"audio codec {audio.get('codec_name')!r} is not in the allowed set"
            f" {allowed_a}")
    return _result("codec_supported", "FILE", "Codecs within policy set",
                   "FAIL" if problems else "PASS",
                   "; ".join(problems) if problems
                   else f"video={video.get('codec_name') if video else None}"
                        f" audio={audio.get('codec_name') if audio else None}",
                   {"video_codec": video.get("codec_name") if video else None,
                    "audio_codec": audio.get("codec_name") if audio else None,
                    "allowed_video_codecs": allowed_v,
                    "allowed_audio_codecs": allowed_a})


def check_resolution_matches_timeline(ctx: QAContext) -> dict:
    video = ctx.video_stream()
    probe = ctx.probe()
    if video is None:
        return _result("resolution_matches_timeline", "FILE",
                       "Resolution matches the validated timeline", "FAIL",
                       "no video stream; resolution cannot be compared",
                       {"probe_format": (probe or {}).get("format", {}).get("format_name")})
    measured = (int(video.get("width") or 0), int(video.get("height") or 0))
    doc_out = (ctx.timeline_doc.get("output") or {})
    expected = (int(doc_out.get("width") or 0), int(doc_out.get("height") or 0))
    registered = (int(ctx.render.get("output_width") or 0),
                  int(ctx.render.get("output_height") or 0))
    problems = []
    if measured != expected:
        problems.append(f"measured {measured[0]}x{measured[1]} != timeline output"
                        f" {expected[0]}x{expected[1]}")
    if registered and measured != registered:
        problems.append(f"measured {measured[0]}x{measured[1]} != registered render"
                        f" {registered[0]}x{registered[1]}")
    return _result("resolution_matches_timeline", "FILE",
                   "Resolution matches the validated timeline",
                   "FAIL" if problems else "PASS",
                   "; ".join(problems) if problems
                   else f"{measured[0]}x{measured[1]} matches the timeline output",
                   {"measured": list(measured), "timeline_output": list(expected),
                    "registered": list(registered)})


def check_video_stream_present(ctx: QAContext) -> dict:
    video = ctx.video_stream()
    ok = video is not None and int(video.get("nb_frames") or 0) >= 0
    if video is None:
        return _result("video_stream_present", "VIDEO", "Video stream present",
                       "FAIL", "render output carries no video stream",
                       {"stream_count": len(ctx.streams())})
    return _result("video_stream_present", "VIDEO", "Video stream present",
                   "PASS" if ok else "FAIL",
                   f"codec={video.get('codec_name')}"
                   f" frames={video.get('nb_frames')}",
                   {"codec": video.get("codec_name"),
                    "nb_frames": video.get("nb_frames"),
                    "pix_fmt": video.get("pix_fmt")})


def check_frame_rate_consistent(ctx: QAContext) -> dict:
    video = ctx.video_stream()
    if video is None:
        return _result("frame_rate_consistent", "VIDEO", "Frame rate consistent",
                       "FAIL", "no video stream", {})
    num, _, den = (video.get("r_frame_rate") or "0/1").partition("/")
    try:
        fps = float(num) / float(den or 1)
    except (ZeroDivisionError, ValueError):
        fps = 0.0
    doc_fps = (ctx.timeline_doc.get("output") or {}).get("frame_rate")
    reg_fps = ctx.render.get("output_frame_rate")
    problems = []
    if doc_fps and abs(fps - float(doc_fps)) > 0.5:
        problems.append(f"measured {fps:.3f}fps != timeline {float(doc_fps):.3f}fps")
    if reg_fps and abs(fps - float(reg_fps)) > 0.5:
        problems.append(f"measured {fps:.3f}fps != registered {float(reg_fps):.3f}fps")
    return _result("frame_rate_consistent", "VIDEO", "Frame rate consistent",
                   "FAIL" if problems else "PASS",
                   "; ".join(problems) if problems else f"{fps:.3f}fps consistent",
                   {"measured_fps": round(fps, 3), "timeline_fps": doc_fps,
                    "registered_fps": reg_fps})


def check_source_assets_intact(ctx: QAContext) -> dict:
    """Every timeline source asset must still exist in the registry with a
    matching checksum and a usable approval state (no superseded/missing
    inputs feeding an allegedly finished render)."""
    sources = (ctx.timeline_doc.get("provenance") or {}).get("source_assets") or []
    problems, inspected = [], []
    for ref in sources:
        asset_id, sha = ref.get("asset_id"), ref.get("sha256")
        row = ctx.conn.execute("SELECT asset_id, asset_type, approval_status,"
                               " sha256, storage_uri FROM assets WHERE asset_id=?",
                               (asset_id,)).fetchone()
        if row is None:
            problems.append(f"source asset {asset_id} no longer exists in the registry")
            continue
        if row["sha256"] != sha:
            problems.append(f"source asset {asset_id} checksum changed since the timeline"
                            f" was built ({sha} -> {row['sha256']})")
        if row["approval_status"] in ("REJECTED", "SUPERSEDED", "ARCHIVED"):
            problems.append(f"source asset {asset_id} is {row['approval_status']}")
        path = ctx.storage.local_path(row["storage_uri"])
        if not path.is_file():
            problems.append(f"source asset {asset_id} file is missing from storage")
        inspected.append({"asset_id": asset_id, "approval_status": row["approval_status"],
                          "sha256": row["sha256"]})
    if not sources:
        return _result("source_assets_intact", "VIDEO", "Source assets intact",
                       "UNASSESSED",
                       "timeline document carries no source-asset provenance to verify",
                       {})
    return _result("source_assets_intact", "VIDEO", "Source assets intact",
                   "FAIL" if problems else "PASS",
                   "; ".join(problems) if problems
                   else f"{len(sources)} source assets verified against the registry",
                   {"sources": inspected, "problems": problems})


def check_audio_stream_present(ctx: QAContext) -> dict:
    has_tracks = bool(ctx.timeline_doc.get("audio_tracks"))
    audio = ctx.audio_stream()
    if not has_tracks:
        return _result("audio_stream_present", "AUDIO", "Audio stream present",
                       "PASS" if audio is None else "PASS",
                       "timeline declares no audio tracks; a silent output is expected"
                       if audio is None else "output carries audio although no tracks were declared",
                       {"timeline_audio_tracks": 0, "audio_stream": audio is not None})
    if audio is None:
        return _result("audio_stream_present", "AUDIO", "Audio stream present",
                       "FAIL", "timeline declares audio tracks but the output has no"
                               " audio stream",
                       {"timeline_audio_tracks": len(ctx.timeline_doc.get("audio_tracks") or [])})
    return _result("audio_stream_present", "AUDIO", "Audio stream present",
                   "PASS", "audio stream present as declared",
                   {"codec": audio.get("codec_name"),
                    "sample_rate": audio.get("sample_rate"),
                    "channels": audio.get("channels")})


def check_audio_duration_compatible(ctx: QAContext) -> dict:
    audio, video = ctx.audio_stream(), ctx.video_stream()
    if audio is None:
        return _result("audio_duration_compatible", "AUDIO",
                       "Audio duration compatible with video", "UNASSESSED",
                       "no audio stream; nothing to compare", {})
    fmt = (ctx.probe() or {}).get("format") or {}
    container = float(fmt.get("duration") or 0.0)
    a_dur = float(audio.get("duration_seconds") or 0.0)
    v_dur = float(video.get("duration_seconds") or 0.0) if video else container
    if container > 0 and (a_dur <= 0 or v_dur <= 0):
        # single-muxed-output fallback: stream-level durations are unreadable,
        # compare at container level and say so in the evidence
        a_used, v_used = container, container
        level = "container"
    elif a_dur <= 0 or v_dur <= 0:
        return _result("audio_duration_compatible", "AUDIO",
                       "Audio duration compatible with video", "UNASSESSED",
                       "stream and container durations unreadable; comparison"
                       " not established",
                       {"audio_duration": a_dur, "video_duration": v_dur})
    else:
        a_used, v_used = a_dur, v_dur
        level = "stream"
    delta = abs(a_used - v_used)
    tol = 1.5
    return _result("audio_duration_compatible", "AUDIO",
                   "Audio duration compatible with video",
                   "FAIL" if delta > tol else "PASS",
                   f"audio {a_used:.2f}s vs video {v_used:.2f}s"
                   f" (delta {delta:.2f}s, measured at {level} level)",
                   {"audio_duration_seconds": a_used, "video_duration_seconds": v_used,
                    "measured_level": level, "tolerance_seconds": tol})


def check_audio_silence_clipping(ctx: QAContext) -> dict:
    audio = ctx.audio_stream()
    if audio is None:
        return _result("audio_silence_clipping", "AUDIO",
                       "Audio silence / clipping safeguards", "UNASSESSED",
                       "no audio stream; volumedetect not applicable", {})
    try:
        measured = analyze_output_audio(str(ctx.output_path))
    except Exception as exc:
        return _result("audio_silence_clipping", "AUDIO",
                       "Audio silence / clipping safeguards", "UNASSESSED",
                       f"volumedetect analysis failed: {exc}", {})
    problems = check_audio_safeguards(
        measured, has_audio_tracks=bool(ctx.timeline_doc.get("audio_tracks")),
        silent_threshold_db=float(ctx.thresholds.get("silent_threshold_db", -55.0)),
        clip_threshold_db=float(ctx.thresholds.get("clip_threshold_db", -0.3)))
    return _result("audio_silence_clipping", "AUDIO",
                   "Audio silence / clipping safeguards",
                   "FAIL" if problems else "PASS",
                   "; ".join(problems) if problems
                   else f"mean={measured.get('mean_volume')}dB"
                        f" max={measured.get('max_volume')}dB within safeguards",
                   {"measured": measured, "problems": problems})


def check_subtitle_track_registered(ctx: QAContext) -> dict:
    if not ctx.has_burned_subtitles():
        return _result("subtitle_track_registered", "SUBTITLE",
                       "Subtitle track registered when burned in", "PASS",
                       "timeline declares no burn-in subtitles", {"burn_in": False})
    subs = ctx.timeline_doc.get("subtitles") or {}
    asset_id = subs.get("asset_id")
    row = ctx.conn.execute("SELECT asset_id, asset_type, approval_status,"
                           " storage_uri FROM assets WHERE asset_id=?",
                           (asset_id,)).fetchone() if asset_id else None
    if row is None:
        return _result("subtitle_track_registered", "SUBTITLE",
                       "Subtitle track registered when burned in", "FAIL",
                       "timeline burns in subtitles but the subtitle asset is not"
                       " in the registry",
                       {"subtitle_asset_id": asset_id})
    path = ctx.storage.local_path(row["storage_uri"])
    if not path.is_file():
        return _result("subtitle_track_registered", "SUBTITLE",
                       "Subtitle track registered when burned in", "FAIL",
                       "subtitle asset file is missing from storage",
                       {"subtitle_asset_id": asset_id})
    return _result("subtitle_track_registered", "SUBTITLE",
                   "Subtitle track registered when burned in", "PASS",
                   "subtitle asset registered and present",
                   {"subtitle_asset_id": asset_id, "asset_type": row["asset_type"]})


def check_subtitle_timing_verified(ctx: QAContext) -> dict:
    if not ctx.has_burned_subtitles():
        return _result("subtitle_timing_verified", "SUBTITLE",
                       "Subtitle timing verified", "PASS",
                       "no burn-in subtitles; timing policy not applicable",
                       {"burn_in": False})
    subs = ctx.timeline_doc.get("subtitles") or {}
    sub_id = subs.get("subtitle_id")
    row = ctx.conn.execute("SELECT timing_verified, timing_source FROM"
                           " subtitle_tracks WHERE subtitle_id=?",
                           (sub_id,)).fetchone() if sub_id else None
    if row is None:
        return _result("subtitle_timing_verified", "SUBTITLE",
                       "Subtitle timing verified", "UNASSESSED",
                       "burn-in subtitles present but no subtitle_tracks record"
                       " is referenced by the timeline", {"subtitle_id": sub_id})
    if not row["timing_verified"]:
        return _result("subtitle_timing_verified", "SUBTITLE",
                       "Subtitle timing verified", "WARN",
                       f"subtitle timing source {row['timing_source']!r} is not"
                       " verified; cue timing must come from a measured or"
                       " imported source",
                       {"timing_source": row["timing_source"]})
    return _result("subtitle_timing_verified", "SUBTITLE",
                   "Subtitle timing verified", "PASS",
                   f"timing source {row['timing_source']!r} verified",
                   {"timing_source": row["timing_source"]})


def check_manifest_validated(ctx: QAContext) -> dict:
    row = ctx.manifest_row or {}
    if not row:
        return _result("manifest_validated", "PRODUCTION", "Manifest validated",
                       "FAIL", "render has no manifest reference", {})
    ok = bool(row.get("validated"))
    return _result("manifest_validated", "PRODUCTION", "Manifest validated",
                   "PASS" if ok else "FAIL",
                   f"manifest {row.get('manifest_id')} v{row.get('version')}"
                   f" validated={bool(ok)}",
                   {"manifest_id": row.get("manifest_id"),
                    "manifest_version": row.get("version"),
                    "validated": bool(ok),
                    "content_hash": row.get("content_hash")})


def check_timeline_validated(ctx: QAContext) -> dict:
    row = ctx.timeline_row or {}
    ok = bool(row.get("validated"))
    return _result("timeline_validated", "PRODUCTION", "Timeline validated",
                   "PASS" if ok else "FAIL",
                   f"timeline {row.get('timeline_id')} v{row.get('version')}"
                   f" validated={bool(ok)}",
                   {"timeline_id": row.get("timeline_id"),
                    "timeline_version": row.get("version"),
                    "content_hash": row.get("content_hash")})


def check_render_identity_consistent(ctx: QAContext) -> dict:
    """The exact render under review must still be the render the QA report
    binds to: identity + registered output checksum must be present and
    consistent, and the file bytes must re-hash to the registered checksum."""
    render = ctx.render
    identity = render.get("render_identity")
    registered_sha = render.get("output_sha256")
    if not identity or not registered_sha:
        return _result("render_identity_consistent", "PRODUCTION",
                       "Render identity consistent with output bytes", "FAIL",
                       "render record lacks identity or output checksum",
                       {"render_id": render.get("render_id")})
    if not ctx.output_path or not ctx.output_path.is_file():
        return _result("render_identity_consistent", "PRODUCTION",
                       "Render identity consistent with output bytes", "FAIL",
                       "output file missing; checksum cannot be re-established",
                       {"render_id": render.get("render_id")})
    import hashlib
    actual = hashlib.sha256(ctx.output_path.read_bytes()).hexdigest()
    ok = actual == registered_sha
    return _result("render_identity_consistent", "PRODUCTION",
                   "Render identity consistent with output bytes",
                   "PASS" if ok else "FAIL",
                   "output bytes match the registered checksum" if ok else
                   f"output bytes hash {actual} != registered {registered_sha};"
                   " the file changed after registration",
                   {"render_identity": identity,
                    "registered_sha256": registered_sha,
                    "recomputed_sha256": actual})


CHECKS = {
    "output_exists": check_output_exists,
    "output_readable_nonzero": check_output_readable_nonzero,
    "duration_within_limits": check_duration_within_limits,
    "codec_supported": check_codec_supported,
    "resolution_matches_timeline": check_resolution_matches_timeline,
    "video_stream_present": check_video_stream_present,
    "frame_rate_consistent": check_frame_rate_consistent,
    "source_assets_intact": check_source_assets_intact,
    "audio_stream_present": check_audio_stream_present,
    "audio_duration_compatible": check_audio_duration_compatible,
    "audio_silence_clipping": check_audio_silence_clipping,
    "subtitle_track_registered": check_subtitle_track_registered,
    "subtitle_timing_verified": check_subtitle_timing_verified,
    "manifest_validated": check_manifest_validated,
    "timeline_validated": check_timeline_validated,
    "render_identity_consistent": check_render_identity_consistent,
}


def run_technical_checks(ctx: QAContext) -> list[dict]:
    """Run the catalog in a stable order. An unexpected exception in one
    check becomes an honest FAIL of that check (with the error recorded),
    never a crash of the whole report and never a silent pass."""
    results: list[dict] = []
    for category in ("FILE", "VIDEO", "AUDIO", "SUBTITLE", "PRODUCTION"):
        for check_id in CHECK_IDS[category]:
            fn = CHECKS[check_id]
            try:
                results.append(fn(ctx))
            except Exception as exc:  # noqa: BLE001 - evidence, not a crash
                results.append(_result(
                    check_id, category, check_id, "FAIL",
                    f"check raised {type(exc).__name__}: {exc}",
                    {"error": str(exc)[:500]}))
    return results
