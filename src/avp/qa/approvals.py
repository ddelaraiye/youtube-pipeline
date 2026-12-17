"""Render-bound approval + consumption-time verification (recovery notice §5
approval row + §6 acceptance items 5-7).

Approval binds: render_id + render_identity + output_sha256 + manifest and
timeline version pins + the QA report and editorial review that informed the
decision + a snapshot of outstanding findings at approval time + approver +
timestamp. Approval evidence is trigger-immutable; lifecycle moves forward.

Invariants implemented here:
- approval is bound to the EXACT render; a QA report from one render can
  never approve another;
- unresolved BLOCKER findings on the render, an unresolved revision against
  the render, or a FAILED latest QA report for the render prevent approval;
- a NEW distinct completed render invalidates prior ACTIVE approvals (hook
  called from RenderRegistry's success boundary - never on prepare or on a
  failed render); a reused render identity keeps its approval target;
- verification resolves the exact output file through the M1 StorageBackend,
  re-hashes the bytes and compares them with the bound checksum; a mismatch
  invalidates the approval and is refused (tamper rejection).
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

from avp import errors
from avp.db import utc_now_iso
from avp.events import record_event
from avp.ids import new_id
from avp.logging_setup import get_logger, log
from avp.repos import JobsRepo
from avp.storage import StorageBackend

log_ = get_logger("avp.qa.approvals")


def _dumps(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def invalidate_for_new_render(conn: sqlite3.Connection, job_id: str,
                              new_render_id: str, *, reason: str | None = None) -> int:
    """Called from the M4 RenderRegistry success boundary after a NEW render
    registered COMPLETED. Invalidates ACTIVE approvals of the same job whose
    render_id differs (a reused render identity is excluded - it IS the same
    render, so its approval target does not change)."""
    now = utc_now_iso()
    reason_text = reason or (
        f"a new completed render {new_render_id} superseded the approved render")
    rows = conn.execute(
        "SELECT approval_id, render_id FROM render_approvals WHERE job_id=?"
        " AND status='ACTIVE' AND render_id != ?",
        (job_id, new_render_id)).fetchall()
    for row in rows:
        conn.execute(
            "UPDATE render_approvals SET status='INVALIDATED', invalidated_at=?,"
            " invalidated_reason=? WHERE approval_id=?",
            (now, reason_text, row["approval_id"]))
        record_event(conn, operation="approval_invalidate", outcome="SUCCEEDED",
                     job_id=job_id, render_id=row["render_id"],
                     detail={"approval_id": row["approval_id"],
                             "new_render_id": new_render_id,
                             "reason": reason_text})
    if rows:
        log(log_, 20, "prior approvals invalidated by new render", job_id=job_id,
            invalidated=[r["approval_id"] for r in rows])
    return len(rows)


class ApprovalService:
    def __init__(self, conn: sqlite3.Connection, storage: StorageBackend):
        self.conn = conn
        self.storage = storage
        self.jobs = JobsRepo(conn)
        from avp.qa.engine import QAService  # local import: acyclic graph
        from avp.qa.revisions import RevisionService
        self.qa = QAService(conn, storage)
        self.revisions = RevisionService(conn, storage)

    # -- grant ------------------------------------------------------------------
    def approve(self, job_id: str, render_id: str, *, approver: str,
                note: str | None = None,
                review_observations: dict | None = None) -> dict:
        """The explicit human approval gate. Returns the approval record with
        the informing QA/report context; refuses when any gate fails."""
        job = self.jobs.get(job_id)
        render = self._render(render_id)
        if render["job_id"] != job_id:
            raise errors.NotFoundError(
                f"render {render_id} does not belong to job {job_id}")
        if render["status"] != "COMPLETED":
            raise errors.RenderStateError(
                "approval binds to a COMPLETED render;"
                f" render is {render['status']}")
        if job["current_state"] != "REVIEW_REQUIRED":
            raise errors.ContentStateError(
                "approval is granted from REVIEW_REQUIRED;"
                f" job is in {job['current_state']}")
        if not (approver or "").strip():
            raise errors.InvalidStateValueError("approver identity is required")

        active = self.conn.execute(
            "SELECT approval_id FROM render_approvals WHERE render_id=? AND"
            " status='ACTIVE'", (render_id,)).fetchone()
        if active:
            raise errors.AlreadyExistsError(
                f"render {render_id} already has an ACTIVE approval"
                f" ({active['approval_id']})")

        latest_report = self.qa.latest_for_render(render_id)
        if latest_report and latest_report["overall_status"] == "FAILED":
            raise errors.ApprovalBlockedError(
                "the latest QA report for this render FAILED; resolve the"
                " blocking findings and re-render or request a revision",
                render_id=render_id, report_id=latest_report["report_id"])
        blocking = self.qa.blocking_findings(render_id)
        if blocking:
            raise errors.ApprovalBlockedError(
                f"{len(blocking)} unresolved BLOCKER finding(s) prevent"
                " approval",
                render_id=render_id,
                finding_ids=[f["finding_id"] for f in blocking])
        open_revisions = self.revisions.open_for_source_render(render_id)
        if open_revisions:
            raise errors.ApprovalBlockedError(
                f"{len(open_revisions)} unresolved revision request(s) against"
                " this render prevent approval",
                render_id=render_id,
                revision_ids=[r["revision_id"] for r in open_revisions])

        # the human decision record (immutable), linked to the evidence
        from avp.qa.reviews import ReviewService
        reviews = ReviewService(self.conn, self.storage)
        review = reviews.create(
            job_id, render_id, reviewer=approver, decision="APPROVE",
            notes=note, observations=review_observations,
            qa_report_id=latest_report["report_id"] if latest_report else None)

        outstanding = [f for f in self.qa.findings(render_id=render_id)
                       if f["status"] in ("OPEN", "ACKNOWLEDGED")]
        approval_id = new_id("appr")
        now = utc_now_iso()
        self.conn.execute(
            "INSERT INTO render_approvals (approval_id, job_id, render_id,"
            " render_identity, output_sha256, manifest_id, manifest_version,"
            " timeline_id, timeline_version, qa_report_id, review_id,"
            " outstanding_findings_json, decision, approver, approval_note,"
            " status, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (approval_id, job_id, render_id, render["render_identity"],
             render["output_sha256"], render["manifest_id"],
             render["manifest_version"], render["timeline_id"],
             render["timeline_version"],
             latest_report["report_id"] if latest_report else None,
             review["review"]["review_id"],
             _dumps([{"finding_id": f["finding_id"], "severity": f["severity"],
                      "title": f["title"]} for f in outstanding]),
             "APPROVED", approver, note, "ACTIVE", now))
        self.jobs.transition(job_id, "APPROVED", actor=approver,
                             reason=note or
                             f"render {render_id} approved (checksum-bound)")
        record_event(self.conn, operation="approval_grant", outcome="SUCCEEDED",
                     job_id=job_id, render_id=render_id,
                     detail={"approval_id": approval_id,
                             "render_identity": render["render_identity"],
                             "output_sha256": render["output_sha256"],
                             "approver": approver,
                             "qa_report_id": latest_report["report_id"]
                             if latest_report else None,
                             "outstanding_findings": len(outstanding)})
        log(log_, 20, "render approved", job_id=job_id, render_id=render_id,
            approver=approver)
        return self.get(approval_id)

    # -- verify -------------------------------------------------------------------
    def verify(self, approval_id: str, *, actor: str = "studio-operator") -> dict:
        """Consumption-time checksum verification (the gate a future M6
        publisher must call). Re-hashes the ACTUAL output bytes and compares
        them with the bound checksum; a mismatch invalidates the approval."""
        approval = self.get(approval_id)
        if approval["status"] != "ACTIVE":
            raise errors.ApprovalStateError(
                f"approval {approval_id} is {approval['status']}; only an"
                " ACTIVE approval can be verified")
        render = self._render(approval["render_id"])
        if render["render_identity"] != approval["render_identity"]:
            self._invalidate(approval, "RENDER_IDENTITY_MISMATCH",
                             "the render row's identity no longer matches the"
                             " approval binding")
            raise errors.ApprovalVerificationFailed(
                "render identity no longer matches the approval binding",
                approval_id=approval_id)
        output_path = self._output_path(render)
        if output_path is None or not output_path.is_file():
            self._invalidate(approval, "OUTPUT_FILE_MISSING",
                             "the approved render's output file is missing from"
                             " storage")
            raise errors.ApprovalVerificationFailed(
                "approved output file is missing from storage",
                approval_id=approval_id)
        actual = hashlib.sha256(output_path.read_bytes()).hexdigest()
        if actual != approval["output_sha256"]:
            self._invalidate(approval, "CONSUMPTION_CHECKSUM_MISMATCH",
                             f"output bytes re-hash to {actual} but the approval"
                             f" binds {approval['output_sha256']}")
            raise errors.ApprovalVerificationFailed(
                "output bytes do not match the approved checksum;"
                " approval invalidated",
                approval_id=approval_id,
                expected=approval["output_sha256"], actual=actual)

        now = utc_now_iso()
        self.conn.execute(
            "UPDATE render_approvals SET verified_at=?, verified_sha256=?"
            " WHERE approval_id=?", (now, actual, approval_id))
        record_event(self.conn, operation="approval_verify", outcome="SUCCEEDED",
                     job_id=approval["job_id"], render_id=approval["render_id"],
                     detail={"approval_id": approval_id,
                             "verified_sha256": actual,
                             "render_identity": approval["render_identity"]})
        job = self.jobs.get(approval["job_id"])
        if job["current_state"] == "APPROVED":
            self.jobs.transition(approval["job_id"], "APPROVAL_VERIFIED",
                                 actor=actor,
                                 reason=f"approval {approval_id} verified against"
                                        " the exact output checksum")
        return self.get(approval_id)

    # -- queries --------------------------------------------------------------------
    def get(self, approval_id: str) -> dict:
        row = self.conn.execute("SELECT * FROM render_approvals WHERE"
                                " approval_id=?", (approval_id,)).fetchone()
        if row is None:
            raise errors.NotFoundError(f"approval {approval_id!r} not found")
        return self._to_dict(row)

    def list(self, job_id: str) -> list[dict]:
        self.jobs.get(job_id)
        rows = self.conn.execute(
            "SELECT * FROM render_approvals WHERE job_id=? ORDER BY created_at,"
            " rowid", (job_id,)).fetchall()
        return [self._to_dict(r) for r in rows]

    def active_for_job(self, job_id: str) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM render_approvals WHERE job_id=? AND status='ACTIVE'"
            " ORDER BY created_at DESC LIMIT 1", (job_id,)).fetchone()
        return self._to_dict(row) if row else None

    # -- internals -------------------------------------------------------------------
    def _invalidate(self, approval: dict, reason_code: str, detail: str) -> None:
        now = utc_now_iso()
        self.conn.execute(
            "UPDATE render_approvals SET status='INVALIDATED', invalidated_at=?,"
            " invalidated_reason=? WHERE approval_id=?",
            (now, f"{reason_code}: {detail}", approval["approval_id"]))
        record_event(self.conn, operation="approval_invalidate",
                     outcome="FAILED", job_id=approval["job_id"],
                     render_id=approval["render_id"],
                     detail={"approval_id": approval["approval_id"],
                             "reason_code": reason_code, "reason": detail})

    def _render(self, render_id: str) -> dict:
        row = self.conn.execute("SELECT * FROM renders WHERE render_id=?",
                                (render_id,)).fetchone()
        if row is None:
            raise errors.NotFoundError(f"render {render_id!r} not found")
        return dict(row)

    def _output_path(self, render: dict) -> Path | None:
        row = self.conn.execute("SELECT storage_uri FROM assets WHERE asset_id=?",
                                (render["output_asset_id"],)).fetchone()
        if row is None:
            return None
        try:
            return self.storage.local_path(row["storage_uri"])
        except errors.AVPError:
            return None

    @staticmethod
    def _to_dict(row) -> dict:
        d = dict(row)
        if d.get("outstanding_findings_json"):
            d["outstanding_findings"] = json.loads(d.pop("outstanding_findings_json"))
        else:
            d["outstanding_findings"] = []
            d.pop("outstanding_findings_json", None)
        return d
