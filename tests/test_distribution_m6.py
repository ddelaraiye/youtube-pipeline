"""P4 distribution integration: approved-render gate, metadata validation,
distribution persistence, idempotency, adapter contract, OAuth/credential
handling, upload success/failure/interruption paths, publication tracking,
manual mode and Studio integration.

Everything runs against REAL FFmpeg renders produced through the M4 pipeline
and the SAME HTTP endpoints the Studio Distribution tab calls. The platform
is a mocked adapter implementing the distribution contract - no test touches
a real YouTube account, and no test performs live network I/O.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from avp import errors  # noqa: E402
from avp.db import connect, utc_now_iso  # noqa: E402
from avp.distribution.base import (  # noqa: E402
    DistributionAdapter,
    PlatformAdapterError,
    PlatformAuthExpired,
    PlatformOutcomeUnknown,
    PlatformUploadInterrupted,
    retry_semantics,
)
from avp.distribution.service import (  # noqa: E402
    DistributionService,
    video_id_from_url,
)
from avp.distribution.youtube import (  # noqa: E402
    YOUTUBE_UPLOAD_SCOPE,
    validate_youtube_metadata,
    video_url_for,
    YouTubeAdapter,
)
from avp.service.routes_m6 import get_distribution_service  # noqa: E402
from avp.storage import StorageBackend  # noqa: E402
from m4_helpers import register_audio, seed_visuals  # noqa: E402
from media_fixtures import make_png  # noqa: E402
from test_qa_editorial_m5 import (  # noqa: E402
    make_render,
    render_output_path,
    send_to_review,
)

METADATA = {
    "title": "Rooftop chase at dawn",
    "description": "A courier is chased across city rooftops by a drone.",
    "tags": ["shortfilm", "action"],
    "category_id": "22",
    "privacy_status": "private",
}


# ---------------------------------------------------------------------------
# mocked platform adapter + DI override
# ---------------------------------------------------------------------------
class FakeAdapter(DistributionAdapter):
    platform = "youtube"

    def __init__(self, behavior: dict | None = None):
        self.behavior = dict(behavior or {})
        self.calls: list[tuple] = []

    def configured(self) -> bool:
        return self.behavior.get("configured", True)

    def account_status(self, account_id: str | None) -> dict:
        if not self.configured():
            return {"state": "NOT_CONFIGURED", "configured": False,
                    "detail": "mock: no client configuration"}
        return {"state": "CONNECTED", "configured": True,
                "detail": "mock: connected"}

    def validate_metadata(self, metadata: dict) -> list[str]:
        # the mock enforces the REAL YouTube field limits so limit tests run
        # through the full stack; behaviour differences live elsewhere
        return validate_youtube_metadata(metadata)

    def preflight(self, *, metadata: dict, output_path: Path,
                  account_id: str | None) -> dict:
        if not self.configured():
            return {"blockers": ["mock: no platform credentials configured"
                                 " (use the manual export path or connect"
                                 " the account)"], "warnings": []}
        return {"blockers": [], "warnings": ["mock: upload consumes quota"]}

    def start_upload(self, *, output_path: Path, metadata: dict,
                     account_id: str | None, on_progress=None) -> dict:
        self.calls.append(("start", output_path.name))
        size = output_path.stat().st_size
        script = self.behavior.get("start_upload")
        if script == "interrupted":
            raise PlatformUploadInterrupted(
                "https://session.example/upload_id=abc", size // 2,
                "connection lost mid-upload")
        if script == "outcome_unknown":
            raise PlatformOutcomeUnknown(
                "https://session.example/upload_id=abc", size,
                "final chunk response lost")
        if script == "quota":
            raise PlatformAdapterError("QUOTA_EXCEEDED", "quotaExceeded")
        if script == "auth_expired":
            raise PlatformAuthExpired(
                "AUTH_EXPIRED", "refresh token rejected by Google")
        on_progress and on_progress(size)
        return {"video_id": "vid_mock_123",
                "session_uri": "https://session.example/upload_id=abc",
                "response": {"id": "vid_mock_123"}}

    def resume_upload(self, *, session_uri: str, output_path: Path,
                      bytes_already_uploaded: int, metadata: dict,
                      account_id: str | None, on_progress=None) -> dict:
        self.calls.append(("resume", session_uri, bytes_already_uploaded))
        size = output_path.stat().st_size
        if self.behavior.get("resume") == "session_gone":
            raise PlatformAdapterError(
                "SESSION_EXPIRED", "mock: session no longer exists")
        on_progress and on_progress(size)
        return {"video_id": "vid_mock_123", "session_uri": session_uri,
                "response": {"id": "vid_mock_123"}}

    def reconcile(self, *, session_uri: str, total_bytes: int) -> dict:
        self.calls.append(("reconcile", session_uri))
        mode = self.behavior.get("reconcile", "completed")
        if mode == "completed":
            return {"completed": True, "video_id": "vid_mock_reconciled",
                    "bytes_uploaded": total_bytes}
        if mode == "partial":
            return {"completed": False, "bytes_uploaded": total_bytes // 3}
        return {"session_gone": True}

    def publication_status(self, *, video_id: str,
                           account_id: str | None) -> dict:
        self.calls.append(("publication", video_id))
        mode = self.behavior.get("publication", "processed")
        if mode == "processing":
            return {"video_id": video_id, "found": True,
                    "video_url": video_url_for(video_id),
                    "upload_status": "uploaded",
                    "processing_status": "processing",
                    "privacy_status": "private"}
        if mode == "rejected":
            return {"video_id": video_id, "found": True,
                    "video_url": video_url_for(video_id),
                    "upload_status": "rejected",
                    "processing_status": None,
                    "privacy_status": None,
                    "rejection_reason": "terms of service"}
        return {"video_id": video_id, "found": True,
                "video_url": video_url_for(video_id),
                "upload_status": "processed",
                "processing_status": "succeeded",
                "privacy_status": "private"}

    def set_thumbnail(self, *, video_id: str, thumbnail_path: Path,
                      account_id: str | None) -> dict:
        self.calls.append(("thumbnail", video_id))
        return {"thumbnail_set": True, "video_id": video_id}


@pytest.fixture
def fake_adapter(client, conn, settings):
    """Installs a mocked platform adapter behind the same DI seam the routes
    use; the Studio-facing endpoints then run against the mock. Uploads run
    synchronously in tests (the Studio keeps the background thread)."""
    storage = StorageBackend(settings.storage_root)
    adapter = FakeAdapter()
    client.app.state.distribution_background_uploads = False

    def install(**behavior):
        adapter.behavior.update(behavior)

        def factory(platform: str) -> FakeAdapter:
            if platform != "youtube":
                raise errors.InvalidStateValueError(
                    f"no distribution adapter available for platform"
                    f" {platform!r}", allowed=["youtube"])
            return adapter

        client.app.dependency_overrides[get_distribution_service] = lambda: (
            DistributionService(conn, storage, settings,
                                adapter_factory=factory))
        return adapter

    yield install
    client.app.dependency_overrides.clear()


def approve_render(client, job_id, render_id, actor="p4-test") -> dict:
    # exact P3 path: QA run moves the job RENDERING -> QA; then
    # QA -> REVIEW_REQUIRED; then the checksum-bound approval
    client.post(f"/jobs/{job_id}/qa-reports", json={"render_id": render_id})
    send_to_review(client, job_id)
    r = client.post(f"/jobs/{job_id}/approvals",
                    json={"render_id": render_id, "approver": actor})
    assert r.status_code == 201, r.text
    return r.json()


def error_code(response) -> str:
    return response.json()["error"]["code"]


def make_thumbnail(conn, settings, job_id):
    storage = StorageBackend(settings.storage_root)
    from avp.repos import AssetsRepo
    return AssetsRepo(conn, storage).register(
        asset_type="THUMBNAIL", file_name="cover.png",
        data=make_png(64, 36), job_id=job_id, mime_type="image/png",
        source_type="system_generated")


def make_thumbnail_foreign(conn, settings):
    """A registry (job-independent) THUMBNAIL - acceptable for distribution."""
    return make_thumbnail(conn, settings, None)


def prepare_distribution(client, job_id, render_id, metadata=None, **extra):
    body = {"render_id": render_id, "platform": "youtube",
            "metadata": dict(METADATA if metadata is None else metadata)}
    body.update(extra)
    return client.post(f"/jobs/{job_id}/distributions", json=body)


# ---------------------------------------------------------------------------
# eligibility + the approval gate
# ---------------------------------------------------------------------------
def test_prepare_binds_the_exact_approved_render(client, conn, settings,
                                                 pipeline_job, fake_adapter):
    fake_adapter()
    storage, job_id, tl, render = make_render(client, conn, settings,
                                              pipeline_job)
    eligibility = client.get(
        f"/renders/{render['render_id']}/distribution-eligibility").json()
    assert eligibility["eligible"] is False
    assert any(b["code"] == "NO_VALID_APPROVAL" for b in eligibility["blockers"])
    approval = approve_render(client, job_id, render["render_id"])
    eligibility = client.get(
        f"/renders/{render['render_id']}/distribution-eligibility").json()
    assert eligibility["eligible"] is True
    assert eligibility["approval"]["approval_id"] == approval["approval_id"]

    r = prepare_distribution(client, job_id, render["render_id"])
    assert r.status_code == 201, r.text
    dist = r.json()
    assert dist["status"] == "READY"
    assert dist["render_id"] == render["render_id"]
    assert dist["render_identity"] == render["render_identity"]
    assert dist["output_sha256"] == render["output_sha256"]
    assert dist["approval_id"] == approval["approval_id"]
    assert dist["approval_verified_sha256"] == render["output_sha256"]
    assert dist["metadata_revision"] == 1
    assert dist["metadata"]["title"] == METADATA["title"]
    # consumption-time verification advanced the job exactly once, and
    # distribution itself never touches production job state
    assert client.get(f"/jobs/{job_id}").json()["current_state"] == \
        "APPROVAL_VERIFIED"

    # approved-renders list drives the Studio's distribution start screen
    listed = client.get(f"/jobs/{job_id}/approved-renders").json()["renders"]
    assert [item["render_id"] for item in listed if item["eligible"]] == \
        [render["render_id"]]

    events = client.get(f"/jobs/{job_id}/events").json()
    ops = [e["operation"] for e in events]
    assert "distribution_prepare" in ops


def test_prepare_rejects_render_without_approval(client, conn, settings,
                                                 pipeline_job, fake_adapter):
    fake_adapter()
    storage, job_id, tl, render = make_render(client, conn, settings,
                                              pipeline_job)
    r = prepare_distribution(client, job_id, render["render_id"])
    assert r.status_code == 409
    assert error_code(r) == "DISTRIBUTION_NOT_APPROVED"


def test_prepare_rejects_invalidated_approval(client, conn, settings,
                                              pipeline_job, fake_adapter):
    fake_adapter()
    storage, job_id, tl, render_a = make_render(client, conn, settings,
                                                pipeline_job)
    # a second, DIFFERENT timeline built before leaving the work stage
    # (same pattern as the P3 invalidation test)
    narr = register_audio(conn, storage, pipeline_job, seconds=3.0, freq=466)
    tl2 = client.post(f"/jobs/{job_id}/timelines", json={
        "audio_tracks": [{"kind": "NARRATION", "asset_id": narr["asset_id"],
                          "volume_db": 2.0}],
        "output_overrides": {"video_preset": "ultrafast",
                             "video_quality_crf": 28, "frame_rate": 12}}).json()
    approval = approve_render(client, job_id, render_a["render_id"])
    # a NEW distinct render completes after the approval: the M4 success
    # boundary invalidates the prior approval, and the new render never
    # inherits it
    result = client.post(f"/jobs/{job_id}/renders",
                         json={"timeline_id": tl2["timeline_id"]})
    assert result.status_code == 201, result.text
    render_b = result.json()["render"]
    assert render_b["render_identity"] != render_a["render_identity"]
    assert client.get(
        f"/approvals/{approval['approval_id']}").json()["status"] == \
        "INVALIDATED"
    r = prepare_distribution(client, job_id, render_a["render_id"])
    assert r.status_code == 409
    assert error_code(r) == "DISTRIBUTION_NOT_APPROVED"
    r2 = prepare_distribution(client, job_id, render_b["render_id"])
    assert r2.status_code == 409
    assert error_code(r2) == "DISTRIBUTION_NOT_APPROVED"


def test_prepare_rejects_tampered_output_bytes(client, conn, settings,
                                               pipeline_job, fake_adapter):
    import shutil
    fake_adapter()
    storage, job_id, tl, render = make_render(client, conn, settings,
                                              pipeline_job)
    approval = approve_render(client, job_id, render["render_id"])
    out_path = render_output_path(conn, settings, render)
    backup = out_path.with_suffix(".tamper.bak")
    shutil.copy2(out_path, backup)
    try:
        out_path.write_bytes(b"tampered bytes, not a video")
        r = prepare_distribution(client, job_id, render["render_id"])
        assert r.status_code == 422
        assert error_code(r) == "DISTRIBUTION_RENDER_UNAVAILABLE"
        # the P3 gate invalidated the approval, not the production record
        assert client.get(
            f"/approvals/{approval['approval_id']}").json()["status"] == \
            "INVALIDATED"
        assert client.get(
            f"/jobs/{job_id}").json()["current_state"] == "APPROVED"
    finally:
        shutil.move(str(backup), str(out_path))


# ---------------------------------------------------------------------------
# metadata validation + revisions
# ---------------------------------------------------------------------------
def test_metadata_validation_and_platform_limits(client, conn, settings,
                                                 pipeline_job, fake_adapter):
    fake_adapter()
    storage, job_id, tl, render = make_render(client, conn, settings,
                                              pipeline_job)
    approve_render(client, job_id, render["render_id"])

    # every rejection below creates NO distribution row
    r = prepare_distribution(client, job_id, render["render_id"],
                             metadata={**METADATA, "title": "x" * 101})
    assert r.status_code == 422
    assert error_code(r) == "DISTRIBUTION_METADATA_INVALID"
    assert any("100-character" in e
               for e in r.json()["error"]["extra"]["errors"])

    r = prepare_distribution(client, job_id, render["render_id"],
                             metadata={**METADATA,
                                       "privacy_status": "secret"})
    assert r.status_code == 422

    r = prepare_distribution(client, job_id, render["render_id"],
                             metadata={**METADATA,
                                       "tags": ["t" * 250, "u" * 250]})
    assert r.status_code == 422
    assert any("500-character" in e
               for e in r.json()["error"]["extra"]["errors"])

    r = prepare_distribution(client, job_id, render["render_id"],
                             metadata={**METADATA,
                                       "publish_at": "not-a-date"})
    assert r.status_code == 422
    assert any("RFC3339" in e
               for e in r.json()["error"]["extra"]["errors"])

    r = prepare_distribution(client, job_id, render["render_id"],
                             metadata={**METADATA, "publish_at":
                                       "2026-12-25T15:00:00Z",
                                       "privacy_status": "unlisted"})
    assert r.status_code == 422  # publishAt requires privacyStatus=private

    assert client.get(
        f"/jobs/{job_id}/distributions").json()["distributions"] == []

    # a fully valid package, including publishAt (private) and a thumbnail
    thumb = make_thumbnail(conn, settings, job_id)
    r = prepare_distribution(
        client, job_id, render["render_id"],
        metadata={**METADATA, "publish_at": "2026-12-25T15:00:00Z",
                  "thumbnail_asset_id": thumb["asset_id"]})
    assert r.status_code == 201, r.text
    assert r.json()["metadata"]["thumbnail_asset_id"] == thumb["asset_id"]

    # an unknown thumbnail reference is refused
    dist_id = r.json()["distribution_id"]
    c = client.post(f"/distributions/{dist_id}/cancel",
                    json={"reason": "re-prepare tests"})
    assert c.status_code == 200, c.text
    r = prepare_distribution(client, job_id, render["render_id"],
                             metadata={**METADATA,
                                       "thumbnail_asset_id": "asset_missing"})
    assert r.status_code == 422


def test_metadata_revisions_are_append_only_and_lock_after_confirm(
        client, conn, settings, pipeline_job, fake_adapter):
    fake_adapter()
    storage, job_id, tl, render = make_render(client, conn, settings,
                                              pipeline_job)
    approve_render(client, job_id, render["render_id"])
    dist = prepare_distribution(client, job_id, render["render_id"]).json()

    r = client.post(f"/distributions/{dist['distribution_id']}/metadata",
                    json={"metadata": {**METADATA,
                                       "title": "Rooftop chase (final)"}})
    assert r.status_code == 200, r.text
    assert r.json()["metadata_revision"] == 2
    assert r.json()["preflight_status"] == "STALE"

    revisions = client.get(
        f"/distributions/{dist['distribution_id']}/metadata-revisions"
    ).json()["metadata_revisions"]
    assert [rv["revision_no"] for rv in revisions] == [1, 2]
    assert revisions[0]["metadata"]["title"] == METADATA["title"]

    # append-only is structural
    with pytest.raises(Exception):
        conn.execute("UPDATE distribution_metadata_revisions SET"
                     " metadata_json='{}' WHERE revision_no=1")
    with pytest.raises(Exception):
        conn.execute("DELETE FROM distribution_metadata_revisions WHERE"
                     " revision_no=2")
    conn.rollback()

    # after confirmation metadata is locked
    client.post(f"/distributions/{dist['distribution_id']}/preflight")
    client.post(f"/distributions/{dist['distribution_id']}/confirm", json={})
    r = client.post(f"/distributions/{dist['distribution_id']}/metadata",
                    json={"metadata": {**METADATA, "title": "too late"}})
    assert r.status_code == 409
    assert error_code(r) == "DISTRIBUTION_STATE_REJECTED"


# ---------------------------------------------------------------------------
# persistence, idempotency, duplicate prevention
# ---------------------------------------------------------------------------
def test_active_duplicate_refused_and_cancelled_allows_reprepare(
        client, conn, settings, pipeline_job, fake_adapter):
    fake_adapter()
    storage, job_id, tl, render = make_render(client, conn, settings,
                                              pipeline_job)
    approve_render(client, job_id, render["render_id"])
    dist = prepare_distribution(client, job_id, render["render_id"]).json()
    r = prepare_distribution(client, job_id, render["render_id"])
    assert r.status_code == 409 and error_code(r) == "ALREADY_EXISTS"

    client.post(f"/distributions/{dist['distribution_id']}/cancel",
                json={"reason": "operator changed direction"})
    r = prepare_distribution(client, job_id, render["render_id"])
    assert r.status_code == 201, r.text
    # binding of the cancelled record is immutable evidence
    with pytest.raises(Exception):
        conn.execute("UPDATE distribution_jobs SET render_id='x' WHERE"
                     f" distribution_id='{dist['distribution_id']}'")
    conn.rollback()


def test_completed_publication_blocks_exact_duplicate(client, conn, settings,
                                                      pipeline_job,
                                                      fake_adapter):
    fake_adapter()
    storage, job_id, tl, render = make_render(client, conn, settings,
                                              pipeline_job)
    approve_render(client, job_id, render["render_id"])
    dist = prepare_distribution(client, job_id, render["render_id"]).json()
    dist_id = dist["distribution_id"]
    client.post(f"/distributions/{dist_id}/preflight")
    client.post(f"/distributions/{dist_id}/confirm", json={})
    client.post(f"/distributions/{dist_id}/record-manual-publication",
                json={"video_url": "https://youtu.be/abc123def45",
                      "note": "uploaded manually"})
    state = client.get(f"/distributions/{dist_id}").json()
    assert state["status"] == "COMPLETED"
    assert state["publication_source"] == "MANUAL"
    assert state["upload_status"] == "UNVERIFIED"
    assert state["video_id"] == "abc123def45"
    assert state["video_url"] == video_url_for("abc123def45")

    # exact duplicate refused; corrected metadata is a new intended publication
    r = prepare_distribution(client, job_id, render["render_id"])
    assert r.status_code == 409
    assert error_code(r) == "DISTRIBUTION_ALREADY_COMPLETED"
    r = prepare_distribution(client, job_id, render["render_id"],
                             metadata={**METADATA,
                                       "title": "Rooftop chase (re-cut title)"})
    assert r.status_code == 201, r.text

    # platform status can't be verified for manual records - honestly refused
    r = client.post(f"/distributions/{dist_id}/refresh-publication")
    assert r.status_code == 409


# ---------------------------------------------------------------------------
# preflight / confirm / upload-refusal gates
# ---------------------------------------------------------------------------
def test_confirm_requires_preflight_and_initiate_requires_confirm(
        client, conn, settings, pipeline_job, fake_adapter):
    fake_adapter()
    storage, job_id, tl, render = make_render(client, conn, settings,
                                              pipeline_job)
    approve_render(client, job_id, render["render_id"])
    dist = prepare_distribution(client, job_id, render["render_id"]).json()
    dist_id = dist["distribution_id"]

    r = client.post(f"/distributions/{dist_id}/confirm", json={})
    assert r.status_code == 409  # preflight not run yet
    pre = client.post(f"/distributions/{dist_id}/preflight").json()
    assert pre["status"] == "PASSED"
    assert pre["render_verified"] is True
    r = client.post(f"/distributions/{dist_id}/confirm", json={})
    assert r.status_code == 200
    assert r.json()["status"] == "CONFIRMED"
    r = client.post(f"/distributions/{dist_id}/confirm", json={})
    assert r.status_code == 409

    # stale metadata (edited after preflight) blocks confirmation again
    client.post(f"/distributions/{dist_id}/cancel",
                json={"reason": "flow test"})
    dist2 = prepare_distribution(
        client, job_id, render["render_id"],
        metadata={**METADATA, "title": "Rooftop chase v2"}).json()
    client.post(f"/distributions/{dist2['distribution_id']}/preflight")
    client.post(f"/distributions/{dist2['distribution_id']}/metadata",
                json={"metadata": {**METADATA, "title": "Rooftop chase v3"}})
    state = client.get(f"/distributions/{dist2['distribution_id']}").json()
    assert state["preflight_status"] == "STALE"
    r = client.post(f"/distributions/{dist2['distribution_id']}/confirm",
                    json={})
    assert r.status_code == 409

    # upload initiation is refused before an explicit confirm
    client.post(f"/distributions/{dist2['distribution_id']}/cancel",
                json={"reason": "flow test"})
    dist3 = prepare_distribution(client, job_id, render["render_id"],
                                 metadata={**METADATA,
                                           "title": "Rooftop chase v4"
                                           }).json()
    client.post(f"/distributions/{dist3['distribution_id']}/preflight")
    r = client.post(
        f"/distributions/{dist3['distribution_id']}/initiate-upload")
    assert r.status_code == 409
    assert error_code(r) == "DISTRIBUTION_STATE_REJECTED"


# ---------------------------------------------------------------------------
# upload success / failure / interruption / reconciliation
# ---------------------------------------------------------------------------
def full_ready_flow(client, job_id, render_id, dist_id):
    client.post(f"/distributions/{dist_id}/preflight")
    r = client.post(f"/distributions/{dist_id}/confirm", json={})
    assert r.status_code == 200, r.text


def test_upload_success_path_with_status_tracking(client, conn, settings,
                                                  pipeline_job, fake_adapter):
    adapter = fake_adapter(publication="processing")
    storage, job_id, tl, render = make_render(client, conn, settings,
                                              pipeline_job)
    approve_render(client, job_id, render["render_id"])
    thumb = make_thumbnail(conn, settings, job_id)
    dist = prepare_distribution(
        client, job_id, render["render_id"],
        metadata={**METADATA, "thumbnail_asset_id": thumb["asset_id"]}).json()
    dist_id = dist["distribution_id"]
    full_ready_flow(client, job_id, render["render_id"], dist_id)

    r = client.post(f"/distributions/{dist_id}/initiate-upload")
    assert r.status_code == 200, r.text
    state = r.json()
    assert state["status"] == "PROCESSING"
    assert state["video_id"] == "vid_mock_123"
    assert state["video_url"] == video_url_for("vid_mock_123")
    assert state["upload_status"] == "uploaded"
    assert state["processing_status"] == "processing"
    attempt = state["last_attempt"]
    assert attempt["state"] == "COMPLETED"
    assert attempt["bytes_uploaded"] == attempt["total_bytes"]
    assert attempt["video_id"] == "vid_mock_123"
    assert ("thumbnail", "vid_mock_123") in adapter.calls

    # production record untouched by publishing
    assert client.get(f"/jobs/{job_id}").json()["current_state"] == \
        "APPROVAL_VERIFIED"

    # a completed upload is not a completed publication: tracking continues
    adapter.behavior["publication"] = "processed"
    r = client.post(f"/distributions/{dist_id}/refresh-publication")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "COMPLETED"
    assert r.json()["upload_status"] == "processed"

    events = client.get(f"/jobs/{job_id}/events").json()
    ops = [e["operation"] for e in events]
    assert {"distribution_preflight", "distribution_confirm",
            "distribution_upload_start", "distribution_upload_complete",
            "distribution_thumbnail",
            "distribution_publication_refresh"} <= set(ops)

    # a COMPLETED distribution can never be re-uploaded
    r = client.post(f"/distributions/{dist_id}/retry")
    assert r.status_code == 409
    assert error_code(r) == "DISTRIBUTION_ALREADY_COMPLETED"


def test_upload_rejected_by_platform_fails_publication(client, conn, settings,
                                                       pipeline_job,
                                                       fake_adapter):
    fake_adapter(publication="rejected")
    storage, job_id, tl, render = make_render(client, conn, settings,
                                              pipeline_job)
    approve_render(client, job_id, render["render_id"])
    dist = prepare_distribution(client, job_id, render["render_id"]).json()
    dist_id = dist["distribution_id"]
    full_ready_flow(client, job_id, render["render_id"], dist_id)
    state = client.post(
        f"/distributions/{dist_id}/initiate-upload").json()
    assert state["status"] == "FAILED"
    assert state["failure_code"] == "PLATFORM_REJECTED"
    assert "terms of service" in (state["failure_detail"] or "")


def test_interrupted_upload_resumes_from_recorded_offset(client, conn,
                                                         settings,
                                                         pipeline_job,
                                                         fake_adapter):
    adapter = fake_adapter(start_upload="interrupted", publication="processing")
    storage, job_id, tl, render = make_render(client, conn, settings,
                                              pipeline_job)
    approve_render(client, job_id, render["render_id"])
    dist = prepare_distribution(client, job_id, render["render_id"]).json()
    dist_id = dist["distribution_id"]
    full_ready_flow(client, job_id, render["render_id"], dist_id)

    state = client.post(
        f"/distributions/{dist_id}/initiate-upload").json()
    assert state["status"] == "UPLOADING"
    attempt = state["last_attempt"]
    assert attempt["state"] == "INTERRUPTED"
    assert attempt["bytes_uploaded"] == attempt["total_bytes"] // 2
    assert attempt["session_uri"] == "https://session.example/upload_id=abc"

    # resume: a NEW attempt continuing the SAME session, not a fresh upload
    r = client.post(f"/distributions/{dist_id}/retry")
    assert r.status_code == 200, r.text
    resumed = r.json()
    assert resumed["status"] == "PROCESSING"
    assert ("resume", "https://session.example/upload_id=abc",
            attempt["total_bytes"] // 2) in adapter.calls
    attempts = client.get(
        f"/distributions/{dist_id}/attempts").json()["attempts"]
    assert len(attempts) == 2
    assert attempts[1]["resumed_from_attempt"] == attempts[0]["attempt_id"]


def test_outcome_unknown_must_reconcile_before_retry(client, conn, settings,
                                                     pipeline_job,
                                                     fake_adapter):
    fake_adapter(start_upload="outcome_unknown", reconcile="completed")
    storage, job_id, tl, render = make_render(client, conn, settings,
                                              pipeline_job)
    approve_render(client, job_id, render["render_id"])
    dist = prepare_distribution(client, job_id, render["render_id"]).json()
    dist_id = dist["distribution_id"]
    full_ready_flow(client, job_id, render["render_id"], dist_id)

    state = client.post(
        f"/distributions/{dist_id}/initiate-upload").json()
    assert state["last_attempt"]["state"] == "OUTCOME_UNKNOWN"

    # a second upload is refused until the platform is asked what happened
    r = client.post(f"/distributions/{dist_id}/retry")
    assert r.status_code == 409
    assert error_code(r) == "DISTRIBUTION_UPLOAD_REFUSED"

    r = client.post(f"/distributions/{dist_id}/reconcile")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "PROCESSING"
    assert r.json()["video_id"] == "vid_mock_reconciled"
    assert r.json()["last_attempt"]["state"] == "COMPLETED"


def test_reconcile_session_gone_is_a_safe_fresh_retry(client, conn, settings,
                                                      pipeline_job,
                                                      fake_adapter):
    adapter = fake_adapter(start_upload="outcome_unknown", reconcile="gone")
    storage, job_id, tl, render = make_render(client, conn, settings,
                                              pipeline_job)
    approve_render(client, job_id, render["render_id"])
    dist = prepare_distribution(client, job_id, render["render_id"]).json()
    dist_id = dist["distribution_id"]
    full_ready_flow(client, job_id, render["render_id"], dist_id)
    client.post(f"/distributions/{dist_id}/initiate-upload")
    state = client.post(f"/distributions/{dist_id}/reconcile").json()
    assert state["status"] == "FAILED"
    assert state["failure_code"] == "SESSION_EXPIRED"
    # nothing durable transferred: a fresh upload is safe
    adapter.behavior.pop("start_upload")  # the network works again
    r = client.post(f"/distributions/{dist_id}/retry")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "COMPLETED"  # mock: upload + processing done
    assert r.json()["retry_count"] == 2


def test_quota_failure_requires_operator_action(client, conn, settings,
                                                pipeline_job, fake_adapter):
    fake_adapter(start_upload="quota")
    storage, job_id, tl, render = make_render(client, conn, settings,
                                              pipeline_job)
    approve_render(client, job_id, render["render_id"])
    dist = prepare_distribution(client, job_id, render["render_id"]).json()
    dist_id = dist["distribution_id"]
    full_ready_flow(client, job_id, render["render_id"], dist_id)
    state = client.post(
        f"/distributions/{dist_id}/initiate-upload").json()
    assert state["status"] == "FAILED"
    assert state["failure_code"] == "QUOTA_EXCEEDED"
    r = client.post(f"/distributions/{dist_id}/retry")
    assert r.status_code == 409
    assert error_code(r) == "DISTRIBUTION_UPLOAD_REFUSED"
    # the failure lives on the distribution, never on the production
    assert client.get(f"/jobs/{job_id}").json()["current_state"] == \
        "APPROVAL_VERIFIED"


def test_auth_expired_marks_the_account(client, conn, settings, pipeline_job,
                                        fake_adapter):
    fake_adapter(start_upload="auth_expired")
    storage, job_id, tl, render = make_render(client, conn, settings,
                                              pipeline_job)
    now = utc_now_iso()
    conn.execute(
        "INSERT INTO distribution_accounts (account_id, platform, label,"
        " status, connected_at, created_at, updated_at)"
        " VALUES ('yt_test', 'youtube', 'test channel', 'CONNECTED',"
        " ?, ?, ?)", (now, now, now))
    approve_render(client, job_id, render["render_id"])
    dist = prepare_distribution(client, job_id, render["render_id"],
                                account_id="yt_test").json()
    dist_id = dist["distribution_id"]
    full_ready_flow(client, job_id, render["render_id"], dist_id)
    state = client.post(
        f"/distributions/{dist_id}/initiate-upload").json()
    assert state["status"] == "FAILED"
    assert state["failure_code"] == "AUTH_EXPIRED"
    row = conn.execute("SELECT status FROM distribution_accounts WHERE"
                       " account_id='yt_test'").fetchone()
    assert row["status"] == "EXPIRED"


# ---------------------------------------------------------------------------
# manual mode (no OAuth credentials available)
# ---------------------------------------------------------------------------
def test_manual_mode_without_credentials(client, conn, settings, pipeline_job,
                                         fake_adapter):
    adapter = fake_adapter(configured=False)
    storage, job_id, tl, render = make_render(client, conn, settings,
                                              pipeline_job)
    approve_render(client, job_id, render["render_id"])
    dist = prepare_distribution(client, job_id, render["render_id"]).json()
    dist_id = dist["distribution_id"]

    pre = client.post(f"/distributions/{dist_id}/preflight").json()
    assert pre["status"] == "BLOCKED"
    assert any("credentials" in b for b in pre["blockers"])

    # confirmation stays possible: the operator acknowledges the blockers
    r = client.post(f"/distributions/{dist_id}/confirm", json={})
    assert r.status_code == 200, r.text

    # live upload refused, manual export works
    r = client.post(f"/distributions/{dist_id}/initiate-upload")
    assert r.status_code == 409
    assert error_code(r) == "DISTRIBUTION_UPLOAD_REFUSED"
    r = client.post(f"/distributions/{dist_id}/export-package")
    assert r.status_code == 200, r.text
    package = r.json()["package"]
    assert Path(r.json()["package_path"]).is_file()
    assert package["output_sha256"] == dist["output_sha256"]
    assert package["approval_id"] == dist["approval_id"]
    assert package["metadata"]["privacy_status"] == "private"
    assert package["manual_instructions"]

    # the operator records the publication they performed themselves
    r = client.post(f"/distributions/{dist_id}/record-manual-publication",
                    json={"video_url":
                          "https://www.youtube.com/watch?v=manualvid001"})
    assert r.status_code == 200, r.text
    state = r.json()
    assert state["status"] == "COMPLETED"
    assert state["publication_source"] == "MANUAL"
    assert state["upload_status"] == "UNVERIFIED"
    assert state["video_id"] == "manualvid001"

    # destinations endpoint explains the mode honestly
    dest = client.get("/distribution/destinations").json()["destinations"][0]
    assert dest["platform"] == "youtube"
    assert dest["configured"] is False
    assert dest["account_status"]["state"] == "NOT_CONFIGURED"


# ---------------------------------------------------------------------------
# adapter contract + classification
# ---------------------------------------------------------------------------
def settings_for_contract_test():
    import tempfile
    tmp = Path(tempfile.mkdtemp())
    from avp.config import Settings
    return Settings(env_name="test", db_path=tmp / "d.sqlite3",
                    checkpoint_db_path=tmp / "cp.sqlite3",
                    storage_root=tmp / "media", log_file=None)


def test_adapter_contract_and_error_classification():
    from avp.distribution.service import default_adapter_factory
    factory = default_adapter_factory(settings_for_contract_test())
    assert isinstance(factory("youtube"), YouTubeAdapter)
    with pytest.raises(errors.InvalidStateValueError):
        factory("vimeo")
    assert retry_semantics("UPLOAD_INTERRUPTED") == "resume"
    assert retry_semantics("OUTCOME_UNKNOWN") == "reconcile"
    assert retry_semantics("SESSION_EXPIRED") == "fresh"
    assert retry_semantics("QUOTA_EXCEEDED") == "manual"
    with pytest.raises(errors.InvalidStateValueError):
        PlatformAdapterError("NOT_A_CODE", "bad")
    err = PlatformUploadInterrupted("https://s", 10, "lost")
    assert err.extra["error_code"] == "UPLOAD_INTERRUPTED"
    assert err.extra["retry_semantics"] == "resume"
    assert video_id_from_url("https://youtu.be/abc123def45") == "abc123def45"
    assert video_id_from_url(
        "https://www.youtube.com/watch?v=xyz987&list=1") == "xyz987"
    assert video_id_from_url("https://example.com/nothing") is None


def test_unknown_platform_refused(client, conn, settings, pipeline_job,
                                  fake_adapter):
    fake_adapter()
    storage, job_id, tl, render = make_render(client, conn, settings,
                                              pipeline_job)
    approve_render(client, job_id, render["render_id"])
    r = client.post(f"/jobs/{job_id}/distributions", json={
        "render_id": render["render_id"], "platform": "vimeo",
        "metadata": METADATA})
    assert r.status_code == 422
    assert error_code(r) == "INVALID_STATE_VALUE"


# ---------------------------------------------------------------------------
# OAuth + credential handling (mocked transport; never real network)
# ---------------------------------------------------------------------------
class _FakeTokenResponse:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        return self._payload


class _FakeHttpxModule:
    def __init__(self, token_payload=None, status_code=200):
        self.token_payload = token_payload or {
            "access_token": "fake-access-token", "refresh_token":
            "fake-refresh-token", "expires_in": 3600,
            "scope": YOUTUBE_UPLOAD_SCOPE}
        self.status_code = status_code

    def post(self, url, data=None, **kwargs):
        return _FakeTokenResponse(self.status_code, self.token_payload)

    def get(self, url, params=None, headers=None, **kwargs):
        return _FakeTokenResponse(200, {"items": []})

    class Timeout:
        def __init__(self, *a, **k):
            pass


def _client_config(tmp_path: Path) -> Path:
    path = tmp_path / "client_secret.json"
    path.write_text(json.dumps({"installed": {
        "client_id": "fake-id.apps.googleusercontent.com",
        "client_secret": "fake-client-secret",
        "redirect_uris": ["http://localhost:8000/distribution/youtube/oauth/callback"],
        "auth_uri": "https://accounts.google.com/o/oauth2/v2/auth",
        "token_uri": "https://oauth2.googleapis.com/token"}}))
    return path


def test_oauth_flow_stores_tokens_outside_the_database(
        client, conn, settings, monkeypatch, tmp_path):
    import avp.distribution.youtube as yt_module
    settings.youtube_client_secrets_path = _client_config(tmp_path)
    settings.distribution_credentials_dir = tmp_path / "credentials"
    monkeypatch.setattr(yt_module, "_httpx",
                        lambda: _FakeHttpxModule())

    # without client configuration the flow is refused before any network I/O
    settings_no_secrets = settings.model_copy(
        update={"youtube_client_secrets_path": None})
    svc = DistributionService(conn, StorageBackend(settings.storage_root),
                              settings_no_secrets)
    with pytest.raises(errors.NotFoundError):
        svc.oauth_start()

    r = client.post("/distribution/youtube/oauth/start")
    assert r.status_code == 200, r.text
    url = r.json()["authorization_url"]
    assert url.startswith("https://accounts.google.com/o/oauth2/v2/auth?")
    assert "scope=https%3A%2F%2Fwww.googleapis.com%2Fauth%2Fyoutube.upload" in url
    assert "access_type=offline" in url

    # a forged state is rejected with no credentials stored
    with pytest.raises(errors.DistributionOAuthError):
        svc.oauth_complete("some-code", state="forged-state")

    r = client.post("/distribution/youtube/oauth/complete", json={
        "code": "legit-code", "state": None, "label": "main channel"})
    assert r.status_code == 200, r.text
    account = r.json()
    assert account["status"] == "CONNECTED"

    row = conn.execute("SELECT status FROM distribution_accounts WHERE"
                       " account_id=?", (account["account_id"],)).fetchone()
    assert row["status"] == "CONNECTED"

    # tokens live in the credential store; the database carries none of them
    from avp.distribution.credentials import CredentialStore
    store = CredentialStore(settings)
    tokens = store.get("youtube", account["account_id"])
    assert tokens["refresh_token"] == "fake-refresh-token"
    blob = (settings.db_path).read_bytes()
    assert b"fake-refresh-token" not in blob
    assert b"fake-access-token" not in blob
    client.get("/health").json()  # sanity: service still healthy
    # disconnect removes tokens and marks the account REMOVED
    r = client.post(
        f"/distribution/accounts/{account['account_id']}/disconnect",
        json={"actor": "p4-test"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "REMOVED"
    assert store.get("youtube", account["account_id"]) is None


def test_attempt_and_revision_rows_are_immutable_evidence(
        client, conn, settings, pipeline_job, fake_adapter):
    fake_adapter(start_upload="interrupted")
    storage, job_id, tl, render = make_render(client, conn, settings,
                                              pipeline_job)
    approve_render(client, job_id, render["render_id"])
    dist = prepare_distribution(client, job_id, render["render_id"]).json()
    dist_id = dist["distribution_id"]
    full_ready_flow(client, job_id, render["render_id"], dist_id)
    client.post(f"/distributions/{dist_id}/initiate-upload")
    attempt = client.get(
        f"/distributions/{dist_id}/attempts").json()["attempts"][0]

    # attempts are historical evidence: no updates that erase the record and
    # no deletes; retries APPEND
    with pytest.raises(Exception):
        conn.execute("DELETE FROM distribution_upload_attempts WHERE"
                     f" attempt_id='{attempt['attempt_id']}'")
    conn.rollback()
    with pytest.raises(Exception):
        conn.execute(
            "INSERT INTO distribution_upload_attempts (attempt_id,"
            " distribution_id, attempt_no, state, bytes_uploaded,"
            " total_bytes, initiated_by, initiated_at)"
            " VALUES ('att_extra', ?, 1, 'UPLOADING', 0, 1, 'x', 'x')",
            (dist_id,))
    conn.rollback()


# ---------------------------------------------------------------------------
# Studio integration
# ---------------------------------------------------------------------------
def test_studio_distribution_workspace_markers(client):
    html = client.get("/studio/").text
    assert html  # Studio shell serves
    js = client.get("/studio/studio.js").text
    for marker in (
        "renderDistributionTab",
        "\"distribution\", \"Distribution\"",
        "dist-prepare", "dist-preflight", "dist-confirm", "dist-initiate",
        "dist-retry", "dist-reconcile", "dist-export",
        "dist-manual-pub", "dist-oauth-start",
        "/distributions/", "distribution/destinations",
        "Initiate upload", "Record manual publication",
        "Reconcile with platform", "UNVERIFIED",
    ):
        assert marker in js, f"Studio missing distribution marker: {marker}"
    css = client.get("/studio/studio.css").text
    assert ".dist-progress" in css
    # stale P4 notes are gone from the interface
    assert "Release stays authorization-gated (P4)" not in js
    assert "Distribution (P4) is separately authorized" not in js
    assert "arrive with P4" not in js


def test_studio_distribution_journey_through_api(client, conn, settings,
                                                 pipeline_job, fake_adapter):
    """Walk the lifecycle through exactly the endpoints the Distribution tab
    calls, in order."""
    adapter = fake_adapter(publication="processing")
    storage, job_id, tl, render = make_render(client, conn, settings,
                                              pipeline_job)
    approve_render(client, job_id, render["render_id"])
    # Studio: destinations + approved renders + eligibility
    assert client.get("/distribution/destinations").status_code == 200
    listed = client.get(f"/jobs/{job_id}/approved-renders").json()["renders"]
    assert listed[0]["eligible"] is True
    # prepare -> preflight -> confirm -> initiate -> track
    dist = prepare_distribution(client, job_id, render["render_id"]).json()
    dist_id = dist["distribution_id"]
    assert client.get(f"/jobs/{job_id}/distributions").json()["distributions"]
    assert client.post(f"/distributions/{dist_id}/preflight").json()["status"] == "PASSED"
    assert client.post(f"/distributions/{dist_id}/confirm", json={}).json()["status"] == "CONFIRMED"
    state = client.post(f"/distributions/{dist_id}/initiate-upload").json()
    assert state["status"] == "PROCESSING"
    adapter.behavior["publication"] = "processed"
    state = client.post(f"/distributions/{dist_id}/refresh-publication").json()
    assert state["status"] == "COMPLETED"
    assert client.get(f"/distributions/{dist_id}/attempts").json()["attempts"]
    assert client.get(
        f"/distributions/{dist_id}/metadata-revisions"
    ).json()["metadata_revisions"]
    assert client.get(f"/distributions/{dist_id}").json()["approval"]["status"] == "ACTIVE"
