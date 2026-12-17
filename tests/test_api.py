"""M1 acceptance: FastAPI endpoints function with consistent errors."""
from __future__ import annotations


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok" and body["wal_mode"] is True
    # M3 adds migration 0005 (creative layer); P3 adds 0007; P4 adds 0008
    # (distribution) - list extended accordingly, migrations stay additive
    assert body["schema_migrations"] == ["0001_core.sql", "0002_assets.sql",
                                         "0003_operations.sql",
                                         "0004_content_intelligence.sql",
                                         "0005_creative_layer.sql", "0006_media_rendering.sql",
                                         "0007_qa_editorial.sql",
                                         "0008_distribution.sql"]
    assert body["paid_ops_enabled"] is False


def test_job_endpoints(client):
    r = client.post("/jobs", json={"title": "API job", "idea_text": "an idea",
                                   "budget_cap_minor": 1000})
    assert r.status_code == 201
    job = r.json()
    assert job["current_state"] == "IDEA"
    job_id = job["job_id"]
    assert client.get(f"/jobs/{job_id}").status_code == 200
    assert client.get("/jobs").json()[0]["job_id"] == job_id
    # valid transition
    r = client.post(f"/jobs/{job_id}/transitions",
                    json={"to_state": "RESEARCHING", "actor": "api-test",
                          "reason": "accepted"})
    assert r.status_code == 201 and r.json()["to_state"] == "RESEARCHING"
    # invalid transition -> 409 consistent envelope + BYPASS_BLOCKED event
    r = client.post(f"/jobs/{job_id}/transitions", json={"to_state": "PUBLISHED"})
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "INVALID_TRANSITION"
    events = client.get(f"/jobs/{job_id}/events").json()
    assert any(e["outcome"] == "BYPASS_BLOCKED" for e in events)
    # transitions history
    assert client.get(f"/jobs/{job_id}/transitions").json()[0]["actor"] == "api-test"
    # unknown job -> 404 envelope
    r = client.get("/jobs/job_missing")
    assert r.status_code == 404 and r.json()["error"]["code"] == "NOT_FOUND"


def test_request_validation_error_envelope(client):
    r = client.post("/jobs", json={"title": ""})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "REQUEST_VALIDATION_FAILED"


def test_failure_recording_does_not_change_state(client):
    job_id = client.post("/jobs", json={"title": "fail job"}).json()["job_id"]
    client.post(f"/jobs/{job_id}/transitions", json={"to_state": "RESEARCHING"})
    r = client.post(f"/jobs/{job_id}/failures",
                    json={"error_class": "TRANSIENT", "detail": "provider 500"})
    assert r.status_code == 200 and r.json()["job_state_unchanged"] is True
    assert client.get(f"/jobs/{job_id}").json()["current_state"] == "RESEARCHING"
    r = client.post(f"/jobs/{job_id}/failures",
                    json={"error_class": "CATASTROPHIC", "detail": "bad class"})
    assert r.status_code == 422


def test_manifest_endpoints(client, job_id):
    """Manifest storage semantics (M1) with the M2 validation gate: arbitrary
    content can be stored as an immutable version, but the validate endpoint
    now runs the M2 validator - unstructured content can never be marked
    validated (M2 directive section H)."""
    r = client.post(f"/jobs/{job_id}/manifests",
                    json={"content": {"shots": [1, 2]}})
    assert r.status_code == 201
    manifest = r.json()
    assert manifest["version"] == 1 and manifest["validated"] == 0
    m2 = client.post(f"/jobs/{job_id}/manifests",
                     json={"content": {"shots": [1, 2, 3]}}).json()
    assert m2["version"] == 2  # immutable versions, new row per revision
    content = client.get(f"/jobs/{job_id}/manifests/{manifest['manifest_id']}/content")
    assert content.json() == {"shots": [1, 2]}
    # M2 gate: validation runs; unstructured stub content fails and the
    # manifest stays unvalidated
    result = client.post(f"/jobs/{job_id}/manifests/{manifest['manifest_id']}/validate")
    assert result.status_code == 200
    body = result.json()
    assert body["passed"] is False and body["validated"] is False
    assert any(e["code"] == "MANIFEST_FIELD_MISSING" for e in body["errors"])
    assert client.get(f"/jobs/{job_id}/manifests/{manifest['manifest_id']}").json()["validated"] == 0


