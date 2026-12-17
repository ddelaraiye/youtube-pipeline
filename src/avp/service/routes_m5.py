"""P3 QA / editorial review / revision / approval API.

Same contract conventions as M1-M4 (error envelope, dependency injection,
SQLite authority). All state changes flow through the canonical services;
jobs move only via JobsRepo.transition. No M5 host, no second store.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends

from avp import errors
from avp.qa.approvals import ApprovalService
from avp.qa.engine import QAService
from avp.qa.reviews import ReviewService
from avp.qa.revisions import RevisionService
from avp.service.routes import get_conn, get_storage
from avp.service.schemas_m5 import (
    ApprovalCreate, FindingResolution, QAReportRun, ReviewCreate,
    RevisionCancel, RevisionComplete, RevisionCreate, RevisionLink,
    RevisionStart,
)
from avp.storage import StorageBackend

router = APIRouter()


def _qa(conn=Depends(get_conn), storage=Depends(get_storage)) -> QAService:
    return QAService(conn, storage)


def _reviews(conn=Depends(get_conn), storage=Depends(get_storage)) -> ReviewService:
    return ReviewService(conn, storage)


def _revisions(conn=Depends(get_conn), storage=Depends(get_storage)) -> RevisionService:
    return RevisionService(conn, storage)


def _approvals(conn=Depends(get_conn), storage=Depends(get_storage)) -> ApprovalService:
    return ApprovalService(conn, storage)


# -- QA reports ------------------------------------------------------------------
@router.post("/jobs/{job_id}/qa-reports", status_code=201)
def run_qa(job_id: str, body: QAReportRun, qa=Depends(_qa)):
    return qa.run(job_id, body.render_id, policy_id=body.policy_id,
                  policy_version=body.policy_version,
                  disclosure_declarations=body.disclosure_declarations)


@router.get("/jobs/{job_id}/qa-reports")
def list_qa_reports(job_id: str, qa=Depends(_qa)):
    return {"job_id": job_id, "qa_reports": qa.list(job_id)}


@router.get("/renders/{render_id}/qa-reports")
def list_qa_reports_for_render(render_id: str, qa=Depends(_qa)):
    return {"render_id": render_id, "qa_reports": qa.list_for_render(render_id)}


@router.get("/qa-reports/{report_id}")
def get_qa_report(report_id: str, qa=Depends(_qa)):
    return qa.get(report_id)


@router.get("/qa-reports/{report_id}/findings")
def list_report_findings(report_id: str, status: str | None = None,
                         qa=Depends(_qa)):
    return {"report_id": report_id, "findings": qa.findings(report_id=report_id,
                                                           status=status)}


@router.get("/jobs/{job_id}/findings")
def list_job_findings(job_id: str, status: str | None = None, qa=Depends(_qa)):
    qa.list(job_id)  # ensures the job exists
    return {"job_id": job_id, "findings": qa.findings(job_id=job_id, status=status)}


@router.get("/renders/{render_id}/findings")
def list_render_findings(render_id: str, status: str | None = None,
                         qa=Depends(_qa)):
    return {"render_id": render_id, "findings": qa.findings(render_id=render_id,
                                                            status=status)}


@router.post("/qa-reports/{report_id}/findings/{finding_id}/resolution")
def resolve_finding(report_id: str, finding_id: str, body: FindingResolution,
                    qa=Depends(_qa)):
    report = qa.get(report_id)
    if report["report_id"] != report_id:
        raise errors.NotFoundError(f"qa report {report_id!r} not found")
    finding = qa.get_finding(finding_id)
    if finding["report_id"] != report_id:
        raise errors.NotFoundError(
            f"finding {finding_id} does not belong to report {report_id}")
    return qa.resolve_finding(finding_id, body.to_status, note=body.note)


# -- editorial reviews ------------------------------------------------------------
@router.post("/jobs/{job_id}/reviews", status_code=201)
def create_review(job_id: str, body: ReviewCreate, reviews=Depends(_reviews)):
    return reviews.create(job_id, body.render_id, reviewer=body.reviewer,
                          decision=body.decision, notes=body.notes,
                          observations=body.observations,
                          qa_report_id=body.qa_report_id,
                          revision_title=body.revision_title,
                          revision_description=body.revision_description)


@router.get("/jobs/{job_id}/reviews")
def list_reviews(job_id: str, reviews=Depends(_reviews)):
    return {"job_id": job_id, "reviews": reviews.list(job_id)}


@router.get("/reviews/{review_id}")
def get_review(review_id: str, reviews=Depends(_reviews)):
    return reviews.get(review_id)


# -- revision requests --------------------------------------------------------------
@router.post("/jobs/{job_id}/revisions", status_code=201)
def create_revision(job_id: str, body: RevisionCreate,
                    revisions=Depends(_revisions)):
    return revisions.create(job_id, title=body.title,
                            description=body.description,
                            origin=body.origin, origin_id=body.origin_id,
                            source_render_id=body.source_render_id,
                            finding_ids=body.finding_ids)


@router.get("/jobs/{job_id}/revisions")
def list_revisions(job_id: str, revisions=Depends(_revisions)):
    return {"job_id": job_id, "revisions": revisions.list(job_id)}


@router.get("/revisions/{revision_id}")
def get_revision(revision_id: str, revisions=Depends(_revisions)):
    return revisions.get(revision_id)


@router.post("/revisions/{revision_id}/start")
def start_revision(revision_id: str, body: RevisionStart,
                   revisions=Depends(_revisions)):
    return revisions.start(revision_id, body.target_scope)


@router.post("/revisions/{revision_id}/link-artifacts")
def link_revision_artifacts(revision_id: str, body: RevisionLink,
                            revisions=Depends(_revisions)):
    return revisions.link_artifacts(revision_id,
                                    new_asset_ids=body.new_asset_ids,
                                    new_manifest_id=body.new_manifest_id,
                                    new_timeline_id=body.new_timeline_id)


@router.post("/revisions/{revision_id}/complete")
def complete_revision(revision_id: str, body: RevisionComplete,
                      revisions=Depends(_revisions)):
    return revisions.complete(revision_id, body.render_id)


@router.post("/revisions/{revision_id}/cancel")
def cancel_revision(revision_id: str, body: RevisionCancel,
                    revisions=Depends(_revisions)):
    return revisions.cancel(revision_id, reason=body.reason)


# -- render-bound approvals ----------------------------------------------------------
@router.post("/jobs/{job_id}/approvals", status_code=201)
def approve_render(job_id: str, body: ApprovalCreate,
                   approvals=Depends(_approvals)):
    return approvals.approve(job_id, body.render_id, approver=body.approver,
                             note=body.note,
                             review_observations=body.review_observations)


@router.get("/jobs/{job_id}/approvals")
def list_approvals(job_id: str, approvals=Depends(_approvals)):
    return {"job_id": job_id, "approvals": approvals.list(job_id)}


@router.get("/approvals/{approval_id}")
def get_approval(approval_id: str, approvals=Depends(_approvals)):
    return approvals.get(approval_id)


@router.post("/approvals/{approval_id}/verify")
def verify_approval(approval_id: str, approvals=Depends(_approvals)):
    return approvals.verify(approval_id)


# -- review-gate status (what would the approval gate decide right now?) ------------
@router.get("/jobs/{job_id}/review-gate")
def review_gate(job_id: str, render_id: str | None = None,
                qa=Depends(_qa), approvals=Depends(_approvals),
                revisions=Depends(_revisions)):
    """Transparency for the Studio: the exact blockers the approval gate would
    apply to a render (default: latest completed render of the job)."""
    job = approvals.jobs.get(job_id)
    if render_id:
        render = approvals._render(render_id)
    else:
        rows = [r for r in _completed_renders(approvals, job_id)]
        if not rows:
            return {"job_id": job_id, "render_id": None, "can_approve": False,
                    "blockers": [{"code": "NO_COMPLETED_RENDER",
                                  "detail": "no COMPLETED render exists yet"}]}
        render = rows[-1]
    if render["job_id"] != job_id:
        raise errors.NotFoundError(
            f"render {render['render_id']} does not belong to job {job_id}")
    blockers = []
    latest = qa.latest_for_render(render["render_id"])
    if latest and latest["overall_status"] == "FAILED":
        blockers.append({"code": "QA_REPORT_FAILED",
                         "detail": f"latest QA report {latest['report_id']}"
                                   " is FAILED",
                         "report_id": latest["report_id"]})
    for finding in qa.blocking_findings(render["render_id"]):
        blockers.append({"code": "BLOCKING_FINDING",
                         "detail": f"{finding['severity']} finding:"
                                   f" {finding['title']}",
                         "finding_id": finding["finding_id"]})
    for revision in revisions.open_for_source_render(render["render_id"]):
        blockers.append({"code": "OPEN_REVISION",
                         "detail": f"revision {revision['revision_id']}"
                                   f" ({revision['status']}): {revision['title']}",
                         "revision_id": revision["revision_id"]})
    active = approvals.conn.execute(
        "SELECT approval_id FROM render_approvals WHERE render_id=? AND"
        " status='ACTIVE'", (render["render_id"],)).fetchone()
    if active:
        blockers.append({"code": "ALREADY_APPROVED",
                         "detail": f"render already has ACTIVE approval"
                                   f" {active['approval_id']}",
                         "approval_id": active["approval_id"]})
    state_ok = job["current_state"] == "REVIEW_REQUIRED"
    if not state_ok:
        blockers.append({"code": "JOB_STATE",
                         "detail": f"approval is granted from REVIEW_REQUIRED;"
                                   f" job is in {job['current_state']}"})
    return {"job_id": job_id, "render_id": render["render_id"],
            "render_identity": render["render_identity"],
            "output_sha256": render["output_sha256"],
            "latest_qa_report_id": latest["report_id"] if latest else None,
            "can_approve": not blockers and state_ok,
            "blockers": blockers}


def _completed_renders(approvals: ApprovalService, job_id: str) -> list[dict]:
    rows = approvals.conn.execute(
        "SELECT * FROM renders WHERE job_id=? AND status='COMPLETED'"
        " ORDER BY created_at, rowid", (job_id,)).fetchall()
    return [dict(r) for r in rows]
