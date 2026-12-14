"""M2 text-generation provider adapter (mock lane).

The M2 directive and the roadmap live-call rule are explicit: the text
provider adapter is BUILT AND VALIDATED ON MOCKS; the first live Gemini text
calls happen only after owner validation + explicit owner authorization.
This adapter therefore:

- performs NO network I/O and imports NO provider SDK,
- is deterministic (same payload -> same structured script),
- consumes the `api_requests` unit type on a DAY window (mirroring a
  free-tier request quota) through the same allowance ledger pre-flight as
  every other lane.

The live `gemini_text` lane stays DECLARED-but-not-connected in
providers/registry.py; nothing in M2 can construct an adapter for it.
"""
from __future__ import annotations

from avp.config import Settings
from avp.content.mock_script import build_mock_script
from avp.providers.base import Capability, ProviderAdapter

# Gemini AI-Studio free tier for flash text models is ~1,500 requests/day;
# the mock lane meters the same shape (1 api_request per generate_script).
MOCK_TEXT_DAILY_REQUESTS = 1500


class MockTextProvider(ProviderAdapter):
    """Structured script generation, mock lane (free, deterministic)."""

    def __init__(self, conn, settings: Settings, job_id: str | None = None):
        super().__init__(
            conn, settings,
            Capability(provider_id="mock_text", model_id="mock-gemini-flash",
                       operations={"generate_script"}, deterministic=True,
                       paid=False, allowance_units_per_call=1.0),
            job_id=job_id,
        )
        self.allowance_window = self.ledger.ensure_window(
            "mock_text", "RECURRING_ALLOWANCE", "DAY",
            MOCK_TEXT_DAILY_REQUESTS, "api_requests")

    def _call(self, operation: str, payload: dict) -> dict:
        if operation != "generate_script":
            raise errors_invalid_operation(operation)
        return build_mock_script(payload)


def errors_invalid_operation(operation: str):
    from avp import errors
    return errors.InvalidStateValueError(
        f"mock_text declares only 'generate_script'; got {operation!r}")
