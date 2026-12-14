"""M4 automated tests: timeline construction + validation (directive §13
categories 4-6), built through the real M2 pipeline fixture."""
from __future__ import annotations

import pytest

from avp import errors
from avp.media.registry import TimelineRegistry
from m4_helpers import register_audio, seed_visuals  # noqa: F401


@pytest.fixture
def visual_job(conn, settings, pipeline_job):
    seed_visuals(conn, __import__("avp.storage", fromlist=["StorageBackend"])
                 .StorageBackend(settings.storage_root), pipeline_job)
    return pipeline_job


def test_timeline_built_from_validated_manifest(visual_job, conn, settings):
    storage = __import__("avp.storage", fromlist=["StorageBackend"]).StorageBackend(
        settings.storage_root)
    reg = TimelineRegistry(conn, storage)
    row = reg.create(visual_job["job_id"])
    assert row["version"] == 1 and row["validated"] == 1
    doc = reg.content(row["timeline_id"])
    assert doc["timeline_schema_version"] == "1.0"
    assert doc["manifest"]["version"] == visual_job["manifest"]["version"]
    assert doc["totals"]["shots"] == visual_job["manifest_content"]["totals"]["shots"]
    # action cinematic profile -> landscape 720p
    assert doc["output"]["width"] == 1280 and doc["output"]["height"] == 720
    assert doc["totals"]["duration_seconds"] == pytest.approx(
        doc["output"]["total_duration_seconds"])
    # every shot carries its resolved source asset with checksum
    for scene in doc["scenes"]:
        for shot in scene["shots"]:
            assert shot["asset"]["asset_id"].startswith("asset_")
            assert len(shot["asset"]["sha256"]) == 64


def test_scene_and_shot_sequencing_preserved(visual_job, conn, settings):
    storage = __import__("avp.storage", fromlist=["StorageBackend"]).StorageBackend(
        settings.storage_root)
    reg = TimelineRegistry(conn, storage)
    doc = reg.content(reg.create(visual_job["job_id"])["timeline_id"])
    scene_seqs = [s["sequence"] for s in doc["scenes"]]
    assert scene_seqs == sorted(scene_seqs)
    for scene in doc["scenes"]:
        shot_seqs = [s["sequence"] for s in scene["shots"]]
        assert shot_seqs == list(range(1, len(shot_seqs) + 1))
    manifest_scenes = visual_job["manifest_content"]["scenes"]
    assert [s["scene_id"] for s in doc["scenes"]] == \
        [s["scene_id"] for s in manifest_scenes]


def test_timeline_versions_are_immutable_and_incrementing(visual_job, conn,
                                                          settings):
    storage = __import__("avp.storage", fromlist=["StorageBackend"]).StorageBackend(
        settings.storage_root)
    reg = TimelineRegistry(conn, storage)
    t1 = reg.create(visual_job["job_id"])
    t2 = reg.create(visual_job["job_id"])
    assert t2["version"] == t1["version"] + 1
    assert t1["content_hash"] == t2["content_hash"]  # same inputs -> same doc
    assert t1["timeline_id"] != t2["timeline_id"]


def test_timeline_requires_validated_manifest(conn, settings, job_id):
    storage = __import__("avp.storage", fromlist=["StorageBackend"]).StorageBackend(
        settings.storage_root)
    reg = TimelineRegistry(conn, storage)
    with pytest.raises(errors.AVPError) as exc:
        reg.create(job_id)  # bare job: no manifest at all
    assert "validated manifest" in str(exc.value) or "timelines are built" in str(exc.value)


def test_timeline_requires_visual_sources(conn, settings, pipeline_job):
    """A manifest with NO registered visuals -> actionable refusal (never an
    assumption that assets exist)."""
    storage = __import__("avp.storage", fromlist=["StorageBackend"]).StorageBackend(
        settings.storage_root)
    reg = TimelineRegistry(conn, storage)
    with pytest.raises(errors.TimelineInvalidError) as exc:
        reg.create(pipeline_job["job_id"])
    assert "IMAGE/VIDEO source asset" in str(exc.value)


def test_timeline_with_audio_plan_and_track_validation(visual_job, conn,
                                                       settings):
    storage = __import__("avp.storage", fromlist=["StorageBackend"]).StorageBackend(
        settings.storage_root)
    reg = TimelineRegistry(conn, storage)
    from avp.media.audio import AudioPlan, AudioTrack
    from m4_helpers import register_audio
    asset = register_audio(conn, storage, visual_job, seconds=2.0)
    total = reg.content(reg.create(visual_job["job_id"])["timeline_id"])[
        "output"]["total_duration_seconds"]
    track = AudioTrack(kind="NARRATION", asset_id=asset["asset_id"],
                       sha256=asset["sha256"],
                       storage_uri=asset["storage_uri"],
                       local_path=str(storage.local_path(asset["storage_uri"])),
                       duration_seconds=min(2.0, total),
                       volume_db=0.0, track_id="trk_1")
    plan = AudioPlan(tracks=[track])
    doc = reg.content(reg.create(
        visual_job["job_id"], audio_plan=plan)["timeline_id"])
    assert doc["audio_tracks"][0]["kind"] == "NARRATION"
    assert doc["audio_tracks"][0]["asset_id"] == asset["asset_id"]

    # an overrunning track is refused before any render work happens
    bad = AudioTrack(kind="MUSIC", asset_id=asset["asset_id"],
                     sha256=asset["sha256"], storage_uri=asset["storage_uri"],
                     local_path=str(storage.local_path(asset["storage_uri"])),
                     duration_seconds=total + 30, track_id="trk_bad")
    with pytest.raises(errors.AVPError):
        reg.create(visual_job["job_id"], audio_plan=AudioPlan(tracks=[bad]))


def test_unknown_output_override_rejected(visual_job, conn, settings):
    storage = __import__("avp.storage", fromlist=["StorageBackend"]).StorageBackend(
        settings.storage_root)
    reg = TimelineRegistry(conn, storage)
    with pytest.raises(errors.InvalidStateValueError):
        reg.create(visual_job["job_id"], output_overrides={"warp_drive": True})
