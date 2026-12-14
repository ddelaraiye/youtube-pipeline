"""M4 automated tests: audio configuration/synchronization + subtitle timing
policy (directive §13 categories 7-9, §5 and §6 safeguards)."""
from __future__ import annotations

import pytest

from avp import errors
from avp.media.audio import (AudioPlan, AudioTrack, build_filter_graph,
                             check_audio_safeguards, analyze_output_audio)
from avp.media.subtitles import (SubtitleTrackRegistry,
                                 build_subtitle_document,
                                 cues_from_measured_audio,
                                 verify_timing_source)
from m4_helpers import register_audio  # noqa: F401


def _track(kind="NARRATION", seconds=2.0, start=0.0, volume_db=None,
           fade_in=0.0, fade_out=0.0, tid="trk_1", tmp=None):
    p = tmp / f"tone_{tid}.wav"
    p.write_bytes(b"")  # path only; graph build does not read the file
    return AudioTrack(kind=kind, asset_id="asset_x", sha256="0" * 64,
                      storage_uri="file://x", local_path=str(p),
                      duration_seconds=seconds, start_seconds=start,
                      volume_db=volume_db, fade_in_seconds=fade_in,
                      fade_out_seconds=fade_out, track_id=tid)


# -- audio plan validation (§5) -----------------------------------------------
def test_plan_rejects_unknown_kind(tmp_path):
    with pytest.raises(errors.InvalidStateValueError):
        AudioPlan(tracks=[_track(kind="SUBSPACE", tmp=tmp_path)]).validate()


def test_plan_rejects_clipping_levels(tmp_path):
    with pytest.raises(errors.MediaInvalidError):
        AudioPlan(tracks=[_track(volume_db=30.0, tmp=tmp_path)]).validate()


def test_plan_rejects_fades_longer_than_track(tmp_path):
    with pytest.raises(errors.MediaInvalidError):
        AudioPlan(tracks=[_track(seconds=1.0, fade_in=4.0, tmp=tmp_path)]).validate()


def test_plan_rejects_timeline_overrun(tmp_path):
    with pytest.raises(errors.MediaInvalidError):
        AudioPlan(tracks=[_track(seconds=10.0, start=8.0, tmp=tmp_path)]).validate(
            timeline_duration=10.0)


def test_kind_default_levels_are_sensible(tmp_path):
    t = _track(kind="MUSIC", tmp=tmp_path)
    AudioPlan(tracks=[t]).validate()
    assert t.volume_db == -12.0  # background music sits below narration


# -- filter graph (deterministic command construction) -------------------------
def test_filter_graph_is_deterministic(tmp_path):
    plan = AudioPlan(tracks=[
        _track("NARRATION", 2.0, tid="t1", tmp=tmp_path),
        _track("MUSIC", 4.0, volume_db=-12.0, fade_in=0.5, fade_out=1.0,
               tid="t2", tmp=tmp_path)])
    g1, inputs1 = build_filter_graph(plan, audio_input_offset=2)
    g2, inputs2 = build_filter_graph(plan, audio_input_offset=2)
    assert g1 == g2 and inputs1 == inputs2
    assert "amix=inputs=2:duration=longest:normalize=0" in g1
    assert "loudnorm=I=-16.0:TP=-1.5" in g1
    assert "volume=-12.00dB" in g1 and "afade=t=in" in g1


def test_empty_plan_yields_no_audio(tmp_path):
    g, inputs = build_filter_graph(AudioPlan(tracks=[]), audio_input_offset=0)
    assert g == "" and inputs == []


# -- post-render audio safeguards ----------------------------------------------
def test_output_audio_analysis_and_safeguards(tmp_path):
    from media_fixtures import make_wav
    p = tmp_path / "out.wav"
    p.write_bytes(make_wav(1.0, amp=9000))
    measured = analyze_output_audio(str(p))
    assert check_audio_safeguards(measured, has_audio_tracks=True) == []

    silent = tmp_path / "silent.wav"
    silent.write_bytes(make_wav(1.0, amp=0))
    measured_silent = analyze_output_audio(str(silent))
    problems = check_audio_safeguards(measured_silent, has_audio_tracks=True)
    assert any("near-silent" in p_ for p_ in problems)


