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
