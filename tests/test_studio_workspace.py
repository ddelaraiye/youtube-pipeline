"""P2 connected workspace: the operator journey the Studio drives must work
end-to-end through the SAME HTTP endpoints the browser calls - idea intake,
content pipeline with checkpoint/resume, mock-lane asset generation, manual
import, timeline + subtitle assembly, FFmpeg render, previews, and the
review/approval loop with paused-production resume. No browser-side state:
every read below is a GET the Studio renders from, every write is a POST
the Studio wires to a real button.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from media_fixtures import make_png, make_wav  # noqa: E402


def create_idea_job(client, *, title="Studio P2 journey"):
    idea = client.post("/ideas", json={
        "title": title,
        "description": "A courier crosses the city at dawn while a drone "
                       "tracks the rooftop route.",
        "intended_audience": "action short-film fans, 18-34",
        "format": "prof_action_cinematic",
        "language": "en",
    })
    assert idea.status_code == 201, idea.text
    job = client.post(f"/ideas/{idea.json()['idea_id']}/jobs", json={})
    assert job.status_code == 201, job.text
    return idea.json(), job.json()


def test_idea_intake_creates_linked_job(client):
    """Integration target 1-3: idea capture, format pinning, job linkage."""
    idea, job = create_idea_job(client)
    assert job["current_state"] == "IDEA"
    assert job["profile_id"] == "prof_action_cinematic"
    linked = client.get(f"/jobs/{job['job_id']}/idea")
    assert linked.status_code == 200
    assert linked.json()["idea"]["idea_id"] == idea["idea_id"]
    listed = client.get("/jobs?limit=100")
    assert any(item["job_id"] == job["job_id"] for item in listed.json())


def test_content_pipeline_checkpoint_and_resume(client):
    """Integration target 4: script + planning workflow through the embedded
    LangGraph pipeline, with the documented interrupt before manifest build."""
    _, job = create_idea_job(client, title="Pipeline checkpoint journey")
    job_id = job["job_id"]

    first = client.post(f"/jobs/{job_id}/content-pipeline", json={})
    assert first.status_code == 200, first.text
    state_now = client.get(f"/jobs/{job_id}").json()["current_state"]
    assert state_now == "SCRIPT_READY"  # interrupted before build_manifest

    scripts = client.get(f"/jobs/{job_id}/scripts")
    assert scripts.status_code == 200 and len(scripts.json()) == 1
    assert scripts.json()[0]["approved"] is True

    resumed = client.post(f"/jobs/{job_id}/content-pipeline", json={"resume": True})
    assert resumed.status_code == 200, resumed.text
    assert client.get(f"/jobs/{job_id}").json()["current_state"] == "PLANNING"

    breakdown = client.get(f"/jobs/{job_id}/scenes")
    assert breakdown.status_code == 200 and breakdown.json()["scenes"]
    manifests = client.get(f"/jobs/{job_id}/manifests")
    assert manifests.status_code == 200
    assert any(m["validated"] for m in manifests.json())


def test_mock_generation_and_import_lanes_via_api(client, pipeline_job):
    """Integration target 5: generation requests on connected mock lanes,
    plus the manual import lane completing into the SAME asset registry."""
    job_id = pipeline_job["job_id"]

    created = client.post(f"/jobs/{job_id}/generation-requests", json={
        "provider_id": "mock_visual", "operation": "generate_image",
        "prompt": "Kira vaults the rooftop gap at dawn, 9:16",
        "parameters": {"resolution": "720p"},
        "manifest_id": pipeline_job["manifest"]["manifest_id"],
        "manifest_version": pipeline_job["manifest"]["version"],
    })
    assert created.status_code == 201, created.text
    request_id = created.json()["request_id"]

    validated = client.post(f"/generation-requests/{request_id}/validate", json={})
    assert validated.status_code == 200
    assert validated.json()["status"] == "READY"

    executed = client.post(f"/generation-requests/{request_id}/execute", json={})
    assert executed.status_code == 200, executed.text
    assert executed.json()["status"] == "COMPLETED"
    asset_id = executed.json()["output_asset_ids"][0]

    served = client.get(f"/assets/{asset_id}/file")
    assert served.status_code == 200
    assert served.headers["content-type"].startswith("image/png")
    assert client.get(f"/assets/{asset_id}/content").json()["sha256"]

    # human-assisted lane -> import task -> register into the same registry
    imported = client.post(f"/jobs/{job_id}/generation-requests", json={
        "provider_id": "flow", "operation": "generate_video",
        "prompt": "drone chase", "parameters": {"duration_seconds": 6.0},
    })
    assert imported.status_code == 201
    import_id = imported.json()["request_id"]
    state_now = client.post(f"/generation-requests/{import_id}/validate", json={})
    assert state_now.json()["status"] == "IMPORT_REQUIRED"
    done = client.post(f"/generation-requests/{import_id}/import",
                       files={"file": ("drone_chase.mp4", b"imported-clip", "video/mp4")},
                       data={"license_metadata": '{"license_ref": "owner-produced"}',
                             "source_type": "flow_manual"})
    assert done.status_code == 201, done.text
    assets = client.get(f"/jobs/{job_id}/assets")
    types = {a["asset_type"] for a in assets.json()}
    assert {"IMAGE", "VIDEO"} <= types


def test_assembly_render_preview_review_loop(client, pipeline_job):
    """Integration targets 6-8 + lifecycle: timeline + subtitles, synchronous
    FFmpeg render, previews tied to the render id, then the review decision
    loop and approval verification through recorded transitions."""
    job_id = pipeline_job["job_id"]

    narration = client.post(f"/jobs/{job_id}/assets",
                            files={"file": ("narration.wav", make_wav(seconds=4.0), "audio/wav")},
                            data={"asset_type": "AUDIO", "source_type": "system_generated",
                                  "mime_type": "audio/wav"})
    assert narration.status_code == 201, narration.text
    narration_id = narration.json()["asset_id"]

    music = client.post(f"/jobs/{job_id}/assets",
                        files={"file": ("music.wav", make_wav(seconds=8.0, freq=180), "audio/wav")},
                        data={"asset_type": "MUSIC", "source_type": "system_generated",
                              "mime_type": "audio/wav"})
    assert music.status_code == 201
    music_id = music.json()["asset_id"]

    # every shot needs a live visual source: register stills and attach them
    # to their scenes the way the Studio's Content/Assets actions do
    breakdown = client.get(f"/jobs/{job_id}/scenes").json()
    for index, scene in enumerate(breakdown["scenes"], start=1):
        still = client.post(f"/jobs/{job_id}/assets",
                            files={"file": (f"scene_{index}.png", make_png(variant=index), "image/png")},
                            data={"asset_type": "IMAGE", "source_type": "system_generated",
                                  "mime_type": "image/png"})
        assert still.status_code == 201, still.text
        attached = client.post(f"/jobs/{job_id}/references", json={
            "reference_kind": "SCENE_IMAGE", "scene_id": scene["scene_id"],
            "asset_id": still.json()["asset_id"],
            "label": f"scene {index} visual"})
        assert attached.status_code == 201, attached.text

    subtitles = client.post(f"/jobs/{job_id}/subtitles", json={
        "fmt": "srt", "timing_source": "manual_imported",
        "cues": [{"start_seconds": 0.0, "end_seconds": 2.0, "text": "Dawn over the city."},
                 {"start_seconds": 2.0, "end_seconds": 4.0, "text": "She runs."}],
        "language": "en"})
    assert subtitles.status_code == 201, subtitles.text
    subtitle_id = subtitles.json()["subtitle_id"]

    timeline = client.post(f"/jobs/{job_id}/timelines", json={
        "audio_tracks": [
            {"kind": "NARRATION", "asset_id": narration_id},
            {"kind": "MUSIC", "asset_id": music_id, "volume_db": -6.0},
        ],
        "subtitle_id": subtitle_id, "subtitle_burn_in": True})
    assert timeline.status_code == 201, timeline.text
    timeline_id = timeline.json()["timeline_id"]

    render = client.post(f"/jobs/{job_id}/renders", json={"timeline_id": timeline_id})
    assert render.status_code == 201, render.text
    body = render.json()
    assert body["reused"] is False
    render_row = body["render"]
    assert render_row["status"] == "COMPLETED"
    assert render_row["output_sha256"]

    detail = client.get(f"/renders/{render_row['render_id']}")
    assert detail.status_code == 200
    assert detail.json()["command"]  # recorded argv -> inspectable reproducibility

    preview = client.post(f"/renders/{render_row['render_id']}/previews",
                          json={"kind": "FRAME"})
    assert preview.status_code == 201, preview.text
    frame_file = client.get(f"/assets/{preview.json()['asset_id']}/file")
    assert frame_file.status_code == 200
    assert frame_file.headers["content-type"].startswith("image/png")

    # operator lifecycle: Planning -> Create -> Assemble -> Review -> Approve
    for target in ("ASSET_PRODUCTION", "RENDERING", "QA", "REVIEW_REQUIRED"):
        moved = client.post(f"/jobs/{job_id}/transitions", json={
            "to_state": target, "actor": "studio-operator",
            "reason": "P2 workspace journey"})
        assert moved.status_code == 201, moved.text

    revision = client.post(f"/jobs/{job_id}/transitions", json={
        "to_state": "REVISION_REQUIRED", "actor": "studio-operator",
        "reason": "narration timing drifts in scene 2"})
    assert revision.status_code == 201
    back = client.post(f"/jobs/{job_id}/transitions", json={
        "to_state": "RENDERING", "actor": "studio-operator",
        "reason": "revision applied; re-assemble"})
    assert back.status_code == 201
    for target in ("QA", "REVIEW_REQUIRED"):
        moved = client.post(f"/jobs/{job_id}/transitions", json={
            "to_state": target, "actor": "studio-operator", "reason": "re-review"})
        assert moved.status_code == 201

    approved = client.post(f"/jobs/{job_id}/transitions", json={
        "to_state": "APPROVED", "actor": "studio-operator",
        "reason": f"approved render {render_row['render_id']}"})
    assert approved.status_code == 201
    verified = client.post(f"/jobs/{job_id}/transitions", json={
        "to_state": "APPROVAL_VERIFIED", "actor": "studio-operator",
        "reason": "render checksum verified"})
    assert verified.status_code == 201

    history = client.get(f"/jobs/{job_id}/transitions")
    states = [item["to_state"] for item in history.json()]
    assert states.count("REVIEW_REQUIRED") == 2
    assert states[0] == "APPROVAL_VERIFIED"  # transitions are newest-first
    events = client.get(f"/jobs/{job_id}/events?limit=100")
    assert events.status_code == 200
    assert any(e["operation"] == "render_execute" and e["outcome"] == "SUCCEEDED"
               for e in events.json())


def test_paused_production_resumes_to_the_paused_from_state(client, pipeline_job):
    """Recovery: pause is explicit with a reason; resume must return to the
    paused-from state (validated against recorded history)."""
    job_id = pipeline_job["job_id"]
    paused = client.post(f"/jobs/{job_id}/transitions", json={
        "to_state": "PAUSED_ALLOWANCE_EXHAUSTED", "actor": "studio-operator",
        "reason": "flow credits exhausted before asset generation"})
    assert paused.status_code == 201

    wrong = client.post(f"/jobs/{job_id}/transitions", json={
        "to_state": "PUBLISHED", "actor": "studio-operator", "reason": "skip"})
    assert wrong.status_code == 409  # BYPASS: not an approved transition

    history = client.get(f"/jobs/{job_id}/transitions").json()
    paused_from = next(item["from_state"] for item in history
                       if item["to_state"] == "PAUSED_ALLOWANCE_EXHAUSTED")
    resumed = client.post(f"/jobs/{job_id}/transitions", json={
        "to_state": paused_from, "actor": "studio-operator",
        "reason": "allowance window refreshed"})
    assert resumed.status_code == 201
    assert client.get(f"/jobs/{job_id}").json()["current_state"] == paused_from


def test_unknown_asset_file_is_404(client):
    assert client.get("/assets/asset_missing/file").status_code == 404


def test_reference_upload_and_rights_gate_via_api(client, pipeline_job):
    """Creative library surfaces: reference registration and the rights gate
    that blocks generation requests referencing PROHIBITED material."""
    reference = client.post("/references",
                            files={"file": ("alley.png", make_png(), "image/png")},
                            data={"reference_category": "ENVIRONMENT_REFERENCE",
                                  "environment_label": "studio test alley",
                                  "mime_type": "image/png",
                                  "license_metadata": '{"license_ref": "owner-produced"}',
                                  "source_type": "external_import"})
    assert reference.status_code == 201, reference.text
    reference_id = reference.json()["reference_id"]

    blocked = client.post("/rights", json={
        "subject_type": "REFERENCE", "subject_id": reference_id,
        "rights_status": "PROHIBITED", "notes": "unlicensed third-party footage"})
    assert blocked.status_code == 201

    request = client.post(f"/jobs/{pipeline_job['job_id']}/generation-requests", json={
        "provider_id": "mock_visual", "operation": "generate_image",
        "prompt": "alley", "reference_asset_ids": [reference.json()["reference_id"]]})
    assert request.status_code == 201
    validated = client.post(f"/generation-requests/{request.json()['request_id']}/validate",
                            json={})
    assert validated.json()["status"] == "REJECTED"
    assert "RIGHTS_PROHIBITED" in {r["code"] for r in validated.json()["reasons"]}
