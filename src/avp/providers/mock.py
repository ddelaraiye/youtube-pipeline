"""Deterministic mock providers (M1 tests + demonstrations).

No network, no provider SDKs, no accounts. The "free" mock consumes the
default flow_credits allowance; the "paid" mock represents a PAID lane and
therefore only ever executes when paid_ops_enabled=true - with the flag off
the base-class guard refuses it before any I/O (structural test target).
"""
from __future__ import annotations

import hashlib
import json

from avp.config import Settings
from avp.providers.base import Capability, ProviderAdapter


def _deterministic_artifact(provider_id: str, model_id: str, operation: str,
                            payload: dict) -> dict:
    basis = json.dumps({"provider": provider_id, "model": model_id,
                        "operation": operation, "payload": payload},
                       sort_keys=True, ensure_ascii=False).encode()
    digest = hashlib.sha256(basis).hexdigest()
    return {
        "artifact_ref": f"mock://{provider_id}/{model_id}/{operation}/{digest[:16]}",
        "content_sha256": digest,
        "bytes": b"mock-asset:" + digest[:24].encode(),
    }


class MockFreeProvider(ProviderAdapter):
    """Free-tier stand-in: deterministic, consumes 1 flow_credit per call.
    Seeds its own recurring DAY allowance window (50 units) so the lane is
    usable out of the box in tests and demonstrations."""

    def __init__(self, conn, settings: Settings, job_id: str | None = None):
        super().__init__(
            conn, settings,
            Capability(provider_id="mock_free", model_id="mock-model-1",
                       operations={"generate_text", "generate_image"},
                       deterministic=True, paid=False,
                       allowance_units_per_call=1.0),
            job_id=job_id,
        )
        self.allowance_window = self.ledger.ensure_window(
            "mock_free", "RECURRING_ALLOWANCE", "DAY", 50, "flow_credits")

    def _call(self, operation: str, payload: dict) -> dict:
        return _deterministic_artifact("mock_free", "mock-model-1", operation, payload)


class MockPaidProvider(ProviderAdapter):
    """Paid-lane stand-in: PAID allowance class, consumes 10 usd_cents per
    call. Structural guard blocks it while paid_ops_enabled=false."""

    def __init__(self, conn, settings: Settings, job_id: str | None = None):
        super().__init__(
            conn, settings,
            Capability(provider_id="mock_paid", model_id="mock-paid-1",
                       operations={"generate_image"}, deterministic=True,
                       paid=True, allowance_units_per_call=10.0,
                       cost_minor_per_call=10),
            job_id=job_id,
        )
        # PAID window (usd_cents) so that, if the owner ever enables the flag
        # in a controlled test, consumption is metered like any other lane.
        self.paid_window: dict | None = None

    def ensure_paid_window(self, cents: int = 100) -> dict:
        self.paid_window = self.ledger.ensure_window(
            "mock_paid", "PAID", "ONE_TIME", cents, "usd_cents")
        return self.paid_window

    def _call(self, operation: str, payload: dict) -> dict:
        return _deterministic_artifact("mock_paid", "mock-paid-1", operation, payload)
