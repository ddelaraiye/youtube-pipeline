"""M2 acceptance: the content-intelligence HTTP surface works end-to-end and
keeps the M1 error-envelope contract."""
from __future__ import annotations

IDEA_BODY = {
    "title": "Rooftop chase at dawn",
    "description": "A courier is chased across city rooftops by a drone.",
    "intended_audience": "action short-film fans, 18-34",
    "format": "prof_action_cinematic",
    "language": "en",
    "target_duration_seconds": 60,
    "creative_direction": "High contrast, dawn light.",
}


def _run_to_script(client, job_id):
    r = client.post(f"/jobs/{job_id}/scripts/generate", json={})
    assert r.status_code == 201, r.json()
    r = client.post(f"/jobs/{job_id}/scripts/approve", json={})
    assert r.status_code == 200
    r = client.post(f"/jobs/{job_id}/scene-breakdown")
    assert r.status_code == 201


def test_idea_and_profile_endpoints(client):
    r = client.post("/ideas", json=IDEA_BODY)
    assert r.status_code == 201
    idea = r.json()
    assert idea["idea_id"].startswith("idea_")
    # required-field validation -> consistent 422 envelope
    bad = {**IDEA_BODY, "title": ""}
    r = client.post("/ideas", json=bad)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "REQUEST_VALIDATION_FAILED"
    # profiles
    r = client.get("/profiles")
    assert r.status_code == 200
    ids = {p["profile_id"] for p in r.json()}
    assert {"prof_action_cinematic", "prof_animated_explainer",
            "prof_faceless_narrated", "prof_educational",
            "prof_documentary"} <= ids
    r = client.get("/profiles/prof_documentary")
    assert r.json()["definition"]["default_route"] == "imported_media"
    assert client.get("/profiles/prof_missing").status_code == 404


def test_full_content_flow_via_api(client):
    idea = client.post("/ideas", json=IDEA_BODY).json()
    job = client.post(f"/ideas/{idea['idea_id']}/jobs", json={}).json()
    job_id = job["job_id"]
    assert job["idea"]["idea_id"] == idea["idea_id"]
    assert client.get(f"/jobs/{job_id}/idea").json()["idea"]["language"] == "en"
    # the job starts in IDEA; move to RESEARCHING via the state machine
    client.post(f"/jobs/{job_id}/transitions",
                json={"to_state": "RESEARCHING", "actor": "api", "reason": "accept"})
    _run_to_script(client, job_id)
    assert client.get(f"/jobs/{job_id}").json()["current_state"] == "SCRIPT_READY"

    # script listing + content
    scripts = client.get(f"/jobs/{job_id}/scripts").json()
    assert len(scripts) == 1 and scripts[0]["source"] == "generated"
    script_id = scripts[0]["script_id"]
    content = client.get(f"/jobs/{job_id}/scripts/{script_id}/content").json()
    assert content["title"] == IDEA_BODY["title"]

    # manual edit resubmission creates v2 (preserving v1)
    edited = dict(content)
    edited["premise"] = "Revised premise."
    r = client.post(f"/jobs/{job_id}/scripts/{script_id}/manual-edit",
                    json={"content": edited, "change_note": "premise revision"})
    assert r.status_code == 201 and r.json()["version"] == 2
    with_change = client.post(f"/jobs/{job_id}/scripts/{script_id}/manual-edit",
                              json={"content": edited})
    assert with_change.status_code == 422  # change_note required

    # breakdown + shots + references
    bd = client.get(f"/jobs/{job_id}/scenes").json()
    scene_id = bd["scenes"][0]["scene_id"]
    shot_id = bd["scenes"][0]["shots"][0]["shot_id"]
    assert client.get(f"/scenes/{scene_id}").status_code == 200
    assert client.get(f"/shots/{shot_id}").json()["route_id"] == "flow_assisted"
    r = client.post(f"/jobs/{job_id}/references",
                    json={"reference_kind": "CHARACTER", "scene_id": scene_id,
                          "label": "COURIER", "description": "lead"})
    assert r.status_code == 201 and r.json()["ref_mode"] == "logical"

    # manifest build + validate (gated)
    r = client.post(f"/jobs/{job_id}/manifest/build")
    assert r.status_code == 201
    body = r.json()
    assert body["validation"]["passed"] is True
    assert body["validation"]["production_ready"] is True
    assert body["manifest"]["validated"] == 1
    assert client.get(f"/jobs/{job_id}").json()["current_state"] == "PLANNING"
    manifest_id = body["manifest"]["manifest_id"]
    stored = client.get(f"/jobs/{job_id}/manifests/{manifest_id}/content").json()
    assert stored["manifest_schema_version"] == "1.0"
    # validation endpoint re-runs the full gate
    r = client.post(f"/jobs/{job_id}/manifests/{manifest_id}/validate")
    assert r.status_code == 200 and r.json()["passed"] is True


def test_route_assignment_api(client):
    idea = client.post("/ideas", json=IDEA_BODY).json()
    job_id = client.post(f"/ideas/{idea['idea_id']}/jobs", json={}).json()["job_id"]
    client.post(f"/jobs/{job_id}/transitions", json={"to_state": "RESEARCHING"})
    _run_to_script(client, job_id)
    shot_id = client.get(f"/jobs/{job_id}/scenes").json()["scenes"][0]["shots"][0]["shot_id"]
    # unknown route -> actionable 422
    r = client.post(f"/shots/{shot_id}/route", json={"route_id": "browser_automation"})
    assert r.status_code == 422
    assert "unknown production route" in r.json()["error"]["detail"]
    # procedural without spec -> 422
    r = client.post(f"/shots/{shot_id}/route", json={"route_id": "procedural"})
    assert r.status_code == 422
    # valid reassignment
    r = client.post(f"/shots/{shot_id}/route",
                    json={"route_id": "procedural",
                          "procedural_spec": "Blender kinetic text"})
    assert r.status_code == 200
    assert r.json()["route_id"] == "procedural"


def test_provider_listing_shows_no_connected_live_lane(client):
    body = client.get("/providers").json()["declarations"]
    by_id = {d["provider_id"]: d for d in body}
    assert by_id["gemini_text"]["connected"] is False
    assert by_id["flow"]["connected"] is False
    # M3 adds mock_visual/mock_voice (mock lanes) + asset_import (manual
    # lane); the intent stands: every CONNECTED lane is a mock or a manual
    # lane - no live provider adapter exists anywhere
    connected = {d["provider_id"] for d in body if d["connected"]}
    assert connected == {"mock_free", "mock_text", "mock_paid",
                         "mock_visual", "mock_voice", "asset_import"}
    for pid in connected:
        assert by_id[pid]["lane"] in {"mock", "manual_assisted"}


def test_content_pipeline_endpoint(client):
    idea = client.post("/ideas", json=IDEA_BODY).json()
    job_id = client.post(f"/ideas/{idea['idea_id']}/jobs", json={}).json()["job_id"]
    r = client.post(f"/jobs/{job_id}/content-pipeline", json={})
    assert r.status_code == 200 and r.json()["status"] == "SUCCEEDED"
    # interrupted before build_manifest by design; resume completes it
    r = client.post(f"/jobs/{job_id}/content-pipeline", json={"resume": True})
    assert r.status_code == 200
    assert "production_ready=True" in r.json()["result"]["notes"][-1]
    assert client.get(f"/jobs/{job_id}").json()["current_state"] == "PLANNING"
