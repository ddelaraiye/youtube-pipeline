"""Append-only production event log (DATA_MODEL §3.20, ADR-006).

Append-only is structural: DB triggers in migration 0001 abort UPDATE/DELETE
on `events` and `state_transitions`. Correlation fields (job/scene/asset/
render/workflow_execution) tie every event to the entities involved; secret
values in detail payloads are redacted before persistence.
"""
from __future__ import annotations

import json
import sqlite3

from avp import errors
from avp.ids import new_id
from avp.logging_setup import redact
from avp.db import utc_now_iso

OUTCOMES = {"STARTED", "SUCCEEDED", "FAILED", "CANCELLED", "BUDGET_EXCEEDED", "BYPASS_BLOCKED"}


def record_event(
    conn: sqlite3.Connection,
    *,
    operation: str,
    outcome: str,
    job_id: str | None = None,
    scene_id: str | None = None,
    asset_id: str | None = None,
    render_id: str | None = None,
    workflow_execution_id: str | None = None,
    detail: dict | None = None,
) -> str:
    if outcome not in OUTCOMES:
        raise errors.InvalidStateValueError(
            f"event outcome must be one of {sorted(OUTCOMES)}", allowed=sorted(OUTCOMES)
        )
    event_id = new_id("event")
    conn.execute(
        "INSERT INTO events (event_id, job_id, scene_id, asset_id, render_id,"
        " workflow_execution_id, operation, outcome, detail_json, created_at)"
        " VALUES (?,?,?,?,?,?,?,?,?,?)",
        (
            event_id, job_id, scene_id, asset_id, render_id, workflow_execution_id,
            operation, outcome,
            json.dumps(redact(detail), ensure_ascii=False) if detail else None,
            utc_now_iso(),
        ),
    )
    return event_id


def list_events(conn: sqlite3.Connection, job_id: str, limit: int = 100,
                offset: int = 0) -> list[dict]:
    # rowid = insertion order (chronological even within the same second)
    rows = conn.execute(
        "SELECT * FROM events WHERE job_id = ? ORDER BY rowid DESC"
        " LIMIT ? OFFSET ?",
        (job_id, limit, offset),
    ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        if d.get("detail_json"):
            d["detail_json"] = json.loads(d["detail_json"])
        out.append(d)
    return out


def record_bypass_blocked(conn: sqlite3.Connection, *, operation: str,
                          job_id: str | None = None, detail: dict) -> str:
    return record_event(conn, operation=operation, outcome="BYPASS_BLOCKED",
                        job_id=job_id, detail=detail)