def test_asset_endpoints(client, job_id):
    r = client.post(f"/jobs/{job_id}/assets",
                    files={"file": ("key.png", b"pngbytes", "image/png")},
                    data={"asset_type": "IMAGE", "source_type": "system_generated",
                          "generation_prompt": "test"})
    assert r.status_code == 201
    asset = r.json()
    assert asset["sha256"] is not None and asset["approval_status"] == "GENERATED"
    # checksum verified via content endpoint
    r = client.get(f"/assets/{asset['asset_id']}/content")
    assert r.json()["computed_sha256"] == asset["sha256"]
    # approval flow: GENERATED -> VALIDATED -> APPROVED
    r = client.post(f"/assets/{asset['asset_id']}/approval",
                    json={"approval_status": "VALIDATED"})
    assert r.json()["approval_status"] == "VALIDATED"
    r = client.post(f"/assets/{asset['asset_id']}/approval",
                    json={"approval_status": "APPROVED"})
    assert r.json()["approval_status"] == "APPROVED"
    # supersede via API
    r = client.post(f"/assets/{asset['asset_id']}/supersede",
                    files={"file": ("v2.png", b"pngbytes-v2", "image/png")},
                    data={"source_type": "system_generated"})
    assert r.status_code == 201
    old = client.get(f"/assets/{asset['asset_id']}").json()
    assert old["approval_status"] == "SUPERSEDED"
    assert old["superseded_by"] == r.json()["asset_id"]


def test_imported_asset_license_rule_via_api(client, job_id):
    r = client.post(f"/jobs/{job_id}/assets",
                    files={"file": ("ext.png", b"ext", "image/png")},
                    data={"asset_type": "IMAGE", "source_type": "external_import"})
    asset_id = r.json()["asset_id"]
    r = client.post(f"/assets/{asset_id}/approval", json={"approval_status": "VALIDATED"})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "LICENSE_METADATA_REQUIRED"
    r = client.post(f"/assets/{asset_id}/approval",
                    json={"approval_status": "VALIDATED",
                          "license_metadata": {"license": "CC0"}})
    assert r.status_code == 200


def test_allowance_endpoints(client):
    r = client.get("/allowance/status", params={"provider_id": "flow"})
    windows = r.json()["windows"]
    assert windows[0]["units_granted"] == 50 and windows[0]["remaining"] == 50
    r = client.post("/allowance/consume",
                    json={"provider_id": "flow", "units": 30})
    assert r.json()["remaining"] == 20
    r = client.post("/allowance/consume",
                    json={"provider_id": "flow", "units": 25})
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "ALLOWANCE_EXHAUSTED"
    # explicit window creation for another provider
    r = client.post("/allowance/windows",
                    json={"provider_id": "kaggle", "allowance_class": "INTRODUCTORY",
                          "window_type": "ONE_TIME", "units_granted": 30,
                          "units_type": "gpu_hours"})
    assert r.status_code == 201


def test_operation_idempotency_via_api(client, job_id):
    body = {"job_id": job_id, "stage": "RESEARCH", "operation": "mock_research",
            "payload": {"q": "test"}}
    r1 = client.post("/operations/run", json=body)
    assert r1.json()["status"] == "EXECUTED"
    r2 = client.post("/operations/run", json=body)
    assert r2.json()["status"] == "SKIPPED"
    assert r1.json()["result"] == r2.json()["result"]
    key = r1.json()["operation_key"]
    rec = client.get(f"/operations/{key}")
    assert rec.json()["status"] == "SUCCEEDED"


def test_paid_provider_endpoint_structurally_blocked(client, job_id):
    r = client.post("/providers/mock_paid/execute",
                    json={"operation": "generate_image", "payload": {"p": 1},
                          "job_id": job_id})
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "PAID_OPS_DISABLED"


def test_free_provider_via_api_consumes_allowance(client, job_id):
    r = client.post("/providers/mock_free/execute",
                    json={"operation": "generate_text", "payload": {"p": 1},
                          "job_id": job_id})
    assert r.status_code == 200 and r.json()["usage"]["units"] == 1
    # drain the 50-credit day window, then the next call must refuse pre-flight
    for _ in range(49):
        client.post("/providers/mock_free/execute",
                    json={"operation": "generate_text", "payload": {}, "job_id": job_id})
    r = client.post("/providers/mock_free/execute",
                    json={"operation": "generate_text", "payload": {}, "job_id": job_id})
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "ALLOWANCE_EXHAUSTED"
