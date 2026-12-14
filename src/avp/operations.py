"""Operation-key mechanics (DATA_MODEL §6, blueprint P8).

operation_key = job_id + stage + target_id + operation + attempt_intent,
stored UNIQUE. Before any side-effecting operation:

- key absent    -> register, then execute;
- key completed -> skip (reuse the recorded result);
- key in-flight -> reconcile (caller-provided reconciler) - never a blind retry.

A FAILED key may be re-run under the SAME key (attempt_intent is bumped by
the caller for genuinely new intents); this models safe retry behaviour.
"""
from __future__ import annotations

import json
import sqlite3
from typing import Callable

from avp import errors
from avp.db import utc_now_iso
from avp.ids import new_id
from avp.logging_setup import get_logger, log

log_ = get_logger("avp.operations")


def build_key(job_id: str, stage: str, target_id: str | None, operation: str,
              attempt_intent: int | str = 1) -> str:
    return f"{job_id}:{stage}:{target_id or '-'}:{operation}:{attempt_intent}"


class Operations:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def lookup(self, key: str) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM operation_records WHERE operation_key = ?", (key,)
        ).fetchone()
        return self._to_dict(row) if row else None

    @staticmethod
    def _to_dict(row) -> dict:
        d = dict(row)
        if d.get("result_json"):
            d["result_json"] = json.loads(d["result_json"])
        return d

    def register(self, *, key: str, job_id: str, stage: str, operation: str,
                 target_id: str | None = None, attempt_intent: int = 1) -> dict:
        now = utc_now_iso()
        try:
            self.conn.execute(
                "INSERT INTO operation_records (operation_key, job_id, stage,"
                " operation, target_id, attempt_intent, status, created_at, updated_at)"
                " VALUES (?,?,?,?,?,?,?,?,?)",
                (key, job_id, stage, operation, target_id, attempt_intent, "PENDING", now, now),
            )
        except sqlite3.IntegrityError as exc:
            raise errors.AlreadyExistsError(f"operation key already registered: {key}") from exc
        return self.lookup(key)

    def begin(self, key: str) -> None:
        self.conn.execute(
            "UPDATE operation_records SET status='RUNNING', updated_at=? WHERE operation_key=?",
            (utc_now_iso(), key),
        )

    def complete(self, key: str, result: dict) -> None:
        self.conn.execute(
            "UPDATE operation_records SET status='SUCCEEDED', result_json=?,"
            " error_class=NULL, error_detail=NULL, updated_at=? WHERE operation_key=?",
            (json.dumps(result, ensure_ascii=False, default=str), utc_now_iso(), key),
        )

    def fail(self, key: str, error_class: str, error_detail: str) -> None:
        self.conn.execute(
            "UPDATE operation_records SET status='FAILED', error_class=?,"
            " error_detail=?, updated_at=? WHERE operation_key=?",
            (error_class, error_detail, utc_now_iso(), key),
        )

    def run_idempotent(
        self,
        *,
        key: str,
        job_id: str,
        stage: str,
        operation: str,
        target_id: str | None = None,
        attempt_intent: int = 1,
        execute: Callable[[], dict],
        reconcile: Callable[[dict], dict] | None = None,
    ) -> dict:
        """Execute with idempotency semantics; returns
        {"status": EXECUTED|SKIPPED|RECONCILED, "result": ..., "reused": bool}."""
        existing = self.lookup(key)
        if existing is None:
            self.register(key=key, job_id=job_id, stage=stage, operation=operation,
                          target_id=target_id, attempt_intent=attempt_intent)
            existing = self.lookup(key)
        status = existing["status"]
        if status == "SUCCEEDED":
            log(log_, 20, "operation key completed; skipping",
                operation_key=key, operation=operation)
            return {"status": "SKIPPED", "result": existing["result_json"], "reused": True}
        if status == "RUNNING":
            if reconcile is not None:
                result = reconcile(existing)
                self.complete(key, result)
                return {"status": "RECONCILED", "result": result, "reused": True}
            raise errors.OperationInFlightError(
                f"operation {key} is in flight; reconcile instead of retrying",
                operation_key=key,
            )
        # PENDING or FAILED -> (re)run under the same key
        self.begin(key)
        try:
            result = execute()
        except Exception as exc:
            error_class = getattr(exc, "code", "TRANSIENT")
            self.fail(key, error_class, str(exc))
            raise
        self.complete(key, result)
        return {"status": "EXECUTED", "result": result, "reused": False}

    def for_job(self, job_id: str, statuses: set[str] | None = None) -> list[dict]:
        q = "SELECT * FROM operation_records WHERE job_id = ?"
        params: list = [job_id]
        if statuses:
            marks = ",".join("?" for _ in statuses)
            q += f" AND status IN ({marks})"
            params.extend(sorted(statuses))
        q += " ORDER BY updated_at DESC"
        return [self._to_dict(r) for r in self.conn.execute(q, params).fetchall()]


def new_execution_id() -> str:
    return new_id("wfexec")
