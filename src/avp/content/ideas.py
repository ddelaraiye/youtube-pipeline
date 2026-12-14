"""Idea intake (M2 directive §A).

An idea is the creative seed of a production: unique `idea_` ID, the eight
directive capture fields, required-field validation, and a persistent
relationship to production jobs (production_jobs.idea_id, migration 0004).

Required fields: title, description, intended_audience, format (an existing
production profile), language. target_duration_seconds is optional; when
present it must satisfy the profile's duration constraints (actionable 422
otherwise). creative_direction is optional free text.
"""
from __future__ import annotations

import sqlite3

from avp import errors
from avp.content.profiles import ProfileRegistry
from avp.db import utc_now_iso
from avp.events import record_event
from avp.ids import new_id
from avp.logging_setup import get_logger, log

log_ = get_logger("avp.content.ideas")

IDEA_STATUSES = {"DRAFT", "ACTIVE", "ARCHIVED"}


class IdeasRepo:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn
        self.profiles = ProfileRegistry(conn)

    def create(self, *, title: str, description: str, intended_audience: str,
               format_profile_id: str, language: str,
               target_duration_seconds: float | None = None,
               creative_direction: str | None = None) -> dict:
        # required-field validation (actionable: field named explicitly)
        missing = [f for f, v in (
            ("title", title), ("description", description),
            ("intended_audience", intended_audience),
            ("format", format_profile_id), ("language", language),
        ) if not v or not str(v).strip()]
        if missing:
            raise errors.InvalidStateValueError(
                f"idea is missing required fields: {missing}", missing=missing)
        profile = self.profiles.latest(format_profile_id)  # NotFound if unknown
        dc = profile["definition"]["duration_constraints"]
        if target_duration_seconds is not None:
            if not (dc["min_seconds"] <= target_duration_seconds <= dc["max_seconds"]):
                raise errors.InvalidStateValueError(
                    f"target_duration_seconds {target_duration_seconds} is outside"
                    f" profile {profile['profile_id']}@{profile['version']}"
                    f" constraints {dc['min_seconds']}-{dc['max_seconds']}s",
                    field="target_duration_seconds",
                    allowed=f"{dc['min_seconds']}-{dc['max_seconds']}")
        idea_id = new_id("idea")
        now = utc_now_iso()
        self.conn.execute(
            "INSERT INTO ideas (idea_id, title, description, intended_audience,"
            " format_profile_id, target_duration_seconds, language,"
            " creative_direction, status, created_at, updated_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (idea_id, title.strip(), description.strip(), intended_audience.strip(),
             profile["profile_id"], target_duration_seconds, language.strip(),
             creative_direction, "ACTIVE", now, now))
        record_event(self.conn, operation="idea_create", outcome="SUCCEEDED",
                     detail={"idea_id": idea_id,
                             "profile": f"{profile['profile_id']}@{profile['version']}"})
        log(log_, 20, "idea created", idea_id=idea_id)
        return self.get(idea_id)

    def get(self, idea_id: str) -> dict:
        row = self.conn.execute("SELECT * FROM ideas WHERE idea_id=?",
                                (idea_id,)).fetchone()
        if row is None:
            raise errors.NotFoundError(f"idea {idea_id!r} not found")
        return dict(row)

    def list(self, status: str | None = None, limit: int = 50,
             offset: int = 0) -> list[dict]:
        if status and status not in IDEA_STATUSES:
            raise errors.InvalidStateValueError(
                f"idea status must be one of {sorted(IDEA_STATUSES)}")
        q = "SELECT * FROM ideas"
        params: list = []
        if status:
            q += " WHERE status=?"
            params.append(status)
        q += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
        return [dict(r) for r in self.conn.execute(
            q, [*params, limit, offset]).fetchall()]

    def set_status(self, idea_id: str, status: str) -> dict:
        idea = self.get(idea_id)
        if status not in IDEA_STATUSES:
            raise errors.InvalidStateValueError(
                f"idea status must be one of {sorted(IDEA_STATUSES)}")
        self.conn.execute("UPDATE ideas SET status=?, updated_at=? WHERE idea_id=?",
                          (status, utc_now_iso(), idea_id))
        record_event(self.conn, operation="idea_status", outcome="SUCCEEDED",
                     detail={"idea_id": idea_id, "from": idea["status"], "to": status})
        return self.get(idea_id)

    def create_job(self, idea_id: str, *, jobs_repo, channel_id: str = "chan_default",
                   budget_cap_minor: int | None = None,
                   budget_currency: str = "USD") -> dict:
        """Create a production job FROM an idea and persist the relationship
        (production_jobs.idea_id). The job pins the idea's profile format."""
        idea = self.get(idea_id)
        job = jobs_repo.create(
            title=idea["title"], idea_text=idea["description"],
            channel_id=channel_id, profile_id=idea["format_profile_id"],
            budget_cap_minor=budget_cap_minor, budget_currency=budget_currency)
        self.conn.execute(
            "UPDATE production_jobs SET idea_id=?, updated_at=? WHERE job_id=?",
            (idea_id, utc_now_iso(), job["job_id"]))
        record_event(self.conn, operation="idea_job_link", outcome="SUCCEEDED",
                     job_id=job["job_id"],
                     detail={"idea_id": idea_id,
                             "profile": f"{job['profile_id']}@{job['profile_version']}"})
        return self.job_with_idea(job["job_id"])

    def job_with_idea(self, job_id: str) -> dict:
        """Job row joined with its originating idea (idea section null-safe)."""
        row = self.conn.execute(
            "SELECT j.*, i.idea_id AS joined_idea_id, i.title AS idea_title,"
            " i.description AS idea_description, i.intended_audience,"
            " i.language, i.creative_direction, i.target_duration_seconds"
            " AS idea_target_duration_seconds"
            " FROM production_jobs j LEFT JOIN ideas i ON j.idea_id=i.idea_id"
            " WHERE j.job_id=?", (job_id,)).fetchone()
        if row is None:
            raise errors.NotFoundError(f"job {job_id!r} not found")
        job = dict(row)
        idea_id = job.pop("joined_idea_id") or job.get("idea_id")
        job["idea"] = None if not idea_id else {
            "idea_id": idea_id,
            "title": job.pop("idea_title", None),
            "description": job.pop("idea_description", None),
            "intended_audience": job.pop("intended_audience", None),
            "language": job.pop("language", None),
            "creative_direction": job.pop("creative_direction", None),
            "target_duration_seconds": job.pop("idea_target_duration_seconds", None),
        }
        return job
