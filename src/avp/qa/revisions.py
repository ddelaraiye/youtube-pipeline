"""Revision management (recovery notice §5 revision row + invariants).

A revision request records editorial/QA feedback as WORK to be done against
a specific source render; it never overwrites or destroys anything:

- the source render keeps its row, file and history;
- completing a revision requires a DISTINCT resulting M4 render (different
  render_id and render_identity) produced through the normal M4 pipeline -
  "a revision is not complete merely because its status changed";
- status moves forward only: OPEN -> IN_PROGRESS -> COMPLETED, or CANCELLED
  with a reason;
- starting a revision resumes the job through JobsRepo.transition into
  ASSET_PRODUCTION or RENDERING (STATE_MACHINE §3 rows for
  REVISION_REQUIRED), so completed upstream work is preserved.
"""
from __future__ import annotations

import json
import sqlite3

from avp import errors
from avp.db import utc_now_iso
from avp.events import record_event
from avp.ids import new_id
from avp.logging_setup import get_logger, log
from avp.repos import JobsRepo
from avp.storage import StorageBackend

log_ = get_logger("avp.qa.revisions")

REVISION_STATUSES = ("OPEN", "IN_PROGRESS", "COMPLETED", "CANCELLED")
FLOW = {("OPEN", "IN_PROGRESS"), ("IN_PROGRESS", "COMPLETED"),
        ("OPEN", "CANCELLED"), ("IN_PROGRESS", "CANCELLED")}
TARGET_SCOPES = ("ASSET_PRODUCTION", "RENDERING")
ORIGINS = ("QA_REPORT", "EDITORIAL_REVIEW", "OPERATOR")


