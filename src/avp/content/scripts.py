"""Script versioning (M2 directive §C) on the approved DATA_MODEL §3.4 table.

The approved `scripts` table is immutable-by-version: a new revision is a NEW
row (UNIQUE(job_id, version)); previous versions are never edited in place.
M2 extends the row (migration 0004) with provenance and status:

  idea_id     originating idea (association required by the directive)
  source      generated | manual_edit
  approved    0/1 (exactly one approved version per job)
  approved_at

Script CONTENT is the structured script JSON (M2 directive §C: title,
premise, opening hook, narrative beats, scene-level content, dialogue or
narration, ending, estimated duration) persisted through the M1
StorageBackend under jobs/{job_id}/scripts/ with sha256 - reproducible and
independently inspectable.

Generation goes through the provider abstraction (ScriptGenerationService,
content/generation.py); manual edits resubmit as a new version with
source=manual_edit and a required change_note.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from avp import errors
from avp.content.ideas import IdeasRepo
from avp.db import utc_now_iso
from avp.events import record_event
from avp.ids import new_id
from avp.logging_setup import get_logger, log
from avp.storage import StorageBackend

log_ = get_logger("avp.content.scripts")

SCRIPT_SCHEMA_VERSION = "1.0"
SCRIPT_SOURCES = {"generated", "manual_edit"}
# states from which content operations are allowed (STATE_MACHINE-aligned)
SCRIPT_WRITABLE_STATES = {"RESEARCHING", "SCRIPT_READY"}
APPROVABLE_STATES = {"SCRIPT_READY"}

_REQUIRED_TOP = ("script_schema_version", "title", "premise", "opening_hook",
                 "narrative_beats", "scenes", "ending",
                 "estimated_duration_seconds")
_REQUIRED_SCENE = ("scene_ref", "narrative_purpose", "description",
                   "estimated_duration_seconds")


def validate_script_content(content: dict) -> None:
    """Structural validation of a (manual or generated) script. Actionable:
    names the missing field."""
    if not isinstance(content, dict):
        raise errors.InvalidStateValueError("script content must be a JSON object")
    missing = [k for k in _REQUIRED_TOP if k not in content]
    if missing:
        raise errors.InvalidStateValueError(
            f"script content is missing required fields: {missing}", missing=missing)
    if content["script_schema_version"] != SCRIPT_SCHEMA_VERSION:
        raise errors.InvalidStateValueError(
            f"script_schema_version must be {SCRIPT_SCHEMA_VERSION!r}")
    if not isinstance(content.get("scenes"), list) or not content["scenes"]:
        raise errors.InvalidStateValueError("script content must contain scenes[]")
    for i, sc in enumerate(content["scenes"]):
        miss = [k for k in _REQUIRED_SCENE if k not in sc]
        if miss:
            raise errors.InvalidStateValueError(
                f"script scene[{i}] ({sc.get('scene_ref', i)}) is missing {miss}",
                object_type="script_scene", object_id=sc.get("scene_ref", i),
                missing=miss)
    if not isinstance(content.get("narrative_beats"), list) or not content["narrative_beats"]:
        raise errors.InvalidStateValueError(
            "script content must contain narrative_beats[]")


class ScriptsRepo:
    def __init__(self, conn: sqlite3.Connection, storage: StorageBackend):
        self.conn = conn
        self.storage = storage
        self.ideas = IdeasRepo(conn)

    # -- creation -----------------------------------------------------------
    def create_version(self, job_id: str, content: dict, *,
                       source: str = "generated", change_note: str | None = None,
                       idea_id: str | None = None,
                       provider_id: str | None = None,
                       model_id: str | None = None) -> dict:
        job = self._job(job_id)
        if source not in SCRIPT_SOURCES:
            raise errors.InvalidStateValueError(
                f"script source must be one of {sorted(SCRIPT_SOURCES)}")
        if source == "manual_edit" and not (change_note or "").strip():
            raise errors.InvalidStateValueError(
                "a manual script edit requires a change_note describing the revision")
        if job["current_state"] not in SCRIPT_WRITABLE_STATES:
            raise errors.ContentStateError(
                f"scripts can be written from {sorted(SCRIPT_WRITABLE_STATES)};"
                f" job is in {job['current_state']}",
                job_id=job_id, current_state=job["current_state"])
        validate_script_content(content)
        idea_id = idea_id or job.get("idea_id")
        row = self.conn.execute(
            "SELECT COALESCE(MAX(version),0)+1 AS v FROM scripts WHERE job_id=?",
            (job_id,)).fetchone()
        version = row["v"]
        script_id = new_id("script")
        path = self.storage.job_dir(job_id, "scripts") / f"script_v{version}_{script_id}.json"
        info = self.storage.put_text(
            path, json.dumps(content, ensure_ascii=False, sort_keys=True))
        self.conn.execute(
            "INSERT INTO scripts (script_id, job_id, version, content_uri,"
            " content_hash, change_note, created_at, idea_id, source,"
            " approved, approved_at) VALUES (?,?,?,?,?,?,?,NULLIF(?,''),?,?,NULL)",
            (script_id, job_id, version, info["storage_uri"], info["sha256"],
             change_note, utc_now_iso(), idea_id or "", source, 0))
        record_event(self.conn, operation="script_version_create",
                     outcome="SUCCEEDED", job_id=job_id,
                     detail={"script_id": script_id, "version": version,
                             "source": source, "content_hash": info["sha256"],
                             "provider_id": provider_id, "model_id": model_id})
        log(log_, 20, "script version created", job_id=job_id, version=version,
            source=source)
        return self.get(job_id, script_id)

    # -- retrieval ----------------------------------------------------------
    def _job(self, job_id: str) -> dict:
        row = self.conn.execute("SELECT * FROM production_jobs WHERE job_id=?",
                                (job_id,)).fetchone()
        if row is None:
            raise errors.NotFoundError(f"job {job_id!r} not found")
        d = dict(row)
        d["idea_id"] = d.get("idea_id")
        return d

    def get(self, job_id: str, script_id: str) -> dict:
        row = self.conn.execute(
            "SELECT * FROM scripts WHERE job_id=? AND script_id=?",
            (job_id, script_id)).fetchone()
        if row is None:
            raise errors.NotFoundError(
                f"script {script_id!r} not found for job {job_id!r}")
        return self._with_content(row)

    def latest(self, job_id: str) -> dict:
        self._job(job_id)
        row = self.conn.execute(
            "SELECT * FROM scripts WHERE job_id=? ORDER BY version DESC LIMIT 1",
            (job_id,)).fetchone()
        if row is None:
            raise errors.NotFoundError(f"job {job_id!r} has no script versions")
        return self._with_content(row)

    def approved(self, job_id: str) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM scripts WHERE job_id=? AND approved=1"
            " ORDER BY version DESC LIMIT 1", (job_id,)).fetchone()
        return self._with_content(row) if row else None

    def list(self, job_id: str) -> list[dict]:
        self._job(job_id)
        rows = self.conn.execute(
            "SELECT * FROM scripts WHERE job_id=? ORDER BY version DESC",
            (job_id,)).fetchall()
        return [self._with_content(r) for r in rows]

    # -- approval (gate before scene breakdown) ------------------------------
    def approve(self, job_id: str, script_id: str | None = None) -> dict:
        job = self._job(job_id)
        if job["current_state"] not in APPROVABLE_STATES:
            raise errors.ContentStateError(
                f"scripts are approved in {sorted(APPROVABLE_STATES)};"
                f" job is in {job['current_state']}",
                job_id=job_id, current_state=job["current_state"])
        target = (self.get(job_id, script_id) if script_id
                  else self.latest(job_id))
        # exactly one approved version per job
        self.conn.execute(
            "UPDATE scripts SET approved=0, approved_at=NULL WHERE job_id=? AND approved=1",
            (job_id,))
        self.conn.execute(
            "UPDATE scripts SET approved=1, approved_at=? WHERE script_id=?",
            (utc_now_iso(), target["script_id"]))
        record_event(self.conn, operation="script_approve", outcome="SUCCEEDED",
                     job_id=job_id,
                     detail={"script_id": target["script_id"],
                             "version": target["version"], "source": target["source"]})
        return self.get(job_id, target["script_id"])

    # -- helpers -------------------------------------------------------------
    def _with_content(self, row) -> dict:
        d = dict(row)
        d["content"] = self.read_content(d["content_uri"])
        d["approved"] = bool(d.get("approved"))
        return d

    def read_content(self, content_uri: str) -> dict:
        raw = self.storage.read_bytes(content_uri).decode("utf-8")
        return json.loads(raw)
