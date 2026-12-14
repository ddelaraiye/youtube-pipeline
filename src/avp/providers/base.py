"""Provider adapter base (PROVIDER_CONTRACTS) with the STRUCTURAL
paid-operation guard.

Boundary (IMPLEMENTATION_ROADMAP M1 acceptance): a paid call with
`paid_ops_enabled=false` is impossible by construction. The guard runs
BEFORE any I/O in `ProviderAdapter.execute` — a paid adapter raises
PaidOperationsDisabled and records a BYPASS_BLOCKED event without touching
the network, filesystem or any provider SDK. Tests additionally assert no
socket is ever created while the flag is off.

Adapters that consume allowance run the ledger pre-flight before `_call`;
usage/cost metadata is written to usage_records by the adapter only (P7).
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field

from avp import errors
from avp.config import Settings
from avp.db import utc_now_iso
from avp.events import record_bypass_blocked, record_event
from avp.ids import new_id
from avp.ledger import AllowanceLedger
from avp.logging_setup import get_logger, log

log_ = get_logger("avp.providers")


@dataclass
class Capability:
    """Capability declaration (PROVIDER_CONTRACTS §capability)."""
    provider_id: str
    model_id: str
    operations: set[str]
    deterministic: bool          # mocks: True; live providers: False
    paid: bool                   # paid lanes require paid_ops_enabled=true
    allowance_units_per_call: float = 0.0   # 0 = consumes no allowance
    cost_minor_per_call: int = 0            # estimated cost for PAID lanes


class ProviderAdapter:
    def __init__(self, conn: sqlite3.Connection, settings: Settings,
                 capability: Capability, job_id: str | None = None):
        self.conn = conn
        self.settings = settings
        self.capability = capability
        self.job_id = job_id
        self.ledger = AllowanceLedger(conn)

    # -- public entry point --------------------------------------------------
    def execute(self, operation: str, payload: dict) -> dict:
        cap = self.capability
        if operation not in cap.operations:
            raise errors.InvalidStateValueError(
                f"{cap.provider_id}/{cap.model_id} does not declare operation"
                f" {operation!r}; declared: {sorted(cap.operations)}")

        # 1) STRUCTURAL paid gate - before ANY I/O.
        if cap.paid and not self.settings.paid_ops_enabled:
            detail = {"provider_id": cap.provider_id, "model_id": cap.model_id,
                      "operation": operation,
                      "reason": "paid_ops_enabled=false; owner ceremony required"}
            record_bypass_blocked(self.conn, operation=f"provider:{operation}",
                                  job_id=self.job_id, detail=detail)
            log(log_, 30, "paid operation blocked structurally",
                job_id=self.job_id, provider_id=cap.provider_id, operation=operation)
            raise errors.PaidOperationsDisabled(
                f"provider {cap.provider_id!r} is a paid lane and paid_ops_enabled"
                " is false; the call was refused before any I/O")

        # 2) Allowance pre-flight (refuses when the window is exhausted).
        units = cap.allowance_units_per_call
        window = None
        if units > 0:
            window = self.ledger.preflight(cap.provider_id, units)

        # 3) The actual (mock in M1) call.
        result = self._call(operation, payload)

        # 4) Usage/cost metadata (written by the adapter only - P7). The
        # approved schema requires usage_records.job_id NOT NULL, so a
        # jobless call meters the ledger without a usage row.
        usage = {
            "usage_id": new_id("usage") if self.job_id else None,
            "job_id": self.job_id,
            "provider_id": cap.provider_id,
            "model_id": cap.model_id,
            "operation": operation,
            "units": units,
            "unit_type": (window or {}).get("units_type", "quota_units"),
            "estimated_cost_minor": cap.cost_minor_per_call if cap.paid else 0,
            "is_paid": 1 if cap.paid else 0,
            "created_at": utc_now_iso(),
        }
        if self.job_id:
            self.conn.execute(
                "INSERT INTO usage_records (usage_id, job_id, provider_id, model_id,"
                " operation, units, unit_type, estimated_cost_minor, currency, is_paid,"
                " created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (usage["usage_id"], usage["job_id"], usage["provider_id"], usage["model_id"],
                 usage["operation"], usage["units"], usage["unit_type"],
                 usage["estimated_cost_minor"], "USD", usage["is_paid"], usage["created_at"]),
            )
        if window is not None and units > 0:
            self.ledger.consume(cap.provider_id, units, usage_id=usage["usage_id"],
                                job_id=self.job_id, operation=f"provider:{operation}",
                                record_usage=False)
        record_event(self.conn, operation=f"provider:{operation}", outcome="SUCCEEDED",
                     job_id=self.job_id,
                     detail={"provider_id": cap.provider_id, "model_id": cap.model_id,
                             "usage_id": usage["usage_id"], "units": units})
        result["usage"] = usage
        return result

    def _call(self, operation: str, payload: dict) -> dict:
        raise NotImplementedError
