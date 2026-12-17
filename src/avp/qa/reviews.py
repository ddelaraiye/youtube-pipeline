"""Editorial reviews: immutable human evaluation records bound to the exact
render (recovery notice §5: "Human editorial reviews/notes ... preserve
immutable history and exact-render binding").

A review decision is an operator decision, distinct from the technical QA
report and from the render approval record:
- APPROVE / REQUEST_REVISION are recorded by the review/approval workflow
  (ReviewService.create with a decision also drives the approved job-state
  transition and, for revisions, creates the revision request);
- decision=None records editorial observations without touching job state.

Per-aspect observations follow the M0 §13 human-review aspects (story
coherence, visual consistency, character continuity, voice quality, audio
balance, pacing, subtitle readability, overall presentation). Automated QA
cannot establish these - they stay human judgement, clearly separated from
the automated report.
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

log_ = get_logger("avp.qa.reviews")

REVIEW_DECISIONS = {"APPROVE", "REQUEST_REVISION", None}
REVIEW_ASPECTS = ("story_coherence", "visual_consistency", "character_continuity",
                  "voice_quality", "audio_balance", "pacing",
                  "subtitle_readability", "overall_presentation")
REVISION_TRIGGER_STATES = {"QA", "REVIEW_REQUIRED"}


def _dumps(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


class ReviewService:
    def __init__(self, conn: sqlite3.Connection, storage: StorageBackend):
        self.conn = conn
        self.storage = storage
        self.jobs = JobsRepo(conn)
        # imported lazily to keep the module graph acyclic
        from avp.qa.revisions import RevisionService
        self.revisions = RevisionService(conn, storage)

    def create(self, job_id: str, render_id: str, *, reviewer: str,
               decision: str | None = None, notes: str | None = None,
               observations: dict | None = None,
               qa_report_id: str | None = None,
               revision_title: str | None = None,
               revision_description: str | None = None) -> dict:
        """Record one editorial review. REQUEST_REVISION additionally creates
        a revision request and moves the job to REVISION_REQUIRED (only from
        the states the approved transition table allows)."""
        if decision not in REVIEW_DECISIONS:
            raise errors.InvalidStateValueError(
                f"decision must be one of {sorted(d for d in REVIEW_DECISIONS if d)}"
                " or null for observation-only reviews")
        job = self.jobs.get(job_id)
        render = self._render(render_id)
        if render["job_id"] != job_id:
            raise errors.NotFoundError(
                f"render {render_id} does not belong to job {job_id}")
        if render["status"] != "COMPLETED":
            raise errors.RenderStateError(
                "editorial reviews bind to COMPLETED renders;"
                f" render is {render['status']}")
        if qa_report_id:
            self._report(job_id, qa_report_id)
        if observations:
            unknown = set(observations) - set(REVIEW_ASPECTS)
            if unknown:
                raise errors.InvalidStateValueError(
                    f"unknown review aspects: {sorted(unknown)};"
                    f" expected a subset of {list(REVIEW_ASPECTS)}")

        review_id = new_id("revw")
        now = utc_now_iso()
        self.conn.execute(
            "INSERT INTO editorial_reviews (review_id, job_id, render_id,"
            " render_identity, output_sha256, qa_report_id, reviewer, decision,"
            " notes, observations_json, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (review_id, job_id, render_id, render["render_identity"],
             render["output_sha256"], qa_report_id, reviewer, decision, notes,
             _dumps(observations) if observations else None, now))
        record_event(self.conn, operation="editorial_review", outcome="SUCCEEDED",
                     job_id=job_id, render_id=render_id,
                     detail={"review_id": review_id, "decision": decision,
                             "reviewer": reviewer,
                             "render_identity": render["render_identity"]})

        result = {"review": self.get(review_id)}
        if decision == "REQUEST_REVISION":
            if job["current_state"] not in REVISION_TRIGGER_STATES:
                raise errors.ContentStateError(
                    "a revision can be requested from QA or REVIEW_REQUIRED;"
                    f" job is in {job['current_state']}")
            revision = self.revisions.create(
                job_id,
                source_render_id=render_id,
                title=revision_title or (notes or "Editorial revision requested")[:120],
                description=revision_description or notes
                or "Revision requested during editorial review",
                origin="EDITORIAL_REVIEW", origin_id=review_id,
                created_by=reviewer)
            self.jobs.transition(job_id, "REVISION_REQUIRED", actor=reviewer,
                                 reason=notes
                                 or f"revision requested in review {review_id}")
            result["revision"] = revision
        log(log_, 20, "editorial review recorded", job_id=job_id,
            render_id=render_id, decision=decision)
        return result

    def get(self, review_id: str) -> dict:
        row = self.conn.execute("SELECT * FROM editorial_reviews WHERE review_id=?",
                                (review_id,)).fetchone()
        if row is None:
            raise errors.NotFoundError(f"editorial review {review_id!r} not found")
        d = dict(row)
        if d.get("observations_json"):
            d["observations"] = json.loads(d.pop("observations_json"))
        else:
            d.pop("observations_json", None)
        return d

    def list(self, job_id: str) -> list[dict]:
        self.jobs.get(job_id)
        rows = self.conn.execute(
            "SELECT * FROM editorial_reviews WHERE job_id=? ORDER BY created_at,"
            " rowid", (job_id,)).fetchall()
        out = []
        for row in rows:
            d = dict(row)
            if d.get("observations_json"):
                d["observations"] = json.loads(d.pop("observations_json"))
            else:
                d.pop("observations_json", None)
            out.append(d)
        return out

    def _render(self, render_id: str) -> dict:
        row = self.conn.execute("SELECT * FROM renders WHERE render_id=?",
                                (render_id,)).fetchone()
        if row is None:
            raise errors.NotFoundError(f"render {render_id!r} not found")
        return dict(row)

    def _report(self, job_id: str, report_id: str) -> dict:
        row = self.conn.execute(
            "SELECT * FROM qa_reports WHERE report_id=? AND job_id=?",
            (report_id, job_id)).fetchone()
        if row is None:
            raise errors.NotFoundError(
                f"qa report {report_id!r} not found for job {job_id!r}")
        return dict(row)
