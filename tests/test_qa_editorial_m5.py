"""P3 M5 integration: QA reports, editorial reviews, revisions and
render-bound approvals over the canonical M4 application.

These tests walk the recovery notice's acceptance list (§6 items 1-8)
against REAL FFmpeg renders produced through the M4 pipeline, driven through
the SAME HTTP endpoints the Studio Review workspace calls:

  Render -> QA -> Inspect -> Identify findings -> Request revision ->
  Re-render -> Reassess -> Approve

No reconstructed M5 host, no second database: QA binds to the M4 render
registry, job state moves only through the approved state machine, and
reports/approvals are trigger-immutable evidence.
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from avp.db import connect  # noqa: E402
from m4_helpers import register_audio, seed_visuals  # noqa: E402
from media_fixtures import make_png  # noqa: E402


# ---------------------------------------------------------------------------
# shared setup: a pipeline job with a real completed FFmpeg render
# ---------------------------------------------------------------------------
def make_render(client, conn, settings, pipeline_job, *, with_audio=True):
    storage = seed_visuals(conn, __import__(
        "avp.storage", fromlist=["StorageBackend"]).StorageBackend(
        settings.storage_root), pipeline_job)
    from avp.storage import StorageBackend
    storage = StorageBackend(settings.storage_root)
    job_id = pipeline_job["job_id"]
    body = {}
    if with_audio:
        narr = register_audio(conn, storage, pipeline_job, seconds=3.0, freq=350)
        body["audio_tracks"] = [{"kind": "NARRATION", "asset_id": narr["asset_id"],
                                 "volume_db": 0.0}]
    body["output_overrides"] = {"video_preset": "ultrafast",
                                "video_quality_crf": 28, "frame_rate": 12}
    tl = client.post(f"/jobs/{job_id}/timelines", json=body)
    assert tl.status_code == 201, tl.text
    tl = tl.json()
    result = client.post(f"/jobs/{job_id}/renders",
                         json={"timeline_id": tl["timeline_id"]})
    assert result.status_code == 201, result.text
    render = result.json()["render"]
    assert render["status"] == "COMPLETED"
    return storage, job_id, tl, render


def render_output_path(conn, settings, render):
    from avp.storage import StorageBackend
    storage = StorageBackend(settings.storage_root)
    asset = conn.execute("SELECT storage_uri FROM assets WHERE asset_id=?",
                         (render["output_asset_id"],)).fetchone()
    return storage.local_path(asset["storage_uri"])


def declare_all_scenes(client, job_id, timeline_id):
    content = client.get(f"/timelines/{timeline_id}/content").json()
    return [{"scene_id": scene["scene_id"],
             "content_class": "CLEARLY_UNREALISTIC_OR_STYLISED",
             "disclosure_intended": False}
            for scene in content.get("scenes", [])]


def send_to_review(client, job_id):
    r = client.post(f"/jobs/{job_id}/transitions", json={
        "to_state": "REVIEW_REQUIRED", "actor": "p3-test",
        "reason": "send rendered cut to review"})
    assert r.status_code == 201, r.text


# ---------------------------------------------------------------------------
# 1+2 (recovery §6): QA runs on a real render, binds identity + checksum,
# stores immutable reports; findings carry evidence
# ---------------------------------------------------------------------------
def test_qa_report_binds_exact_render_and_is_append_only(client, conn, settings,
                                                         pipeline_job):
    storage, job_id, tl, render = make_render(client, conn, settings, pipeline_job)
    declarations = declare_all_scenes(client, job_id, tl["timeline_id"])

    r = client.post(f"/jobs/{job_id}/qa-reports", json={
        "render_id": render["render_id"], "disclosure_declarations": declarations})
    assert r.status_code == 201, r.text
    body = r.json()
    report, findings = body["report"], body["findings"]
    assert report["render_id"] == render["render_id"]
    assert report["render_identity"] == render["render_identity"]
    assert report["output_sha256"] == render["output_sha256"]
    assert report["report_sha256"]
    assert report["overall_status"] in ("PASSED", "PASSED_WITH_WARNINGS")
    # every check carries its measurement evidence; nothing is manufactured
    assert all("evidence" in check for check in report["checks"])
    categories = {check["category"] for check in report["checks"]}
    assert {"FILE", "VIDEO", "PRODUCTION", "DISCLOSURE", "PROVENANCE",
            "ALLOWANCE"} <= categories
    # M0 v2.2 additions are present as checks, not silent omissions
    check_ids = {check["check_id"] for check in report["checks"]}
    assert {"ai_disclosure_assessment", "provenance_evidence_recorded",
            "allowance_report"} <= check_ids
    assert report["provenance"]["watermark"]["status"] == "NOT_APPLIED"
    assert report["disclosure"]["scenes"]
    # the QA run advanced the job into the QA stage via approved transitions
    state = client.get(f"/jobs/{job_id}").json()["current_state"]
    assert state == "QA"

    # re-running QA appends a NEW report; the first is untouched
    r2 = client.post(f"/jobs/{job_id}/qa-reports", json={
        "render_id": render["render_id"], "disclosure_declarations": declarations})
    assert r2.status_code == 201
    listed = client.get(f"/jobs/{job_id}/qa-reports").json()["qa_reports"]
    assert len(listed) == 2
    assert listed[0]["report_sha256"] == report["report_sha256"]

    # append-only is structural: triggers abort UPDATE/DELETE
    with pytest.raises(Exception):
        conn.execute("UPDATE qa_reports SET overall_status='PASSED'")
    with pytest.raises(Exception):
        conn.execute("DELETE FROM qa_reports WHERE report_id=?",
                     (report["report_id"],))
    conn.rollback()


def test_qa_evaluates_the_actual_render_bytes(client, conn, settings,
                                              pipeline_job):
    storage, job_id, tl, render = make_render(client, conn, settings, pipeline_job)
    out_path = render_output_path(conn, settings, render)
    backup = out_path.with_suffix(".bak")
    shutil.copy2(out_path, backup)
    try:
        out_path.unlink()
        r = client.post(f"/jobs/{job_id}/qa-reports", json={
            "render_id": render["render_id"]})
        assert r.status_code == 201
        report = r.json()["report"]
        assert report["overall_status"] == "FAILED"
        failed = [c for c in report["checks"] if c["status"] == "FAIL"]
        assert any(c["check_id"] == "output_exists" for c in failed)
        blocker = [f for f in r.json()["findings"] if f["severity"] == "BLOCKER"]
        assert blocker and blocker[0]["evidence"].get("path")
    finally:
        shutil.move(str(backup), str(out_path))

    # reassess after the bytes are restored: a NEW report, now clean of that fail
    r2 = client.post(f"/jobs/{job_id}/qa-reports", json={
        "render_id": render["render_id"]})
    report2 = r2.json()["report"]
    assert report2["overall_status"] != "FAILED"
    assert not any(c["check_id"] == "output_exists" and c["status"] == "FAIL"
                   for c in report2["checks"])


# ---------------------------------------------------------------------------
# 2 (recovery §6): blocking findings prevent approval; warnings need a
# recorded justification to be waived; BLOCKER cannot be waived
# ---------------------------------------------------------------------------
def test_blocking_findings_and_waiver_rules_gate_approval(client, conn, settings,
                                                          pipeline_job):
    storage, job_id, tl, render = make_render(client, conn, settings, pipeline_job)
    out_path = render_output_path(conn, settings, render)
    backup = out_path.with_suffix(".bak")
    shutil.copy2(out_path, backup)
    try:
        out_path.unlink()
        report = client.post(f"/jobs/{job_id}/qa-reports", json={
            "render_id": render["render_id"]}).json()["report"]
        finding = next(f for f in client.get(
            f"/qa-reports/{report['report_id']}/findings").json()["findings"]
            if f["severity"] == "BLOCKER")
        send_to_review(client, job_id)

        # a BLOCKER cannot be waived
        r = client.post(f"/qa-reports/{report['report_id']}/findings/"
                        f"{finding['finding_id']}/resolution",
                        json={"to_status": "WAIVED", "note": "not acceptable"})
        assert r.status_code == 422

        # approval is refused while the blocking finding is unresolved
        r = client.post(f"/jobs/{job_id}/approvals", json={
            "render_id": render["render_id"], "approver": "p3-test"})
        assert r.status_code == 409
        assert r.json()["error"]["code"] == "APPROVAL_BLOCKED"

        # resolution is forward-only; RESOLVED requires a recorded note
        r = client.post(f"/qa-reports/{report['report_id']}/findings/"
                        f"{finding['finding_id']}/resolution",
                        json={"to_status": "RESOLVED"})
        assert r.status_code == 422
        blockers = [f for f in client.get(
            f"/qa-reports/{report['report_id']}/findings").json()["findings"]
            if f["severity"] == "BLOCKER"]
        assert len(blockers) >= 1
        for f in blockers:
            r = client.post(f"/qa-reports/{report['report_id']}/findings/"
                            f"{f['finding_id']}/resolution",
                            json={"to_status": "RESOLVED", "note": "output restored"})
            assert r.status_code == 200
            assert r.json()["status"] == "RESOLVED"
        # no silent backward move
        r = client.post(f"/qa-reports/{report['report_id']}/findings/"
                        f"{finding['finding_id']}/resolution",
                        json={"to_status": "OPEN"})
        assert r.status_code == 409
    finally:
        if backup.exists():
            shutil.move(str(backup), str(out_path))

    # the FAILED report itself is immutable evidence: reassessment appends a
    # fresh report (now against the restored bytes) and THAT clears the gate
    reassessed = client.post(f"/jobs/{job_id}/qa-reports", json={
        "render_id": render["render_id"]}).json()["report"]
    assert reassessed["overall_status"] != "FAILED"
    assert reassessed["report_id"] != report["report_id"]
    gate = client.get(f"/jobs/{job_id}/review-gate").json()
    assert gate["can_approve"] is True
    r = client.post(f"/jobs/{job_id}/approvals", json={
        "render_id": render["render_id"], "approver": "p3-test",
        "note": "output restored, reassessed and verified"})
    assert r.status_code == 201, r.text


def test_warning_waiver_requires_justification(client, conn, settings,
                                               pipeline_job):
    storage, job_id, tl, render = make_render(client, conn, settings, pipeline_job)
    # declare only one scene -> incomplete assessment -> WARNING finding
    content = client.get(f"/timelines/{tl['timeline_id']}/content").json()
    first = content["scenes"][0]
    report = client.post(f"/jobs/{job_id}/qa-reports", json={
        "render_id": render["render_id"],
        "disclosure_declarations": [{"scene_id": first["scene_id"],
                                     "content_class": "NO_AI_CONTENT"}]}).json()["report"]
    warning = next(f for f in client.get(
        f"/qa-reports/{report['report_id']}/findings").json()["findings"]
        if f["severity"] == "WARNING")
    assert report["overall_status"] == "PASSED_WITH_WARNINGS"
    # the job-level findings endpoint the Studio review tab fetches lists it
    job_findings = client.get(f"/jobs/{job_id}/findings")
    assert job_findings.status_code == 200
    assert any(f["finding_id"] == warning["finding_id"]
               for f in job_findings.json()["findings"])
    r = client.post(f"/qa-reports/{report['report_id']}/findings/"
                    f"{warning['finding_id']}/resolution",
                    json={"to_status": "WAIVED"})
    assert r.status_code == 422
    r = client.post(f"/qa-reports/{report['report_id']}/findings/"
                    f"{warning['finding_id']}/resolution",
                    json={"to_status": "WAIVED",
                          "note": "stylised animatic; no realistic synthetic"
                                  " content in this cut"})
    assert r.status_code == 200 and r.json()["status"] == "WAIVED"


# ---------------------------------------------------------------------------
# 3 (recovery §6): human reviews bind to the exact render + checksum and are
# immutable history
# ---------------------------------------------------------------------------
def test_editorial_reviews_bind_to_render_and_are_immutable(client, conn, settings,
                                                            pipeline_job):
    storage, job_id, tl, render = make_render(client, conn, settings, pipeline_job)
    r = client.post(f"/jobs/{job_id}/reviews", json={
        "render_id": render["render_id"], "reviewer": "p3-test",
        "decision": None, "notes": "pacing feels slow in scene 2",
        "observations": {"pacing": "too slow", "audio_balance": "fine"}})
    assert r.status_code == 201, r.text
    review = r.json()["review"]
    assert review["render_identity"] == render["render_identity"]
    assert review["output_sha256"] == render["output_sha256"]
    assert review["decision"] is None

    listed = client.get(f"/jobs/{job_id}/reviews").json()["reviews"]
    assert len(listed) == 1
    with pytest.raises(Exception):
        conn.execute("UPDATE editorial_reviews SET notes='changed'")
    with pytest.raises(Exception):
        conn.execute("DELETE FROM editorial_reviews WHERE review_id=?",
                     (review["review_id"],))
    conn.rollback()

    # QA report linkage is validated - a foreign report id is refused
    r = client.post(f"/jobs/{job_id}/reviews", json={
        "render_id": render["render_id"], "reviewer": "p3-test",
        "qa_report_id": "qar_does_not_exist"})
    assert r.status_code == 404


# ---------------------------------------------------------------------------
# 4 (recovery §6): revision records link feedback to a DISTINCT resulting
# render; originals stay intact
# ---------------------------------------------------------------------------
def test_revision_lifecycle_links_new_render_and_preserves_original(
        client, conn, settings, pipeline_job):
    storage, job_id, tl, render = make_render(client, conn, settings, pipeline_job)
    original_before = client.get(f"/renders/{render['render_id']}").json()

    # a QA run moves the job into the QA stage; the review then requests the
    # revision (the approved transition path into REVISION_REQUIRED)
    client.post(f"/jobs/{job_id}/qa-reports", json={"render_id": render["render_id"]})
    r = client.post(f"/jobs/{job_id}/reviews", json={
        "render_id": render["render_id"], "reviewer": "p3-test",
        "decision": "REQUEST_REVISION", "notes": "audio ends early",
        "revision_title": "Rebuild audio mix",
        "revision_description": "Narration fades out too early; rebuild the mix."})
    assert r.status_code == 201, r.text
    revision = r.json()["revision"]
    assert revision["status"] == "OPEN"
    assert revision["source_render_id"] == render["render_id"]
    assert revision["source_render_identity"] == render["render_identity"]
    assert client.get(f"/jobs/{job_id}").json()["current_state"] == "REVISION_REQUIRED"

    # completing before the revision is even started is refused by the
    # lifecycle (only an IN_PROGRESS revision can complete)
    r = client.post(f"/revisions/{revision['revision_id']}/complete",
                    json={"render_id": render["render_id"]})
    assert r.status_code == 409

    # start the revision into the create stage (approved transition; timelines
    # and renders are assembled there, as in the P2 workspace flow)
    r = client.post(f"/revisions/{revision['revision_id']}/start",
                    json={"target_scope": "ASSET_PRODUCTION"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "IN_PROGRESS"
    assert client.get(f"/jobs/{job_id}").json()["current_state"] == "ASSET_PRODUCTION"

    # completing with the SAME render is refused - a revision needs a new cut
    r = client.post(f"/revisions/{revision['revision_id']}/complete",
                    json={"render_id": render["render_id"]})
    assert r.status_code == 422

    # build a DIFFERENT timeline (changed mix) and render it - new identity
    narr = register_audio(conn, storage, pipeline_job, seconds=3.5, freq=392)
    tl2 = client.post(f"/jobs/{job_id}/timelines", json={
        "audio_tracks": [{"kind": "NARRATION", "asset_id": narr["asset_id"],
                          "volume_db": -2.0, "fade_out_seconds": 0.6}],
        "output_overrides": {"video_preset": "ultrafast",
                             "video_quality_crf": 28, "frame_rate": 12}})
    assert tl2.status_code == 201
    tl2 = tl2.json()
    assert tl2["timeline_id"] != tl["timeline_id"]
    result = client.post(f"/jobs/{job_id}/renders",
                         json={"timeline_id": tl2["timeline_id"]})
    assert result.status_code == 201
    new_render = result.json()["render"]
    assert new_render["status"] == "COMPLETED"
    assert new_render["render_identity"] != render["render_identity"]

    # completing with the NEW render closes the revision with full linkage
    r = client.post(f"/revisions/{revision['revision_id']}/complete",
                    json={"render_id": new_render["render_id"]})
    assert r.status_code == 200, r.text
    done = r.json()
    assert done["status"] == "COMPLETED"
    assert done["resulting_render_id"] == new_render["render_id"]
    assert done["resulting_render_identity"] == new_render["render_identity"]
    assert done["resulting_output_sha256"] == new_render["output_sha256"]

    # the original render and its history are intact
    original_after = client.get(f"/renders/{render['render_id']}").json()
    assert original_after["status"] == "COMPLETED"
    assert original_after["output_sha256"] == original_before["output_sha256"]
    assert original_after["render_identity"] == original_before["render_identity"]
    assert render_output_path(conn, settings, render).is_file()


# ---------------------------------------------------------------------------
# 5 (recovery §6): a new completed render invalidates prior approvals;
# approvals cannot transfer across renders/identities/checksums
# ---------------------------------------------------------------------------
def test_new_render_invalidates_prior_approval(client, conn, settings,
                                               pipeline_job):
    storage, job_id, tl, render = make_render(client, conn, settings, pipeline_job)

    # build a second, different timeline BEFORE leaving the work stage (the
    # approved state machine returns to work stages only through the
    # revision path, which is covered by the lifecycle tests)
    narr = register_audio(conn, storage, pipeline_job, seconds=3.0, freq=466)
    tl2 = client.post(f"/jobs/{job_id}/timelines", json={
        "audio_tracks": [{"kind": "NARRATION", "asset_id": narr["asset_id"],
                          "volume_db": 2.0}],
        "output_overrides": {"video_preset": "ultrafast",
                             "video_quality_crf": 28, "frame_rate": 12}}).json()
    assert tl2["timeline_id"] != tl["timeline_id"]

    client.post(f"/jobs/{job_id}/qa-reports", json={"render_id": render["render_id"]})
    send_to_review(client, job_id)
    approval = client.post(f"/jobs/{job_id}/approvals", json={
        "render_id": render["render_id"], "approver": "p3-test"}).json()
    assert approval["status"] == "ACTIVE"

    # a NEW, distinct render completes after the approval (an off-lifecycle
    # event driven through the render API): the success boundary invalidates
    # the prior approval immediately
    result = client.post(f"/jobs/{job_id}/renders",
                         json={"timeline_id": tl2["timeline_id"]})
    assert result.status_code == 201
    new_render = result.json()["render"]
    assert new_render["status"] == "COMPLETED"
    assert new_render["render_identity"] != render["render_identity"]

    approvals = client.get(f"/jobs/{job_id}/approvals").json()["approvals"]
    invalidated = [a for a in approvals if a["approval_id"] == approval["approval_id"]][0]
    assert invalidated["status"] == "INVALIDATED"
    assert invalidated["invalidated_at"] and invalidated["invalidated_reason"]
    assert new_render["render_id"] in invalidated["invalidated_reason"]

    # verifying the invalidated approval is refused
    r = client.post(f"/approvals/{approval['approval_id']}/verify", json={})
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "APPROVAL_STATE_REJECTED"

    # approvals cannot transfer: the new render has no approval of its own,
    # and the gate refuses to approve it from the post-approval state - a new
    # approval requires the production to come back through review
    gate = client.get(f"/jobs/{job_id}/review-gate?render_id={new_render['render_id']}").json()
    assert gate["can_approve"] is False
    assert any(b["code"] == "JOB_STATE" for b in gate["blockers"])
    r = client.post(f"/jobs/{job_id}/approvals", json={
        "render_id": new_render["render_id"], "approver": "p3-test"})
    assert r.status_code == 409


def test_approval_gate_refuses_wrong_state_and_reports_blockers(
        client, conn, settings, pipeline_job):
    storage, job_id, tl, render = make_render(client, conn, settings, pipeline_job)
    client.post(f"/jobs/{job_id}/qa-reports", json={"render_id": render["render_id"]})
    # job sits in QA: approval must come from REVIEW_REQUIRED
    r = client.post(f"/jobs/{job_id}/approvals", json={
        "render_id": render["render_id"], "approver": "p3-test"})
    assert r.status_code == 409
    gate = client.get(f"/jobs/{job_id}/review-gate").json()
    assert gate["can_approve"] is False
    assert any(b["code"] == "JOB_STATE" for b in gate["blockers"])
    send_to_review(client, job_id)
    gate = client.get(f"/jobs/{job_id}/review-gate").json()
    assert gate["can_approve"] is True and gate["blockers"] == []


# ---------------------------------------------------------------------------
# 7 (recovery §6): consumption-time checksum verification rejects tampered
# output bytes and invalidates the approval
# ---------------------------------------------------------------------------
def test_verification_rejects_tampered_bytes(client, conn, settings,
                                             pipeline_job):
    storage, job_id, tl, render = make_render(client, conn, settings, pipeline_job)
    client.post(f"/jobs/{job_id}/qa-reports", json={"render_id": render["render_id"]})
    send_to_review(client, job_id)
    approval = client.post(f"/jobs/{job_id}/approvals", json={
        "render_id": render["render_id"], "approver": "p3-test"}).json()

    out_path = render_output_path(conn, settings, render)
    original = out_path.read_bytes()
    out_path.write_bytes(original + b"tampered")
    r = client.post(f"/approvals/{approval['approval_id']}/verify", json={})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "APPROVAL_VERIFICATION_FAILED"
    after = client.get(f"/approvals/{approval['approval_id']}").json()
    assert after["status"] == "INVALIDATED"
    assert "CONSUMPTION_CHECKSUM_MISMATCH" in after["invalidated_reason"]

    # restoring the bytes does not resurrect the invalidated approval
    out_path.write_bytes(original)
    r = client.post(f"/approvals/{approval['approval_id']}/verify", json={})
    assert r.status_code == 409


def test_verification_passes_on_untampered_output(client, conn, settings,
                                                  pipeline_job):
    storage, job_id, tl, render = make_render(client, conn, settings, pipeline_job)
    client.post(f"/jobs/{job_id}/qa-reports", json={"render_id": render["render_id"]})
    send_to_review(client, job_id)
    approval = client.post(f"/jobs/{job_id}/approvals", json={
        "render_id": render["render_id"], "approver": "p3-test"}).json()
    assert approval["output_sha256"] == render["output_sha256"]
    r = client.post(f"/approvals/{approval['approval_id']}/verify", json={})
    assert r.status_code == 200, r.text
    verified = r.json()
    assert verified["verified_sha256"] == render["output_sha256"]
    assert verified["verified_at"]
    assert client.get(f"/jobs/{job_id}").json()["current_state"] == "APPROVAL_VERIFIED"


# ---------------------------------------------------------------------------
# 8 (recovery §6): idempotency/audit stay in M1; M1-M4 regression is covered
# by the rest of the suite. Full Studio lifecycle journey over HTTP:
# Render -> QA -> Inspect -> Findings -> Revision -> Re-render -> Reassess
# -> Approve, ending with APPROVAL_VERIFIED.
# ---------------------------------------------------------------------------
def test_studio_review_lifecycle_end_to_end(client, conn, settings, pipeline_job):
    storage, job_id, tl1, render1 = make_render(client, conn, settings, pipeline_job)

    # QA on cut 1 (disclosure declared for every scene)
    declarations = declare_all_scenes(client, job_id, tl1["timeline_id"])
    report1 = client.post(f"/jobs/{job_id}/qa-reports", json={
        "render_id": render1["render_id"],
        "disclosure_declarations": declarations}).json()
    assert report1["report"]["overall_status"] != "FAILED"

    # editorial review requests a revision with a tracked record
    client.post(f"/jobs/{job_id}/reviews", json={
        "render_id": render1["render_id"], "reviewer": "p3-test",
        "decision": "REQUEST_REVISION", "notes": "cut feels too dark",
        "revision_title": "Brighten cut",
        "revision_description": "Raise CRF quality and brighten frames."})
    revision = client.get(f"/jobs/{job_id}/revisions").json()["revisions"][0]
    client.post(f"/revisions/{revision['revision_id']}/start",
                json={"target_scope": "ASSET_PRODUCTION"})

    # re-render a genuinely new cut
    tl2 = client.post(f"/jobs/{job_id}/timelines", json={
        "audio_tracks": [{"kind": "MUSIC",
                          "asset_id": register_audio(conn, storage, pipeline_job,
                                                     seconds=3.0, freq=523)["asset_id"],
                          "volume_db": -8.0}],
        "output_overrides": {"video_preset": "ultrafast", "video_quality_crf": 24,
                             "frame_rate": 12}}).json()
    render2 = client.post(f"/jobs/{job_id}/renders",
                          json={"timeline_id": tl2["timeline_id"]}).json()["render"]
    assert render2["status"] == "COMPLETED"

    # revision closes with the new render; prior approval target gone
    r = client.post(f"/revisions/{revision['revision_id']}/complete",
                    json={"render_id": render2["render_id"]})
    assert r.status_code == 200

    # reassess cut 2 through the SAME workspace endpoints the browser calls
    gate = client.get(f"/jobs/{job_id}/review-gate?render_id={render2['render_id']}").json()
    assert gate["render_id"] == render2["render_id"]
    report2 = client.post(f"/jobs/{job_id}/qa-reports", json={
        "render_id": render2["render_id"],
        "disclosure_declarations": declare_all_scenes(client, job_id, tl2["timeline_id"])}).json()
    assert report2["report"]["overall_status"] != "FAILED"
    client.post(f"/jobs/{job_id}/transitions", json={
        "to_state": "REVIEW_REQUIRED", "actor": "p3-test", "reason": "review cut 2"})
    approval = client.post(f"/jobs/{job_id}/approvals", json={
        "render_id": render2["render_id"], "approver": "p3-test",
        "note": "cut 2 reviewed and approved"}).json()
    verified = client.post(f"/approvals/{approval['approval_id']}/verify", json={})
    assert verified.status_code == 200
    job = client.get(f"/jobs/{job_id}").json()
    assert job["current_state"] == "APPROVAL_VERIFIED"

    # the whole editorial history is inspectable from one place
    reviews = client.get(f"/jobs/{job_id}/reviews").json()["reviews"]
    decisions = [r["decision"] for r in reviews]
    assert "REQUEST_REVISION" in decisions and "APPROVE" in decisions
    approvals = client.get(f"/jobs/{job_id}/approvals").json()["approvals"]
    assert len(approvals) == 1 and approvals[0]["status"] == "ACTIVE"
    assert approvals[0]["review_id"] and approvals[0]["qa_report_id"]
    # every decision is also auditable in the M1 event log
    events = client.get(f"/jobs/{job_id}/events?limit=100").json()
    operations = {e["operation"] for e in events}
    assert {"qa_report_create", "editorial_review", "revision_create",
            "revision_complete", "approval_grant", "approval_verify"} <= operations


# ---------------------------------------------------------------------------
# Studio Review workspace serves the P3 surface
# ---------------------------------------------------------------------------
def test_studio_review_workspace_p3_markers(client):
    page = client.get("/studio/").text
    script = client.get("/studio/studio.js").text
    styles = client.get("/studio/studio.css").text
    # the review workspace drives the real P3 endpoints
    for marker in ("/qa-reports", "/review-gate", "/approvals", "/revisions",
                   "/reviews", "runQAReport", "renderReviewTab", "qa-run",
                   "finding-resolve", "approval-verify"):
        assert marker in script, marker
    # the Run-QA control mirrors the server-side state guard so the UI never
    # offers an action the engine will refuse
    assert "QA_RUNNABLE_STATES" in script
    assert "render && QA_RUNNABLE_STATES.has(job.current_state)" in script
    assert "render-selector" in styles and "disclosure-row" in styles
    # no stale P2 placeholder remains: QA is implemented, not "arriving"
    assert "arrive with the P3 editorial integration" not in script
    assert "Quality assurance" in script and "Findings" in script