def test_no_audio_tracks_means_no_audio_checks():
    assert check_audio_safeguards({"mean_volume": -90}, has_audio_tracks=False) == []


# -- subtitle timing policy (§6) ------------------------------------------------
def test_estimated_timing_is_refused():
    with pytest.raises(errors.SubtitleTimingError):
        verify_timing_source([], "estimated")


def test_measured_timing_is_verified():
    cues = cues_from_measured_audio([
        {"text": "Kira moves.", "duration_seconds": 1.5},
        {"text": "The contact waits.", "duration_seconds": 2.0}])
    assert cues[0]["start_seconds"] == 0.0
    assert cues[1]["start_seconds"] == 1.5
    verdict = verify_timing_source(cues, "muxed")
    assert verdict["timing_verified"] == 1 and verdict["cue_count"] == 2


def test_estimated_cue_distribution_rejected_at_cue_level():
    # durations not derived from real audio (text-length guesses) must fail
    with pytest.raises(errors.SubtitleTimingError):
        cues_from_measured_audio([{"text": "x", "duration_seconds": 0.0}])


def test_srt_and_vtt_documents_are_deterministic_and_valid():
    cues = cues_from_measured_audio([
        {"text": "Line one.", "duration_seconds": 1.25},
        {"text": "Line two.", "duration_seconds": 2.5}])
    srt1 = build_subtitle_document(cues, fmt="srt")
    srt2 = build_subtitle_document(cues, fmt="srt")
    assert srt1 == srt2
    assert "00:00:00,000 --> 00:00:01,250" in srt1
    vtt = build_subtitle_document(cues, fmt="vtt")
    assert vtt.startswith("WEBVTT")
    assert "00:00:00.000 --> 00:00:01.250" in vtt


def test_overlapping_or_inverted_cues_rejected():
    cues = [{"start_seconds": 0.0, "end_seconds": 2.0, "text": "a"},
            {"start_seconds": 1.0, "end_seconds": 3.0, "text": "b"}]
    with pytest.raises(errors.SubtitleTimingError):
        build_subtitle_document(cues, fmt="srt")
    with pytest.raises(errors.SubtitleTimingError):
        build_subtitle_document([{"start_seconds": 5.0, "end_seconds": 1.0,
                                  "text": "bad"}], fmt="srt")


def test_subtitle_track_registry_persists_verification(conn, settings,
                                                       pipeline_job):
    from avp.storage import StorageBackend
    storage = StorageBackend(settings.storage_root)
    reg = SubtitleTrackRegistry(conn, storage)
    cues = cues_from_measured_audio([
        {"text": "Opening beat.", "duration_seconds": 1.0}])
    doc = build_subtitle_document(cues, fmt="srt")
    row = reg.register(pipeline_job["job_id"], document=doc, fmt="srt",
                       timing_source="muxed", cues=cues, language="en")
    assert row["timing_verified"] == 1
    assert row["timing_source"] == "muxed"
    fetched = reg.get(row["subtitle_id"])
    assert fetched["asset_id"].startswith("asset_")
    assert reg.latest_verified(pipeline_job["job_id"])["subtitle_id"] == \
        row["subtitle_id"]

    # an unverified track exists but is never surfaced as production-ready
    reg.register(pipeline_job["job_id"], document=doc, fmt="srt",
                 timing_source="transcription", cues=None)
    unverified = [t for t in reg.list(pipeline_job["job_id"])
                  if not t["timing_verified"]]
    assert unverified and reg.latest_verified(pipeline_job["job_id"])[
        "subtitle_id"] == row["subtitle_id"]