def _dumps(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


class RevisionService:
    def __init__(self, conn: sqlite3.Connection, storage: StorageBackend):
        self.conn = conn
        self.storage = storage
        self.jobs = JobsRepo(conn)

    # -- lifecycle -------------------------------------------------------------
    def create(self, job_id: str, *, title: str, description: str,
               origin: str = "OPERATOR", origin_id: str | None = None,
               source_render_id: str | None = None,
               finding_ids: list[str] | None = None,
               created_by: str = "studio-operator") -> dict:
        self.jobs.get(job_id)
        if origin not in ORIGINS:
            raise errors.InvalidStateValueError(
                f"origin must be one of {ORIGINS}")
        if not (title or "").strip() or not (description or "").strip():
            raise errors.InvalidStateValueError(
                "revision title and description are required")
        source = None
        if source_render_id:
            source = self._render(source_render_id)
            if source["job_id"] != job_id:
                raise errors.NotFoundError(
                    f"render {source_render_id} does not belong to job {job_id}")
        resolved_findings = []
        for finding_id in finding_ids or []:
            row = self.conn.execute("SELECT * FROM qa_findings WHERE finding_id=?",
                                    (finding_id,)).fetchone()
            if row is None:
                raise errors.NotFoundError(f"qa finding {finding_id!r} not found")
            if row["job_id"] != job_id:
                raise errors.NotFoundError(
                    f"qa finding {finding_id} does not belong to job {job_id}")
            resolved_findings.append(finding_id)

        revision_id = new_id("rvsn")
        now = utc_now_iso()
        self.conn.execute(
            "INSERT INTO revision_requests (revision_id, job_id, source_render_id,"
            " source_render_identity, source_output_sha256, origin, origin_id,"
            " finding_ids_json, title, description, status, created_by, created_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?, 'OPEN', ?, ?)",
            (revision_id, job_id, source_render_id,
             source["render_identity"] if source else None,
             source["output_sha256"] if source else None,
             origin, origin_id, _dumps(resolved_findings) if resolved_findings
             else None, title.strip(), description.strip(), created_by, now))
        record_event(self.conn, operation="revision_create", outcome="SUCCEEDED",
                     job_id=job_id, render_id=source_render_id,
                     detail={"revision_id": revision_id, "origin": origin,
                             "origin_id": origin_id,
                             "source_render_identity":
                                 source["render_identity"] if source else None})
        log(log_, 20, "revision requested", job_id=job_id,
            revision_id=revision_id, origin=origin)
        return self.get(revision_id)

    def start(self, revision_id: str, target_scope: str,
              *, actor: str = "studio-operator") -> dict:
        """OPEN -> IN_PROGRESS and resume the job into the affected stage.
        The state transition goes through JobsRepo (validated against the
        approved table), so completed upstream work is preserved."""
        rev = self.get(revision_id)
        if target_scope not in TARGET_SCOPES:
            raise errors.InvalidStateValueError(
                f"target_scope must be one of {TARGET_SCOPES}")
        job = self.jobs.get(rev["job_id"])
        if job["current_state"] != "REVISION_REQUIRED":
            raise errors.ContentStateError(
                "a revision is resumed while the job is REVISION_REQUIRED;"
                f" job is in {job['current_state']}")
        self._advance(revision_id, "IN_PROGRESS",
                      extra={"target_scope": target_scope})
        self.jobs.transition(rev["job_id"], target_scope, actor=actor,
                             reason=f"revision {revision_id}: {rev['title']}")
        return self.get(revision_id)

    def link_artifacts(self, revision_id: str, *, new_asset_ids: list[str] | None = None,
                       new_manifest_id: str | None = None,
                       new_timeline_id: str | None = None) -> dict:
        """Attach the new M4 versions produced during the revision work
        (optional intermediate linkage; completion still requires the
        resulting render)."""
        rev = self.get(revision_id)
        if rev["status"] != "IN_PROGRESS":
            raise errors.ContentStateError(
                "artifacts link to an IN_PROGRESS revision;"
                f" revision is {rev['status']}")
        updates, params = [], []
        if new_asset_ids:
            known = [self._render_artifact_asset(a) for a in new_asset_ids]
            updates.append("new_asset_ids_json=?")
            params.append(_dumps(known))
        if new_manifest_id:
            row = self.conn.execute("SELECT manifest_id FROM manifests WHERE"
                                    " manifest_id=?", (new_manifest_id,)).fetchone()
            if row is None:
                raise errors.NotFoundError(f"manifest {new_manifest_id!r} not found")
            updates.append("new_manifest_id=?")
            params.append(new_manifest_id)
        if new_timeline_id:
            row = self.conn.execute("SELECT timeline_id FROM render_timelines"
                                    " WHERE timeline_id=?", (new_timeline_id,)).fetchone()
            if row is None:
                raise errors.NotFoundError(f"timeline {new_timeline_id!r} not found")
            updates.append("new_timeline_id=?")
            params.append(new_timeline_id)
        if not updates:
            raise errors.InvalidStateValueError("nothing to link")
        params.append(revision_id)
        self.conn.execute(f"UPDATE revision_requests SET {', '.join(updates)}"
                          " WHERE revision_id=?", params)
        record_event(self.conn, operation="revision_link_artifacts",
                     outcome="SUCCEEDED", job_id=rev["job_id"],
                     detail={"revision_id": revision_id,
                             "assets": new_asset_ids or [],
                             "manifest": new_manifest_id,
                             "timeline": new_timeline_id})
        return self.get(revision_id)

    def complete(self, revision_id: str, resulting_render_id: str,
                 *, actor: str = "studio-operator") -> dict:
        """IN_PROGRESS -> COMPLETED, bound to a DISTINCT completed render.
        Same render_id or same render_identity as the source render is
        refused: the revision must have produced a new version."""
        rev = self.get(revision_id)
        if rev["status"] != "IN_PROGRESS":
            raise errors.ContentStateError(
                "only an IN_PROGRESS revision can complete;"
                f" revision is {rev['status']}")
        result = self._render(resulting_render_id)
        if result["job_id"] != rev["job_id"]:
            raise errors.NotFoundError(
                f"render {resulting_render_id} does not belong to job"
                f" {rev['job_id']}")
        if result["status"] != "COMPLETED":
            raise errors.RenderStateError(
                "a revision completes with a COMPLETED render;"
                f" render is {result['status']}")
        if rev["source_render_id"] and result["render_id"] == rev["source_render_id"]:
            raise errors.InvalidStateValueError(
                "the resulting render must be distinct from the source render;"
                " re-use of the source render does not close a revision")
        if rev["source_render_identity"] and \
                result["render_identity"] == rev["source_render_identity"]:
            raise errors.InvalidStateValueError(
                "the resulting render identity equals the source render"
                " identity; a revision requires changed inputs producing a new"
                " version")
        now = utc_now_iso()
        self.conn.execute(
            "UPDATE revision_requests SET status='COMPLETED',"
            " resulting_render_id=?, resulting_render_identity=?,"
            " resulting_output_sha256=?, completed_at=? WHERE revision_id=?",
            (result["render_id"], result["render_identity"],
             result["output_sha256"], now, revision_id))
        record_event(self.conn, operation="revision_complete", outcome="SUCCEEDED",
                     job_id=rev["job_id"], render_id=result["render_id"],
                     detail={"revision_id": revision_id,
                             "source_render_id": rev["source_render_id"],
                             "resulting_render_identity": result["render_identity"],
                             "resulting_output_sha256": result["output_sha256"]})
        log(log_, 20, "revision completed", job_id=rev["job_id"],
            revision_id=revision_id, render_id=result["render_id"])
        return self.get(revision_id)

    def cancel(self, revision_id: str, *, reason: str,
               actor: str = "studio-operator") -> dict:
        rev = self.get(revision_id)
        if rev["status"] not in ("OPEN", "IN_PROGRESS"):
            raise errors.ContentStateError(
                f"only an OPEN or IN_PROGRESS revision can be cancelled;"
                f" revision is {rev['status']}")
        if not (reason or "").strip():
            raise errors.InvalidStateValueError("cancelling requires a reason")
        self._advance(revision_id, "CANCELLED",
                      extra={"cancelled_reason": reason.strip()})
        record_event(self.conn, operation="revision_cancel", outcome="CANCELLED",
                     job_id=rev["job_id"],
                     detail={"revision_id": revision_id, "reason": reason.strip(),
                             "actor": actor})
        return self.get(revision_id)

    # -- queries ----------------------------------------------------------------
    def get(self, revision_id: str) -> dict:
        row = self.conn.execute("SELECT * FROM revision_requests WHERE"
                                " revision_id=?", (revision_id,)).fetchone()
        if row is None:
            raise errors.NotFoundError(f"revision {revision_id!r} not found")
        return self._to_dict(row)

    def list(self, job_id: str) -> list[dict]:
        self.jobs.get(job_id)
        rows = self.conn.execute(
            "SELECT * FROM revision_requests WHERE job_id=? ORDER BY created_at,"
            " rowid", (job_id,)).fetchall()
        return [self._to_dict(r) for r in rows]

    def open_for_source_render(self, render_id: str) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM revision_requests WHERE source_render_id=? AND"
            " status IN ('OPEN', 'IN_PROGRESS') ORDER BY created_at",
            (render_id,)).fetchall()
        return [self._to_dict(r) for r in rows]

    # -- internals ----------------------------------------------------------------
    def _advance(self, revision_id: str, to_status: str, *, extra: dict) -> None:
        rev = self.get(revision_id)
        if (rev["status"], to_status) not in FLOW:
            raise errors.InvalidTransitionError(
                f"revision {rev['status']} -> {to_status} is not a forward-only"
                " step", revision_id=revision_id)
        sets = ["status=?"]
        params: list = [to_status]
        for column, value in extra.items():
            sets.append(f"{column}=?")
            params.append(value)
        params.append(revision_id)
        self.conn.execute(
            f"UPDATE revision_requests SET {', '.join(sets)} WHERE revision_id=?",
            params)

    def _render_artifact_asset(self, asset_id: str) -> str:
        row = self.conn.execute("SELECT asset_id FROM assets WHERE asset_id=?",
                                (asset_id,)).fetchone()
        if row is None:
            raise errors.NotFoundError(f"asset {asset_id!r} not found")
        return row["asset_id"]

    def _render(self, render_id: str) -> dict:
        row = self.conn.execute("SELECT * FROM renders WHERE render_id=?",
                                (render_id,)).fetchone()
        if row is None:
            raise errors.NotFoundError(f"render {render_id!r} not found")
        return dict(row)

    @staticmethod
    def _to_dict(row) -> dict:
        d = dict(row)
        for key in ("finding_ids_json", "new_asset_ids_json"):
            if d.get(key):
                d[key.replace("_json", "")] = json.loads(d.pop(key))
            else:
                d.pop(key, None)
        return d
