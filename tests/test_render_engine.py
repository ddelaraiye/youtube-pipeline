"""M4 automated tests: FFmpeg render engine, registry, versioning,
idempotency, previews, recovery (directive §13 categories 10-18, 20-21).
All executions are REAL FFmpeg renders on tiny fixtures."""
from __future__ import annotations

import json

import pytest

from avp import errors
from avp.media.invalidation import classify_invalidation
from avp.media.registry import RenderRegistry, TimelineRegistry
from avp.storage import StorageBackend
from m4_helpers import register_audio, seed_visuals


@pytest.fixture
def visual_job(conn, settings, pipeline_job):
    seed_visuals(conn, StorageBackend(settings.storage_root), pipeline_job)
    return pipeline_job


@pytest.fixture
def registry(conn, settings, visual_job):
    return RenderRegistry(conn, StorageBackend(settings.storage_root), settings)


def _timeline(conn, settings, visual_job, **kwargs):
    reg = TimelineRegistry(conn, StorageBackend(settings.storage_root))
    # test-speed encoding: tiny fixtures, fast preset (production defaults are
    # exercised by the VS-1 demo, not the unit suite)
    overrides = {"video_preset": "ultrafast", "video_quality_crf": 28,
                 "frame_rate": 12}
    overrides.update(kwargs.pop("output_overrides", {}) or {})
    return reg.create(visual_job["job_id"], output_overrides=overrides, **kwargs)


def test_render_executes_and_registers(registry, conn, settings, visual_job):
    tl = _timeline(conn, settings, visual_job)
    result = registry.execute(registry.prepare(
        visual_job["job_id"], timeline_id=tl["timeline_id"])["render"]["render_id"])
    assert result["reused"] is False
    render = result["render"]
    assert render["status"] == "COMPLETED"
    assert render["output_asset_id"].startswith("asset_")
    assert len(render["output_sha256"]) == 64
    assert render["output_width"] == 1280 and render["output_height"] == 720
    tl_doc = registry.timelines.content(tl["timeline_id"])
    assert render["output_duration_seconds"] == pytest.approx(
        tl_doc["totals"]["duration_seconds"], abs=0.6)
    assert render["attempt"] == 1
    # the output is a REAL playable h264 file on disk
    path = registry.output_path(render["render_id"])
    assert path.stat().st_size > 10_000


def test_command_construction_is_deterministic(registry, conn, settings,
                                               visual_job):
    from avp.media.render import build_ffmpeg_argv
    tl = _timeline(conn, settings, visual_job)
    doc = registry.timelines.content(tl["timeline_id"])
    argv1, info1 = build_ffmpeg_argv(doc, "tmp/out.mp4",
                                     storage_root=settings.storage_root)
    argv2, info2 = build_ffmpeg_argv(doc, "tmp/out.mp4",
                                     storage_root=settings.storage_root)
    assert argv1 == argv2 and info1 == info2
    assert "libx264" in argv1 and "yuv420p" in argv1
    assert argv1[0].endswith("ffmpeg") and argv1[-1] == "tmp/out.mp4"
    # recorded command matches what was executed
    result = registry.execute(registry.prepare(
        visual_job["job_id"], timeline_id=tl["timeline_id"])["render"]["render_id"])
    stored = registry.get(result["render"]["render_id"])
    assert stored["command"][0].endswith("ffmpeg")


def test_render_output_validates_geometry(registry, conn, settings, visual_job):
    tl = _timeline(conn, settings, visual_job)
    result = registry.execute(registry.prepare(
        visual_job["job_id"], timeline_id=tl["timeline_id"])["render"]["render_id"])
    path = registry.output_path(result["render"]["render_id"])
    from avp.media.inspection import inspect_media
    info = inspect_media(path)
    assert info["video"]["codec"] == "h264"
    assert info["video"]["width"] == 1280
    assert info["video"]["height"] == 720
    assert info["duration_seconds"] > 0.5


