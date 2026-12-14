"""M4 automated tests: media inspection + compatibility validation
(directive §13 categories 1-3)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from media_fixtures import make_mp4, make_png, make_wav  # noqa: E402

import pytest  # noqa: E402

from avp import errors
from avp.media.inspection import (  # noqa: E402
    MediaTools, inspect_media, transcription_backend, validate_media)


def test_inspect_png(tmp_path):
    p = tmp_path / "img.png"
    p.write_bytes(make_png(160, 90))
    info = inspect_media(p)
    assert info["container"] and "png" in info["container"]
    assert info["video"]["width"] == 160 and info["video"]["height"] == 90
    assert info["audio"] is None and info["stream_count"] == 1


def test_inspect_wav(tmp_path):
    p = tmp_path / "tone.wav"
    p.write_bytes(make_wav(0.8, freq=330))
    info = inspect_media(p)
    assert info["audio"]["codec"] == "pcm_s16le"
    assert info["audio"]["sample_rate"] == 48000
    assert 0.7 <= info["duration_seconds"] <= 0.9
    assert info["video"] is None


def test_inspect_mp4(tmp_path):
    p = tmp_path / "clip.mp4"
    p.write_bytes(make_mp4(0.5))
    info = inspect_media(p)
    assert info["video"]["codec"] == "h264"
    assert info["video"]["width"] == 320 and info["video"]["height"] == 180
    assert info["duration_seconds"] and 0.3 < info["duration_seconds"] < 0.8


def test_missing_file_is_actionable(tmp_path):
    with pytest.raises(errors.NotFoundError):
        inspect_media(tmp_path / "absent.png")


def test_corrupt_media_detected(tmp_path):
    p = tmp_path / "broken.png"
    p.write_bytes(b"this is not an image at all, just text bytes")
    errs = validate_media(p, asset={"asset_id": "asset_x", "asset_type": "IMAGE"})
    assert any(e["code"] == "CORRUPT_OR_UNREADABLE" for e in errs)
    assert all({"code", "object_id", "field", "message", "fix"} <= set(e)
               for e in errs)


def test_empty_file_detected(tmp_path):
    p = tmp_path / "empty.wav"
    p.write_bytes(b"")
    errs = validate_media(p, asset={"asset_id": "asset_y", "asset_type": "AUDIO"})
    assert errs and errs[0]["code"] == "EMPTY_FILE"


def test_wrong_container_for_type(tmp_path):
    p = tmp_path / "not_image.png"
    p.write_bytes(make_wav(0.3))
    errs = validate_media(p, asset={"asset_id": "a1", "asset_type": "IMAGE"})
    assert any(e["code"] == "MISSING_VIDEO_STREAM" for e in errs)


def test_audio_asset_without_audio_stream(tmp_path):
    p = tmp_path / "silent_image.wav"
    p.write_bytes(make_png(64, 64))
    errs = validate_media(p, asset={"asset_id": "a2", "asset_type": "AUDIO"})
    assert any(e["code"] == "MISSING_AUDIO_STREAM" for e in errs)


def test_duration_mismatch_against_registry(tmp_path):
    p = tmp_path / "clip.mp4"
    p.write_bytes(make_mp4(0.5))
    errs = validate_media(p, asset={"asset_id": "a3", "asset_type": "VIDEO",
                                    "duration_seconds": 30.0})
    assert any(e["code"] == "DURATION_MISMATCH" for e in errs)


def test_checksum_mismatch_detected(tmp_path):
    p = tmp_path / "img.png"
    p.write_bytes(make_png(80, 80))
    errs = validate_media(p, asset={"asset_id": "a4", "asset_type": "IMAGE",
                                    "sha256": "0" * 64})
    assert any(e["code"] == "CHECKSUM_MISMATCH" for e in errs)
    # the real checksum passes
    import hashlib
    good = hashlib.sha256(p.read_bytes()).hexdigest()
    errs2 = validate_media(p, asset={"asset_id": "a4", "asset_type": "IMAGE",
                                     "sha256": good})
    assert not any(e["code"] == "CHECKSUM_MISMATCH" for e in errs2)


def test_valid_assets_pass_clean(tmp_path):
    png = tmp_path / "ok.png"
    png.write_bytes(make_png(100, 100))
    assert validate_media(png, asset={"asset_id": "v1", "asset_type": "IMAGE"}) == []
    wav = tmp_path / "ok.wav"
    wav.write_bytes(make_wav(0.5))
    assert validate_media(wav, asset={"asset_id": "v2", "asset_type": "AUDIO"}) == []
    mp4 = tmp_path / "ok.mp4"
    mp4.write_bytes(make_mp4(0.4))
    assert validate_media(mp4, asset={"asset_id": "v3", "asset_type": "VIDEO"}) == []


def test_media_tools_report():
    report = MediaTools.versions()
    assert report["ffmpeg_path"] and report["ffprobe_path"]
    assert "ffmpeg" in report["ffmpeg_version"]
    backend = transcription_backend()
    # honest assessment: faster-whisper is optional and NOT a prerequisite
    assert "available" in backend["faster_whisper"]
