"""Media inspection + compatibility validation (M4 directive §3).

FFprobe is the only source of truth about media objects; nothing is assumed
valid merely because it exists in the registry. `inspect_media` returns a
plain dict (format + streams); `validate_media` produces actionable errors
of the shape {code, object_id, field, message, fix, severity}.

Relevant types: images (single video stream, no audio), video (video stream,
optional audio), audio/music/sound effects (audio stream), subtitles (text
containers are inspected for size only - content lives in the SRT/VTT text).
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from avp import errors

FFPROBE = shutil.which("ffprobe")
FFMPEG = shutil.which("ffmpeg")

_DURATION_TOLERANCE = 0.35   # seconds; container rounding + stream start
_MAX_DIMENSION = 4096
_MAX_FPS, _MIN_FPS = 120.0, 0.1

# audio kinds must carry an audio stream; visual kinds a video stream
AUDIO_TYPES = {"AUDIO", "MUSIC", "SOUND_EFFECT"}
VISUAL_TYPES = {"IMAGE", "VIDEO", "THUMBNAIL", "GRAPHIC", "REFERENCE_IMAGE"}


class MediaTools:
    """Tool availability report (directive §12 transparency)."""

    @staticmethod
    def versions() -> dict:
        out = {"ffmpeg_path": FFMPEG, "ffprobe_path": FFPROBE,
               "ffmpeg_version": None, "ffprobe_version": None,
               "transcription_backend": None}
        for key, binary, flag in (("ffmpeg_version", FFMPEG, "-version"),
                                  ("ffprobe_version", FFPROBE, "-version")):
            if binary:
                try:
                    r = subprocess.run([binary, flag], capture_output=True,
                                       text=True, timeout=15)
                    out[key] = r.stdout.splitlines()[0].strip() if r.stdout else None
                except (OSError, subprocess.TimeoutExpired):
                    out[key] = None
        out["transcription_backend"] = transcription_backend()
        return out


def transcription_backend() -> dict:
    """Assess local transcription candidates WITHOUT making one a dependency.
    faster-whisper is the primary candidate; WhisperX stays deferred (§6)."""
    try:
        import faster_whisper  # noqa: F401  (optional; usually absent)
        return {"faster_whisper": {"available": True, "role": "optional local transcription"}}
    except ImportError:
        return {"faster_whisper": {
            "available": False,
            "role": "optional local transcription - NOT installed; not a prerequisite",
            "consequence": "subtitle timings must come from measured or imported sources"}}


def ffprobe_json(path: str | Path) -> dict:
    """Run ffprobe (JSON) with a timeout; map failures to actionable errors."""
    if not FFPROBE:
        raise errors.MediaInspectionError("ffprobe binary not found on PATH")
    p = Path(path)
    if not p.is_file():
        raise errors.NotFoundError(f"media file not found: {p.name}")
    try:
        r = subprocess.run(
            [FFPROBE, "-v", "error", "-print_format", "json",
             "-show_format", "-show_streams", str(p)],
            capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired as exc:
        raise errors.MediaInspectionError(f"ffprobe timed out on {p.name}") from exc
    if r.returncode != 0:
        detail = (r.stderr or "").strip().splitlines()
        raise errors.MediaInspectionError(
            f"ffprobe could not read {p.name}"
            + (f" ({detail[-1]})" if detail else ""))
    try:
        return json.loads(r.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise errors.MediaInspectionError(f"ffprobe returned unusable output for {p.name}") from exc


def inspect_media(path: str | Path, *, object_id: str | None = None) -> dict:
    """Full inspection: existence, container, codecs, duration, geometry,
    frame rate, pixel format, sample rate, channels, size, stream metadata."""
    probe = ffprobe_json(path)
    fmt = probe.get("format") or {}
    streams = probe.get("streams") or []
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    fps = None
    if video:
        num, _, den = (video.get("r_frame_rate") or "0/1").partition("/")
        try:
            fps = round(float(num) / float(den or 1), 3) if float(num) else None
        except (ZeroDivisionError, ValueError):
            fps = None
    return {
        "object_id": object_id,
        "path": Path(path).name,
        "container": fmt.get("format_name"),
        "container_long": fmt.get("format_long_name"),
        "duration_seconds": float(fmt["duration"]) if fmt.get("duration") else None,
        "file_size": int(fmt["size"]) if fmt.get("size") else None,
        "bit_rate": int(fmt["bit_rate"]) if fmt.get("bit_rate") else None,
        "video": None if not video else {
            "codec": video.get("codec_name"),
            "profile": video.get("profile"),
            "width": video.get("width"),
            "height": video.get("height"),
            "frame_rate": fps,
            "pix_fmt": video.get("pix_fmt"),
            "duration_seconds": (float(video["duration"])
                                 if video.get("duration") else None),
            "nb_frames": video.get("nb_frames"),
        },
        "audio": None if not audio else {
            "codec": audio.get("codec_name"),
            "sample_rate": int(audio["sample_rate"]) if audio.get("sample_rate") else None,
            "channels": audio.get("channels"),
            "channel_layout": audio.get("channel_layout"),
            "duration_seconds": (float(audio["duration"])
                                 if audio.get("duration") else None),
        },
        "stream_count": len(streams),
        "metadata": {k: v for k, v in (fmt.get("tags") or {}).items()},
    }


def validate_media(path: str | Path, *, asset: dict | None = None,
                   expect: str | None = None) -> list[dict]:
    """Compatibility validation (§3). `asset` is the registry row (dict);
    `expect` overrides the expected kind when the registry type is absent.
    Returns actionable errors; empty list = valid. Never raises for
    domain problems - the caller decides how hard to fail."""
    errs: list[dict] = []
    object_id = (asset or {}).get("asset_id") or Path(path).name
    kind = expect or (asset or {}).get("asset_type") or "OTHER"

    def err(code, field, message, fix, severity="error"):
        errs.append({"code": code, "object_id": object_id, "field": field,
                     "message": message, "fix": fix, "severity": severity})

    p = Path(path)
    if not p.is_file():
        err("MISSING_FILE", "storage_uri", f"registered object not found on disk: {p}",
            "re-register the asset or restore the storage object")
        return errs
    if p.stat().st_size == 0:
        err("EMPTY_FILE", "file_size", "object is 0 bytes", "re-register the asset")
        return errs
    try:
        info = inspect_media(p, object_id=object_id)
    except errors.AVPError as exc:
        err("CORRUPT_OR_UNREADABLE", "file",
            f"media inspection failed: {exc.detail}",
            "replace the asset; the bytes are not a readable media object")
        return errs

    streams = info["stream_count"]
    if streams == 0:
        err("NO_STREAMS", "streams", "no media streams found",
            "the object is not a media file; re-register correct bytes")
    v_probe = info["video"] or {}
    if v_probe and not (v_probe.get("width") and v_probe.get("height")):
        err("CORRUPT_OR_UNREADABLE", "width/height",
            "video stream reports zero dimensions (degenerate/corrupt object)",
            "replace the asset; the bytes are not a valid media object")

    if kind in AUDIO_TYPES:
        if not info["audio"]:
            err("MISSING_AUDIO_STREAM", "audio", f"{kind} asset has no audio stream",
                "register an audio object or fix the asset_type")
        if info["video"]:
            err("UNEXPECTED_VIDEO_STREAM", "video", f"{kind} asset carries a video stream",
                "register as VIDEO or strip the video stream")
    elif kind == "SUBTITLE":
        if streams == 0:
            pass  # already reported; subtitle assets may be plain text files
        if p.suffix.lower() not in (".srt", ".vtt", ".ass"):
            err("UNSUPPORTED_SUBTITLE_FORMAT", "file_name",
                f"subtitle container {p.suffix or '(none)'} not supported",
                "use srt or vtt (ass accepted for burn-in)")
    elif kind in VISUAL_TYPES:
        if not info["video"]:
            err("MISSING_VIDEO_STREAM", "video", f"{kind} asset has no video stream",
                "register the correct media object")
        if kind == "IMAGE" and info["audio"]:
            err("UNEXPECTED_AUDIO_STREAM", "audio", "image asset carries an audio stream",
                "register as VIDEO or remove the audio track")

    # geometry / rate sanity + registry cross-checks
    v = info["video"] or {}
    if v.get("width") and v["width"] > _MAX_DIMENSION or v.get("height") and v["height"] > _MAX_DIMENSION:
        err("DIMENSIONS_TOO_LARGE", "width/height",
            f"{v.get('width')}x{v.get('height')} exceeds {_MAX_DIMENSION}px",
            "transcode to a supported resolution first", severity="warning")
    if v.get("frame_rate") is not None and not (_MIN_FPS <= v["frame_rate"] <= _MAX_FPS):
        err("INVALID_FRAME_RATE", "frame_rate",
            f"frame rate {v['frame_rate']} outside {_MIN_FPS}-{_MAX_FPS}",
            "re-encode the asset with a sane frame rate")
    if asset:
        reg_dur = asset.get("duration_seconds")
        if reg_dur and info["duration_seconds"] is not None:
            delta = abs(info["duration_seconds"] - float(reg_dur))
            if delta > _DURATION_TOLERANCE:
                err("DURATION_MISMATCH", "duration_seconds",
                    f"container duration {info['duration_seconds']:.2f}s differs from"
                    f" registered {float(reg_dur):.2f}s by {delta:.2f}s",
                    "re-register the asset with its real duration")
        for reg_key, got_key in (("width", "width"), ("height", "height")):
            reg_v = asset.get(reg_key)
            if reg_v and v.get(got_key) and int(reg_v) != int(v[got_key]):
                err("DIMENSIONS_MISMATCH", reg_key,
                    f"registered {reg_key}={reg_v} but media shows {v[got_key]}",
                    "re-register with the actual media geometry")
        reg_fps = asset.get("frame_rate")
        if reg_fps and v.get("frame_rate") and abs(float(reg_fps) - v["frame_rate"]) > 0.5:
            err("FRAME_RATE_MISMATCH", "frame_rate",
                f"registered {reg_fps}fps but media shows {v['frame_rate']}fps",
                "re-register with the actual frame rate", severity="warning")
        reg_sha = asset.get("sha256")
        if reg_sha:
            import hashlib
            actual = hashlib.sha256(p.read_bytes()).hexdigest()
            if actual != reg_sha:
                err("CHECKSUM_MISMATCH", "sha256",
                    "file checksum differs from the registered checksum",
                    "the stored object was modified after registration;"
                    " re-register the original bytes")
    return errs