def test_render_with_narration_and_music_mixes_audio(registry, conn, settings,
                                                     visual_job):
    from avp.media.audio import AudioPlan, AudioTrack
    storage = StorageBackend(settings.storage_root)
    reg = TimelineRegistry(conn, storage)
    narr = register_audio(conn, storage, visual_job, seconds=3.0, freq=330)
    music = register_audio(conn, storage, visual_job, seconds=6.0, freq=180,
                           asset_type="MUSIC")
    doc0 = reg.content(reg.create(visual_job["job_id"])["timeline_id"])
    total = doc0["output"]["total_duration_seconds"]
    tracks = [
        AudioTrack(kind="NARRATION", asset_id=narr["asset_id"],
                   sha256=narr["sha256"], storage_uri=narr["storage_uri"],
                   local_path=str(storage.local_path(narr["storage_uri"])),
                   duration_seconds=min(3.0, total), track_id="trk_n",
                   volume_db=0.0),
        AudioTrack(kind="MUSIC", asset_id=music["asset_id"],
                   sha256=music["sha256"], storage_uri=music["storage_uri"],
                   local_path=str(storage.local_path(music["storage_uri"])),
                   duration_seconds=min(6.0, total), track_id="trk_m",
                   fade_in_seconds=0.5, fade_out_seconds=0.5),
    ]
    tl = reg.create(visual_job["job_id"], audio_plan=AudioPlan(tracks=tracks))
    result = registry.execute(registry.prepare(
        visual_job["job_id"], timeline_id=tl["timeline_id"])["render"]["render_id"])
    assert result["render"]["status"] == "COMPLETED"
    assert result["warnings"] == []  # no silence, no clipping
    from avp.media.inspection import inspect_media
    info = inspect_media(registry.output_path(result["render"]["render_id"]))
    assert info["audio"] and info["audio"]["codec"] == "aac"


def test_same_inputs_reuse_render_idempotently(registry, conn, settings,
                                               visual_job):
    tl = _timeline(conn, settings, visual_job)
    prep1 = registry.prepare(visual_job["job_id"], timeline_id=tl["timeline_id"])
    first = registry.execute(prep1["render"]["render_id"])
    prep2 = registry.prepare(visual_job["job_id"], timeline_id=tl["timeline_id"])
    assert prep2["reused"] is True
    assert prep2["render"]["render_id"] == first["render"]["render_id"]
    second = registry.execute(prep2["render"]["render_id"])
    assert second["reused"] is True  # no second render happened


def test_changed_asset_produces_new_render_identity(registry, conn, settings,
                                                    visual_job):
    tl = _timeline(conn, settings, visual_job)
    prep1 = registry.prepare(visual_job["job_id"], timeline_id=tl["timeline_id"])
    first = registry.execute(prep1["render"]["render_id"])
    # supersede one scene visual with different bytes (M1 supersession path)
    assets = registry.assets
    doc = registry.timelines.content(tl["timeline_id"])
    shot_asset = doc["scenes"][0]["shots"][0]["asset"]["asset_id"]
    scene_id = doc["scenes"][0]["scene_id"]
    from media_fixtures import make_png
    new_asset = assets.supersede(
        shot_asset, data=make_png(320, 180, rgb=(10, 200, 90), variant=9),
        file_name="scene_1_v2.png")
    # re-attach: references point at the LIVE asset (superseded ones are
    # never silently used)
    from avp.content.breakdown import SceneBreakdownRepo
    SceneBreakdownRepo(conn, registry.storage).add_reference(
        visual_job["job_id"], reference_kind="SCENE_IMAGE",
        scene_id=scene_id, asset_id=new_asset["asset_id"],
        label="scene 1 visual v2")
    tl2 = _timeline(conn, settings, visual_job)  # rebuild picks the live asset
    doc2 = registry.timelines.content(tl2["timeline_id"])
    assert doc2["scenes"][0]["shots"][0]["asset"]["asset_id"] == new_asset["asset_id"]
    prep2 = registry.prepare(visual_job["job_id"], timeline_id=tl2["timeline_id"])
    assert prep2["reused"] is False
    second = registry.execute(prep2["render"]["render_id"])
    assert second["render"]["render_identity"] != first["render"]["render_identity"]
    # the first completed render is preserved, never overwritten (§8)
    assert registry.get(first["render"]["render_id"])["status"] == "COMPLETED"


