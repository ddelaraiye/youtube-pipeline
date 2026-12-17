"""P1 Studio shell: static UI is served by the canonical FastAPI app."""
from __future__ import annotations


def test_studio_home_and_static_assets_are_served(client):
    page = client.get("/studio/")
    assert page.status_code == 200
    assert "AVP" in page.text and "YOUR PRODUCTION DESK" in page.text
    assert 'id="new-production-dialog"' in page.text

    script = client.get("/studio/studio.js")
    assert script.status_code == 200
    assert "async function loadStudio" in script.text
    assert 'api("/jobs?limit=100")' in script.text
    assert 'api("/allowance/status?provider_id=flow")' in script.text
    assert 'api(`/jobs/${encodeURIComponent(jobId)}/transitions`)' in script.text

    styles = client.get("/studio/studio.css")
    assert styles.status_code == 200
    assert ".app-shell" in styles.text


def test_application_root_redirects_to_studio(client):
    response = client.get("/", follow_redirects=False)
    assert response.status_code in (307, 308)
    assert response.headers["location"] == "/studio/"


def test_studio_archived_productions_get_archived_caption(client):
    script = client.get("/studio/studio.js").text
    # Archived productions are stopped records: their stage caption must
    # read "Archived here", not fall back to "Current stage" (defect fixed
    # on the P1 branch; see TECHNICAL_AUDIT.md A-07).
    assert 'job.current_state === "ARCHIVED" ? "Archived here"' in script
    assert '"FAILED", "CANCELLED", "ARCHIVED", "PAUSED_ALLOWANCE_EXHAUSTED"' in script


def test_studio_production_api_contract_pins_profile_and_exposes_history(client):
    profiles = client.get("/profiles").json()
    profile = next(item for item in profiles
                   if item["profile_id"] == "prof_action_cinematic")

    created = client.post("/jobs", json={
        "title": "Studio intake contract",
        "idea_text": "A short story about a courier crossing the city at dawn.",
        "profile_id": profile["profile_id"],
        "profile_version": profile["version"],
    })
    assert created.status_code == 201
    job = created.json()
    job_id = job["job_id"]
    assert job["profile_id"] == profile["profile_id"]
    assert job["profile_version"] == profile["version"]

    listed = client.get("/jobs?limit=100").json()
    assert any(item["job_id"] == job_id for item in listed)
    detail = client.get(f"/jobs/{job_id}")
    assert detail.status_code == 200
    assert detail.json()["current_state"] == "IDEA"

    transition = client.post(f"/jobs/{job_id}/transitions", json={
        "to_state": "RESEARCHING",
        "actor": "studio-test",
        "reason": "verify production history contract",
    })
    assert transition.status_code == 201
    refreshed = client.get(f"/jobs/{job_id}").json()
    assert refreshed["current_state"] == "RESEARCHING"
    assert refreshed["current_stage"] == "RESEARCH"

    history = client.get(f"/jobs/{job_id}/transitions")
    events = client.get(f"/jobs/{job_id}/events?limit=30")
    assert history.status_code == 200 and history.json()
    assert events.status_code == 200 and isinstance(events.json(), list)


def test_studio_p2_workspace_markers(client):
    """P2: the production workspace, creative library and the real M1-M4
    endpoints the browser calls must all be present in the shipped assets."""
    page = client.get("/studio/").text
    assert 'id="creative-view"' in page
    assert 'id="workspace-dialog"' in page
    assert 'data-view="creative"' in page
    assert "Distribution" in page and "nav-future" in page

    script = client.get("/studio/studio.js").text
    assert "renderContentTab" in script and "renderAssetsTab" in script
    assert "renderAssemblyTab" in script and "renderReviewTab" in script
    assert "/content-pipeline" in script
    assert "/generation-requests/" in script
    assert "/timelines" in script and "/renders" in script
    assert "/assets/" in script and "/file" in script
    assert 'actor: "studio-operator"' in script
    assert "PAUSED_ALLOWANCE_EXHAUSTED" in script
    assert "async function loadCreative" in script

    styles = client.get("/studio/studio.css").text
    assert ".workspace-tabs" in styles and ".action-bar" in styles
