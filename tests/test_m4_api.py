"""M4 automated tests: API integration + persistence/recovery across
reopened workspaces (directive §13 categories 17-18)."""
from __future__ import annotations

from avp.storage import StorageBackend
from m4_helpers import register_audio, seed_visuals


def _full_setup(client, conn, settings, pipeline_job):
    storage = StorageBackend(settings.storage_root)
    seed_visuals(conn, storage, pipeline_job)
    job_id = pipeline_job["job_id"]
    narr = register_audio(conn, storage, pipeline_job, seconds=3.0, freq=350)
    subs = client.post(f"/jobs/{job_id}/subtitles", json={
        "cues": [{"text": "Kira enters.", "duration_seconds": 1.5},
                 {"text": "Beat two.", "duration_seconds": 2.0}],
        "fmt": "srt", "timing_source": "muxed", "language": "en",
    }).json()
    assert subs["timing_verified"] == 1
    fast = {"video_preset": "ultrafast", "video_quality_crf": 28,
            "frame_rate": 12}
    tl = client.post(f"/jobs/{job_id}/timelines", json={
        "audio_tracks": [{"kind": "NARRATION", "asset_id": narr["asset_id"],
                          "volume_db": 0.0, "fade_in_seconds": 0.2}],
        "subtitle_id": subs["subtitle_id"], "subtitle_burn_in": True,
        "output_overrides": fast,
    }).json()
    return storage, job_id, narr, subs, tl


def test_media_tools_endpoint(client):
    r = client.get("/system/media-tools").json()
    assert r["ffmpeg_version"] and r["ffprobe_version"]
    assert "faster_whisper" in r["transcription_backend"]


def test_inspect_and_validate_endpoints(client, conn, settings, pipeline_job):
    storage = StorageBackend(settings.storage_root)
    asset = seed_visuals(conn, storage, pipeline_job)
    aid = next(iter(asset.values()))["asset_id"]
    info = client.get(f"/media/assets/{aid}/inspect").json()
    assert info["object_id"] == aid and info["video"]["width"] == 320
    verdict = client.post(f"/media/assets/{aid}/validate").json()
    assert verdict["valid"] is True and verdict["verdict"] == "VALID"


def test_subtitle_estimated_timing_refused_at_api(client, pipeline_job):
    r = client.post(f"/jobs/{pipeline_job['job_id']}/subtitles", json={
        "cues": [{"text": "guess", "duration_seconds": 2.0}],
        "timing_source": "estimated"})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "SUBTITLE_TIMING_UNAVAILABLE"


def test_full_render_flow_over_api(client, conn, settings, pipeline_job):
    storage, job_id, narr, subs, tl = _full_setup(
        client, conn, settings, pipeline_job)
    assert tl["validated"] == 1
    assert tl["content"]["audio_tracks"][0]["kind"] == "NARRATION"
    assert tl["content"]["subtitles"]["timing_verified"] is True

    # burn-in with UNVERIFIED timing must fail validation
    r = client.post(f"/jobs/{job_id}/timelines", json={
        "audio_tracks": [{"kind": "NARRATION", "asset_id": narr["asset_id"]}],
        "subtitle_id": subs["subtitle_id"], "subtitle_burn_in": True})
    # (this track IS verified; craft an unverified one for the negative case)
    unverified = client.post(f"/jobs/{job_id}/subtitles", json={
        "document": "1\n00:00:00,000 --> 00:00:01,000\nx\n",
        "timing_source": "transcription"}).json()
    bad = client.post(f"/jobs/{job_id}/timelines", json={
        "subtitle_id": unverified["subtitle_id"], "subtitle_burn_in": True})
    assert bad.status_code == 422
    assert bad.json()["error"]["code"] == "TIMELINE_INVALID"

    result = client.post(f"/jobs/{job_id}/renders", json={
        "timeline_id": tl["timeline_id"]}).json()
    assert result["reused"] is False
    render = result["render"]
    assert render["status"] == "COMPLETED"
    render_id = render["render_id"]

    listing = client.get(f"/jobs/{job_id}/renders").json()["renders"]
    assert [r_["render_id"] for r_ in listing] == [render_id]

    detail = client.get(f"/renders/{render_id}").json()
    assert detail["output_width"] == 1280
    assert detail["command"][0].endswith("ffmpeg")
    cmd = client.get(f"/renders/{render_id}/command").json()
    assert cmd["argv"] == detail["command"]

    file_resp = client.get(f"/renders/{render_id}/file")
    assert file_resp.status_code == 200
    assert len(file_resp.content) > 10_000

    pv = client.post(f"/renders/{render_id}/previews",
                     json={"kind": "PREVIEW_VIDEO", "scale": 160}).json()
    assert pv["render_id"] == render_id
    frame = client.post(f"/renders/{render_id}/previews",
                        json={"kind": "FRAME"}).json()
    assert frame["kind"] == "FRAME"
    previews = client.get(f"/renders/{render_id}/previews").json()["previews"]
    assert len(previews) == 2


def test_render_idempotency_over_api(client, conn, settings, pipeline_job):
    _full_setup(client, conn, settings, pipeline_job)
    job_id = pipeline_job["job_id"]
    first = client.post(f"/jobs/{job_id}/renders", json={}).json()
    assert first["reused"] is False
    again = client.post(f"/jobs/{job_id}/renders", json={}).json()
    assert again["reused"] is True
    assert again["render"]["render_id"] == first["render"]["render_id"]


def test_persistence_and_recovery_across_reopen(client, conn, settings,
                                                tmp_path, pipeline_job):
    """Everything survives reopening the DB + storage (§13.21)."""
    storage, job_id, narr, subs, tl = _full_setup(
        client, conn, settings, pipeline_job)
    first = client.post(f"/jobs/{job_id}/renders",
                        json={"timeline_id": tl["timeline_id"]}).json()
    render_id = first["render"]["render_id"]
    sha = first["render"]["output_sha256"]

    # simulate restart: fresh connections against the same workspace
    from avp.db import connect
    conn2 = connect(settings.db_path)
    from avp.media.registry import RenderRegistry
    reg = RenderRegistry(conn2, StorageBackend(settings.storage_root), settings)
    reopened = reg.get(render_id)
    assert reopened["status"] == "COMPLETED"
    assert reopened["output_sha256"] == sha
    assert reg.output_path(render_id).stat().st_size > 10_000
    prep = reg.prepare(job_id, timeline_id=tl["timeline_id"])
    assert prep["reused"] is True  # identity stable across restarts
    conn2.close()


def test_invalidation_endpoint(client, conn, settings, pipeline_job):
    storage, job_id, narr, subs, tl = _full_setup(
        client, conn, settings, pipeline_job)
    # rebuild a second timeline (identical inputs -> same content, new version)
    tl2 = client.post(f"/jobs/{job_id}/timelines", json={
        "audio_tracks": [{"kind": "NARRATION", "asset_id": narr["asset_id"]}],
        "subtitle_id": subs["subtitle_id"], "subtitle_burn_in": True}).json()
    r = client.post(f"/jobs/{job_id}/invalidation", json={}).json()
    assert r["new_timeline"]["timeline_id"] == tl2["timeline_id"]
    assert r["previous_timeline"]["timeline_id"] == tl["timeline_id"]
    assert r["partial_render_supported"] is False
    assert isinstance(r["affected_creative_kinds"], list)
