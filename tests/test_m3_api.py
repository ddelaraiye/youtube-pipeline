"""M3 acceptance §12.17: the creative-production HTTP surface end-to-end,
with the M1/M2 error-envelope contract intact."""
from __future__ import annotations

import pytest


CHARACTER_BODY = {
    "name": "Kira Vale",
    "description": "Recurring rooftop courier - VS-1 series protagonist.",
    "narrative_role": "PROTAGONIST",
    "personality": "resourceful, guarded",
    "backstory": "Ex-messenger who knows every roof in the district",
    "ownership": {"origin": "fictional original character"},
}

VOICE_BODY = {
    "name": "Storyteller A",
    "intended_role": "NARRATION",
    "language": "en",
    "accent_description": "neutral",
    "delivery_instructions": "measured, tense",
}


def _run_to_script(client, job_id):
    assert client.post(f"/jobs/{job_id}/scripts/generate", json={}).status_code == 201
    assert client.post(f"/jobs/{job_id}/scripts/approve", json={}).status_code == 200
    assert client.post(f"/jobs/{job_id}/scene-breakdown").status_code == 201


def test_character_api_surface(client):
    r = client.post("/characters", json=CHARACTER_BODY)
    assert r.status_code == 201
    c = r.json()
    assert c["character_id"].startswith("char_")
    # required-field validation -> consistent 422 envelope
    bad = client.post("/characters", json={**CHARACTER_BODY, "name": ""})
    assert bad.status_code == 422
    assert bad.json()["error"]["code"] == "REQUEST_VALIDATION_FAILED"
    # versions + revise + status endpoints
    v1 = client.post(f"/characters/{c['character_id']}/versions", json={
        "visual_identity": {"appearance": "courier, black undercut"},
        "change_note": "initial"}).json()
    assert v1["version"] == 1
    v2 = client.post(f"/characters/{c['character_id']}/revise", json={
        "visual_identity": {"appearance": "courier, hood up"},
        "change_note": "hood up variant"}).json()
    assert v2["version"] == 2
    missing_note = client.post(f"/characters/{c['character_id']}/revise",
                               json={"visual_identity": {}})
    assert missing_note.status_code == 422
    r = client.post(f"/character-versions/{v1['character_version_id']}/status",
                    json={"status": "APPROVED"})
    assert r.status_code == 200 and r.json()["status"] == "APPROVED"
    # unknown status value -> 409 envelope (approved flow violation)
    r = client.post(f"/character-versions/{v1['character_version_id']}/status",
                    json={"status": "APPROVED"})
    assert r.status_code == 422  # same status
    r = client.get(f"/characters/{c['character_id']}/versions")
    assert [v["version"] for v in r.json()] == [1, 2]
    assert client.get("/characters/char_missing").status_code == 404
    assert client.get("/character-versions/charver_missing").status_code == 404


def test_voice_profile_api(client):
    r = client.post("/voice-profiles", json=VOICE_BODY)
    assert r.status_code == 201
    vp = r.json()
    assert vp["voice_profile_id"].startswith("voice_")
    # cloned without consent refused
    r = client.post("/voice-profiles", json={
        **VOICE_BODY, "name": "Clone",
        "rights_consent": {"cloned": True}})
    assert r.status_code == 422
    listing = client.get("/voice-profiles").json()
    assert any(v["voice_profile_id"] == vp["voice_profile_id"]
               for v in listing)
    assert client.post(
        f"/voice-profiles/{vp['voice_profile_id']}/archive").status_code == 200


def test_reference_api_with_upload(client):
    c = client.post("/characters", json=CHARACTER_BODY).json()
    r = client.post("/references",
                    files={"file": ("face.png", b"face-bytes", "image/png")},
                    data={"reference_category": "CHARACTER_REFERENCE",
                          "character_id": c["character_id"],
                          "source_type": "system_generated"})
    assert r.status_code == 201, r.json()
    ref = r.json()
    assert ref["sha256"] and ref["version"] == 1
    assert ref["rights"]["rights_status"] == "UNVERIFIED"
    # environment category without a label refused
    r = client.post("/references",
                    files={"file": ("x.png", b"x", "image/png")},
                    data={"reference_category": "ENVIRONMENT_REFERENCE"})
    assert r.status_code == 422
    # approval through the M1 flow; VALIDATED without license refused for
    # imports, allowed for system_generated
    r = client.post(f"/references/{ref['reference_id']}/approval",
                    json={"status": "VALIDATED"})
    assert r.status_code == 200
    # supersession endpoint
    r = client.post(f"/references/{ref['reference_id']}/supersede",
                    files={"file": ("face2.png", b"face2", "image/png")},
                    data={"source_type": "system_generated"})
    assert r.status_code == 201 and r.json()["version"] == 2
    listing = client.get("/references",
                         params={"character_id": c["character_id"]}).json()
    assert len(listing) == 1  # superseded hidden by default
    assert client.get("/references/refa_missing").status_code == 404


