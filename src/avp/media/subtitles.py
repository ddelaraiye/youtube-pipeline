"""Subtitle pipeline (M4 directive §6).

STRICT timing policy: production-ready subtitle timing comes only from a
real timing source - transcription timestamps (faster-whisper, when actually
available), alignment output, imported timed tracks, or timings measured from
the audio assets themselves (muxed/derived from real audio durations).

Evenly distributing script text across the video is explicitly REFUSED
(timing_source="estimated" raises SubtitleTimingError; a track can never be
flagged timing_verified without a valid source).

faster-whisper is ASSESSED (media.inspection.transcription_backend) but is
NOT a dependency: when absent, callers must supply measured/imported timing.

Outputs: deterministic SRT or WebVTT documents; subtitle tracks are
registered as SUBTITLE assets through the M1 asset registry.
"""
from __future__ import annotations

import sqlite3

from avp import errors
from avp.db import utc_now_iso
from avp.events import record_event
from avp.ids import new_id
from avp.media.inspection import transcription_backend
from avp.repos import AssetsRepo

VALID_TIMING_SOURCES = {"transcription", "alignment", "manual_imported", "muxed"}
REFUSED_TIMING_SOURCES = {"estimated"}
SUBTITLE_FORMATS = {"srt", "vtt"}


def _fmt_ts(seconds: float, vtt: bool) -> str:
    ms = int(round(max(seconds, 0.0) * 1000))
    h, rem = divmod(ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms2 = divmod(rem, 1000)
    sep = "." if vtt else ","
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms2:03d}"


def build_subtitle_document(cues: list[dict], *, fmt: str = "srt") -> str:
    """Deterministic SRT/WebVTT text from timed cues. Each cue:
    {start_seconds, end_seconds, text, scene_id?, shot_id?}.
    Overlapping/invalid cues are rejected with actionable errors."""
    if fmt not in SUBTITLE_FORMATS:
        raise errors.InvalidStateValueError(
            f"subtitle format must be one of {sorted(SUBTITLE_FORMATS)}")
    problems = []
    ordered = sorted(cues, key=lambda c: (float(c["start_seconds"]),
                                          float(c["end_seconds"])))
    for i, c in enumerate(ordered):
        if not str(c.get("text") or "").strip():
            problems.append(f"cue {i + 1}: empty text")
        if float(c["end_seconds"]) <= float(c["start_seconds"]):
            problems.append(
                f"cue {i + 1}: end {c['end_seconds']} <= start {c['start_seconds']}")
    for a, b in zip(ordered, ordered[1:]):
        if float(b["start_seconds"]) < float(a["end_seconds"]) - 1e-6:
            problems.append(
                f"cue overlap: '{a['text'][:24]}' and '{b['text'][:24]}' overlap at"
                f" {b['start_seconds']}")
    if problems:
        raise errors.SubtitleTimingError(
            "invalid subtitle cues: " + "; ".join(problems[:5]))
    blocks = []
    for i, c in enumerate(ordered, start=1):
        note = ""
        if c.get("scene_id"):
            note = f"  <!-- {c['scene_id']}" + (f"/{c['shot_id']}" if c.get("shot_id") else "") + " -->"
        if fmt == "srt":
            body = (f"{i}\n{_fmt_ts(c['start_seconds'], False)} --> "
                    f"{_fmt_ts(c['end_seconds'], False)}\n{c['text'].strip()}\n")
        else:
            body = (f"{i}\n{_fmt_ts(c['start_seconds'], True)} --> "
                    f"{_fmt_ts(c['end_seconds'], True)}\n{c['text'].strip()}\n"
                    + (note + "\n" if note else ""))
        blocks.append(body)
    if fmt == "vtt":
        return "WEBVTT\n\n" + "\n".join(blocks)
    return "\n".join(blocks)


