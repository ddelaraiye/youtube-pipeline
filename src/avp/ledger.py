"""Allowance ledger + pre-flight checks.

Implements the v2.2 `allowance_ledger` design extension
(ZERO_COST_IMPLEMENTATION_PLAN §4) on top of `usage_records`:

    allowance_ledger(id, provider_id, allowance_class, window_type,
    window_start, window_end, units_granted, units_type, units_used,
    source_usage_ids, balance_snapshot, recorded_at)

Pre-flight rule (M1 acceptance): an allowance-consuming operation refuses
pre-flight when its applicable window is exhausted - i.e. when
remaining = units_granted - units_used < requested units. Free windows are
recurring per window_type (DAY/WEEK/MONTH) or ONE_TIME (no window_end).
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone

from avp import errors
from avp.db import utc_now_iso
from avp.ids import new_id

ALLOWANCE_CLASSES = {"PERMANENT_FREE", "RECURRING_ALLOWANCE", "INTRODUCTORY", "TRIAL", "PAID"}
WINDOW_TYPES = {"DAY", "WEEK", "MONTH", "ONE_TIME"}
UNIT_TYPES = {"flow_credits", "gpu_hours", "neurons", "api_requests", "usd_cents"}

_WINDOW_DELTA = {"DAY": timedelta(days=1), "WEEK": timedelta(weeks=1),
                 "MONTH": timedelta(days=30)}


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse(ts: str | None) -> datetime | None:
    return datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) if ts else None


class AllowanceLedger:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    # -- windows -----------------------------------------------------------
    def ensure_window(self, provider_id: str, allowance_class: str,
                      window_type: str, units_granted: float,
                      units_type: str) -> dict:
        """Return the currently active window for the provider, creating the
        newest period window when the previous one has elapsed."""
        if allowance_class not in ALLOWANCE_CLASSES:
            raise errors.InvalidStateValueError(f"unknown allowance_class {allowance_class!r}")
        if window_type not in WINDOW_TYPES:
            raise errors.InvalidStateValueError(f"unknown window_type {window_type!r}")
        if units_type not in UNIT_TYPES:
            raise errors.InvalidStateValueError(f"unknown units_type {units_type!r}")
        if units_granted <= 0:
            raise errors.InvalidStateValueError("units_granted must be positive")

        now = datetime.now(timezone.utc)
        if window_type == "ONE_TIME":
            row = self.conn.execute(
                "SELECT * FROM allowance_ledger WHERE provider_id=? AND window_type='ONE_TIME'"
                " ORDER BY window_start DESC LIMIT 1", (provider_id,)
            ).fetchone()
            if row:
                return dict(row)
        else:
            day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
            row = self.conn.execute(
                "SELECT * FROM allowance_ledger WHERE provider_id=? AND window_type=?"
                " AND window_start=? ORDER BY recorded_at DESC LIMIT 1",
                (provider_id, window_type, _iso(day_start)),
            ).fetchone()
            if row:
                return dict(row)
        window_end = None if window_type == "ONE_TIME" else _iso(day_start + _WINDOW_DELTA[window_type])
        wid = new_id("ald")
        self.conn.execute(
            "INSERT INTO allowance_ledger (id, provider_id, allowance_class, window_type,"
            " window_start, window_end, units_granted, units_type, units_used,"
            " source_usage_ids, balance_snapshot, recorded_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (wid, provider_id, allowance_class, window_type,
             _iso(day_start if window_type != "ONE_TIME" else now), window_end,
             units_granted, units_type, 0, json.dumps([]),
             json.dumps({"remaining": units_granted}), utc_now_iso()),
        )
        return dict(self.conn.execute(
            "SELECT * FROM allowance_ledger WHERE id=?", (wid,)).fetchone())

    def active_window(self, provider_id: str) -> dict | None:
        now = utc_now_iso()
        row = self.conn.execute(
            "SELECT * FROM allowance_ledger WHERE provider_id=?"
            " AND window_start <= ? AND (window_end IS NULL OR window_end > ?)"
            " ORDER BY window_start DESC, recorded_at DESC LIMIT 1",
            (provider_id, now, now),
        ).fetchone()
        return dict(row) if row else None

    @staticmethod
    def remaining(window: dict) -> float:
        return float(window["units_granted"]) - float(window["units_used"])

    # -- pre-flight + consumption ------------------------------------------
    def preflight(self, provider_id: str, units: float) -> dict:
        """Refuse pre-flight when the applicable window is exhausted."""
        if units < 0:
            raise errors.InvalidStateValueError("units must be >= 0")
        window = self.active_window(provider_id)
        if window is None:
            raise errors.AllowanceExhaustedError(
                f"no active allowance window for provider {provider_id!r};"
                " operation refused pre-flight",
                provider_id=provider_id, requested=units, remaining=0,
            )
        remaining = self.remaining(window)
        if remaining < units:
            raise errors.AllowanceExhaustedError(
                f"allowance window for {provider_id!r} exhausted:"
                f" requested {units}, remaining {remaining}",
                provider_id=provider_id, requested=units, remaining=remaining,
                window_id=window["id"], units_type=window["units_type"],
            )
        return window

    def has_capacity(self, provider_id: str, units: float) -> bool:
        try:
            self.preflight(provider_id, units)
            return True
        except errors.AllowanceExhaustedError:
            return False

    def consume(self, provider_id: str, units: float, usage_id: str | None = None,
                job_id: str | None = None, operation: str = "allowance_consume",
                model_id: str | None = None, record_usage: bool = True) -> dict:
        """Pre-flight, then record consumption against the active window.
        A usage_records row (is_paid=0 for free windows) is written only when
        record_usage is set AND the consumption is attributed to a job - the
        approved schema requires usage_records.job_id NOT NULL (DATA_MODEL
        §3.12). Provider adapters pass record_usage=False and write their own
        usage row (P7: usage records are written by the adapter)."""
        window = self.preflight(provider_id, units)
        source_ids = json.loads(window["source_usage_ids"] or "[]")
        if record_usage and job_id is not None:
            usage_id = usage_id or new_id("usage")
            self.conn.execute(
                "INSERT INTO usage_records (usage_id, job_id, provider_id, model_id,"
                " operation, units, unit_type, estimated_cost_minor, currency, is_paid,"
                " created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (usage_id, job_id, provider_id, model_id, operation, units,
                 window["units_type"], 0, "USD", 0, utc_now_iso()),
            )
            source_ids.append(usage_id)
        elif usage_id:
            source_ids.append(usage_id)
        new_used = float(window["units_used"]) + units
        self.conn.execute(
            "UPDATE allowance_ledger SET units_used=?, source_usage_ids=?,"
            " balance_snapshot=?, recorded_at=? WHERE id=?",
            (new_used, json.dumps(source_ids),
             json.dumps({"remaining": float(window["units_granted"]) - new_used}),
             utc_now_iso(), window["id"]),
        )
        return {
            "usage_id": usage_id,
            "window_id": window["id"],
            "units_consumed": units,
            "remaining": float(window["units_granted"]) - new_used,
            "units_type": window["units_type"],
        }

    def status(self, provider_id: str | None = None) -> list[dict]:
        q = "SELECT * FROM allowance_ledger"
        params: tuple = ()
        if provider_id:
            q += " WHERE provider_id=?"
            params = (provider_id,)
        q += " ORDER BY window_start DESC, recorded_at DESC LIMIT 200"
        out = []
        for r in self.conn.execute(q, params).fetchall():
            d = dict(r)
            d["remaining"] = self.remaining(d)
            out.append(d)
        return out