def test_generation_request_api_full_lifecycle(client):
    idea = client.post("/ideas", json={
        "title": "Rooftop chase at dawn",
        "description": "A courier is chased across city rooftops by a drone.",
        "intended_audience": "action short-film fans",
        "format": "prof_action_cinematic", "language": "en",
        "target_duration_seconds": 60}).json()
    job_id = client.post(f"/ideas/{idea['idea_id']}/jobs", json={}).json()[
        "job_id"]
    client.post(f"/jobs/{job_id}/transitions",
                json={"to_state": "RESEARCHING", "actor": "api",
                      "reason": "accept"})
    _run_to_script(client, job_id)
    built = client.post(f"/jobs/{job_id}/manifest/build").json()
    assert built["validation"]["production_ready"] is True
    manifest = built["manifest"]

    # character + reference provisioning through the API
    c = client.post("/characters", json=CHARACTER_BODY).json()
    v1 = client.post(f"/characters/{c['character_id']}/versions", json={
        "visual_identity": {"appearance": "courier, black undercut"},
        "change_note": "initial"}).json()
    client.post(f"/character-versions/{v1['character_version_id']}/status",
                json={"status": "APPROVED"})
    bd = client.get(f"/jobs/{job_id}/scenes").json()
    scene_id = bd["scenes"][0]["scene_id"]
    shot_id = bd["scenes"][0]["shots"][0]["shot_id"]
    assoc = client.post(
        f"/character-versions/{v1['character_version_id']}/associations",
        json={"job_id": job_id, "scene_id": scene_id, "shot_id": shot_id,
              "role_in_scene": "protagonist"})
    assert assoc.status_code == 201
    listing = client.get(f"/jobs/{job_id}/character-associations").json()
    assert len(listing) == 1
    ref = client.post("/references",
                      files={"file": ("face.png", b"face", "image/png")},
                      data={"reference_category": "CHARACTER_REFERENCE",
                            "character_id": c["character_id"],
                            "source_type": "system_generated"}).json()
    client.post(f"/references/{ref['reference_id']}/approval",
                json={"status": "VALIDATED"})

    # generation request lifecycle via API
    req = client.post(f"/jobs/{job_id}/generation-requests", json={
        "provider_id": "mock_visual", "operation": "generate_image",
        "prompt": "Kira vaults the rooftop gap",
        "parameters": {"resolution": "720p"},
        "scene_id": scene_id, "shot_id": shot_id,
        "character_version_ids": [v1["character_version_id"]],
        "reference_asset_ids": [ref["reference_id"]],
        "manifest_id": manifest["manifest_id"],
        "manifest_version": manifest["version"]})
    assert req.status_code == 201, req.json()
    request_id = req.json()["request_id"]
    v = client.post(f"/generation-requests/{request_id}/validate")
    assert v.status_code == 200 and v.json()["status"] == "READY"
    e = client.post(f"/generation-requests/{request_id}/execute")
    assert e.status_code == 200 and e.json()["status"] == "COMPLETED"
    asset_id = e.json()["output_asset_ids"][0]
    body = client.get(f"/generation-requests/{request_id}").json()
    assert body["output_asset_ids"] == [asset_id]
    attempts = client.get(f"/generation-requests/{request_id}/attempts").json()
    assert len(attempts) == 1 and attempts[0]["status"] == "SUCCEEDED"
    # re-execution is idempotent (no duplicate)
    e2 = client.post(f"/generation-requests/{request_id}/execute")
    assert e2.status_code == 200 and e2.json()["reused"] is True

    # rights endpoints
    r = client.post("/rights", json={
        "subject_type": "ASSET", "subject_id": asset_id,
        "rights_status": "CLEARED"})
    assert r.status_code == 422  # evidence required
    r = client.post("/rights", json={
        "subject_type": "ASSET", "subject_id": asset_id,
        "rights_status": "CLEARED",
        "evidence": {"source_attribution": "owner-generated mock output"}})
    assert r.status_code == 201
    listing = client.get("/rights",
                         params={"subject_type": "ASSET",
                                 "subject_id": asset_id}).json()
    # system UNVERIFIED (mock output) + the owner's evidence-backed CLEARED
    assert len(listing) == 2
    assert {r["rights_status"] for r in listing} == {"UNVERIFIED", "CLEARED"}
    # rejected request surface: a connected mock that does not declare the
    # requested operation rejects at validation (script requests are not
    # part of the M3 asset-generation surface -> 422 at creation)
    r = client.post(f"/jobs/{job_id}/generation-requests", json={
        "provider_id": "gemini_text", "operation": "generate_script"})
    assert r.status_code == 422
    req2 = client.post(f"/jobs/{job_id}/generation-requests", json={
        "provider_id": "mock_free", "operation": "generate_video"}).json()
    v2 = client.post(f"/generation-requests/{req2['request_id']}/validate")
    assert v2.json()["status"] == "REJECTED"
    assert client.get("/generation-requests/genreq_missing").status_code == 404