def verify_timing_source(cues: list[dict] | None, timing_source: str) -> dict:
    """Policy check (§6): returns a verdict dict the caller stores on the
    subtitle_tracks row. estimated timing is refused outright."""
    if timing_source in REFUSED_TIMING_SOURCES:
        raise errors.SubtitleTimingError(
            "evenly-distributed/estimated timing is not a valid timing source;"
            " use transcription, alignment, manual_imported or muxed timing"
            " derived from real audio")
    if timing_source not in VALID_TIMING_SOURCES:
        raise errors.InvalidStateValueError(
            f"timing_source must be one of {sorted(VALID_TIMING_SOURCES)}")
    if not cues:
        return {"timing_source": timing_source, "timing_verified": 0,
                "reason": "no cues supplied"}
    return {"timing_source": timing_source, "timing_verified": 1,
            "cue_count": len(cues),
            "first_start": float(cues[0]["start_seconds"]),
            "last_end": float(cues[-1]["end_seconds"])}


def cues_from_measured_audio(segments: list[dict]) -> list[dict]:
    """Build cues from MEASURED audio segment durations (muxed timing):
    each segment {text, duration_seconds, start_offset_seconds?} - durations
    must come from real audio objects (e.g. the narration WAV's actual
    length), never from text-length estimates."""
    cues, cursor = [], 0.0
    for seg in segments:
        dur = float(seg["duration_seconds"])
        if dur <= 0:
            raise errors.SubtitleTimingError(
                "measured segment duration must be > 0 (got %.3f)" % dur)
        start = float(seg.get("start_offset_seconds", cursor))
        cues.append({"start_seconds": round(start, 3),
                     "end_seconds": round(start + dur, 3),
                     "text": seg["text"], "scene_id": seg.get("scene_id"),
                     "shot_id": seg.get("shot_id")})
        cursor = start + dur
    return cues


class SubtitleTrackRegistry:
    """Persists subtitle tracks (SUBTITLE assets + metadata rows)."""

    def __init__(self, conn: sqlite3.Connection, storage):
        self.conn = conn
        self.storage = storage
        self.assets = AssetsRepo(conn, storage)

    def register(self, job_id: str, *, document: str, fmt: str = "srt",
                 timing_source: str, cues: list[dict] | None = None,
                 language: str | None = None, file_name: str | None = None) -> dict:
        verdict = verify_timing_source(cues, timing_source)
        asset = self.assets.register(
            asset_type="SUBTITLE", job_id=job_id,
            file_name=file_name or f"subtitles_{new_id('sub')[:13]}.{fmt}",
            data=document.encode("utf-8"),
            mime_type="application/x-subrip" if fmt == "srt" else "text/vtt",
            license_metadata={"derived_from": "job dialogue/measured audio",
                              "format": fmt},
        )
        sid = new_id("subt")
        self.conn.execute(
            "INSERT INTO subtitle_tracks (subtitle_id, job_id, asset_id, format,"
            " timing_source, timing_verified, language, timing_json, created_at)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (sid, job_id, asset["asset_id"], fmt, verdict["timing_source"],
             verdict.get("timing_verified", 0), language,
             _json_dumps(verdict), utc_now_iso()))
        record_event(self.conn, operation="subtitle_register", outcome="SUCCEEDED",
                     job_id=job_id,
                     detail={"subtitle_id": sid, "format": fmt,
                             "timing_source": verdict["timing_source"],
                             "timing_verified": verdict.get("timing_verified", 0)})
        return self.get(sid)

    def get(self, subtitle_id: str) -> dict:
        row = self.conn.execute(
            "SELECT * FROM subtitle_tracks WHERE subtitle_id=?",
            (subtitle_id,)).fetchone()
        if row is None:
            raise errors.NotFoundError(f"subtitle track {subtitle_id!r} not found")
        d = dict(row)
        if d.get("timing_json"):
            import json as _json
            d["timing_json"] = _json.loads(d["timing_json"])
        return d

    def list(self, job_id: str) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM subtitle_tracks WHERE job_id=? ORDER BY created_at,"
            " subtitle_id", (job_id,)).fetchall()
        out = []
        for row in rows:
            d = dict(row)
            if d.get("timing_json"):
                import json as _json
                d["timing_json"] = _json.loads(d["timing_json"])
            out.append(d)
        return out

    def latest_verified(self, job_id: str, *, burn_in: bool = True) -> dict | None:
        tracks = [t for t in self.list(job_id) if t["timing_verified"]]
        return ({**tracks[-1], "burn_in": burn_in} if tracks else None)


def _json_dumps(value) -> str:
    import json as _json
    return _json.dumps(value, ensure_ascii=False, sort_keys=True)