def test_failed_render_recovery(registry, conn, settings, visual_job):
    """Corrupt the FIRST scene's source bytes after timeline creation ->
    render fails, output not registered, retry after restoring succeeds."""
    tl = _timeline(conn, settings, visual_job)
    prep = registry.prepare(visual_job["job_id"], timeline_id=tl["timeline_id"])
    render_id = prep["render"]["render_id"]
    doc = registry.timelines.content(tl["timeline_id"])
    src = registry.storage.local_path(doc["scenes"][0]["shots"][0]["asset"]["storage_uri"])
    original = src.read_bytes()
    src.write_bytes(b"corrupted bytes - not an image")
    with pytest.raises(errors.RenderFailedError):
        registry.execute(render_id)
    failed = registry.get(render_id)
    assert failed["status"] == "FAILED"
    assert failed["error_class"] in ("RENDER_FAILED", "MEDIA_INSPECTION_FAILED")
    assert failed["output_asset_id"] is None  # nothing registered as complete
    # temp file cleaned up
    assert not (settings.storage_root / f"tmp/render_{render_id}.mp4").exists()
    # recovery: restore the original bytes, safe retry under the same key
    src.write_bytes(original)
    result = registry.execute(render_id)
    assert result["render"]["status"] == "COMPLETED"
    assert result["render"]["attempt"] == 2


def test_preview_video_and_frame(registry, conn, settings, visual_job):
    tl = _timeline(conn, settings, visual_job)
    result = registry.execute(registry.prepare(
        visual_job["job_id"], timeline_id=tl["timeline_id"])["render"]["render_id"])
    render_id = result["render"]["render_id"]
    pv = registry.preview(render_id, kind="PREVIEW_VIDEO", scale=160)
    assert pv["kind"] == "PREVIEW_VIDEO"
    assert pv["render_id"] == render_id  # exact source render identified
    frame = registry.preview(render_id, kind="FRAME")
    assert frame["kind"] == "FRAME" and frame["render_id"] == render_id
    from avp.media.inspection import inspect_media
    pvideo = inspect_media(registry.storage.local_path(
        registry.assets.get(pv["asset_id"])["storage_uri"]))
    assert pvideo["video"]["width"] == 160
    pframe = inspect_media(registry.storage.local_path(
        registry.assets.get(frame["asset_id"])["storage_uri"]))
    assert pframe["video"]["codec"] == "png"


def test_preview_requires_completed_render(registry, conn, settings,
                                           visual_job):
    tl = _timeline(conn, settings, visual_job)
    prep = registry.prepare(visual_job["job_id"], timeline_id=tl["timeline_id"])
    with pytest.raises(errors.RenderStateError):
        registry.preview(prep["render"]["render_id"], kind="FRAME")


def test_invalidation_classification(registry, conn, settings, visual_job):
    storage = StorageBackend(settings.storage_root)
    reg = TimelineRegistry(conn, storage)
    narr = register_audio(conn, storage, visual_job, seconds=2.0)
    doc = reg.content(reg.create(visual_job["job_id"])["timeline_id"])

    # narration swap: audio affected, visuals NOT
    doc_narr = json.loads(json.dumps(doc))
    doc_narr["audio_tracks"] = [{
        "track_id": "trk_n", "kind": "NARRATION",
        "asset_id": narr["asset_id"], "sha256": narr["sha256"],
        "storage_uri": narr["storage_uri"], "local_path": "x.wav",
        "start_seconds": 0.0, "duration_seconds": 2.0, "volume_db": 0.0,
        "fade_in_seconds": 0.0, "fade_out_seconds": 0.0}]
    c = classify_invalidation(doc, doc_narr)
    assert "NARRATION" in c["affected_creative_kinds"]
    assert "VISUAL" not in c["affected_creative_kinds"]
    assert c["partial_render_supported"] is False

    # subtitle-only change: no video generation required
    doc_sub = json.loads(json.dumps(doc))
    doc_sub["subtitles"] = {"track_id": "subt_x", "asset_id": "asset_new",
                            "sha256": "1" * 64, "storage_uri": "file://y",
                            "local_path": "y.srt", "format": "srt",
                            "burn_in": True, "timing_source": "muxed",
                            "timing_verified": True}
    c2 = classify_invalidation(doc, doc_sub)
    assert "SUBTITLES" in c2["affected_creative_kinds"]
    assert "VISUAL" not in c2["affected_creative_kinds"]

    # visual replacement: composition invalidated
    doc_vis = json.loads(json.dumps(doc))
    doc_vis["scenes"][0]["shots"][0]["asset"]["sha256"] = "2" * 64
    c3 = classify_invalidation(doc, doc_vis)
    assert "VISUAL" in c3["affected_creative_kinds"]

    # render settings only: creative assets untouched
    c4 = classify_invalidation(doc, doc, prev_settings={"a": 1},
                               new_settings={"a": 2})
    assert c4["render_settings_changed"] is True
    assert c4["affected_creative_kinds"] == ["RENDER_SETTINGS"]
