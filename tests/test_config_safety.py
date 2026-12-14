"""M1 acceptance: configuration + STRUCTURAL paid-operation block."""
from __future__ import annotations

import socket
from pathlib import Path

import pytest

from avp.errors import PaidOperationsDisabled
from avp.logging_setup import redact
from avp.providers.mock import MockFreeProvider, MockPaidProvider

PROJECT = Path(__file__).resolve().parents[1]  # m1 project root


def test_default_settings_keep_paid_ops_disabled():
    from avp.config import Settings
    assert Settings().paid_ops_enabled is False  # default; enabling = owner ceremony


def test_env_example_documents_flag_and_defaults():
    text = (PROJECT / ".env.example").read_text(encoding="utf-8")
    assert "AVP_PAID_OPS_ENABLED=false" in text
    assert "AVP_DB_PATH" in text and "AVP_CHECKPOINT_DB_PATH" in text


def test_redact_masks_secret_looking_keys():
    dirty = {"gemini_api_key": "abc", "nested": {"auth_token": "t", "ok": 1},
             "PASSWORD": "p", "note": "safe"}
    clean = redact(dirty)
    assert clean["gemini_api_key"] == "***REDACTED***"
    assert clean["nested"]["auth_token"] == "***REDACTED***"
    assert clean["PASSWORD"] == "***REDACTED***"
    assert clean["nested"]["ok"] == 1 and clean["note"] == "safe"


def test_paid_operation_blocked_structurally(settings, conn, job_id):
    adapter = MockPaidProvider(conn, settings, job_id=job_id)
    adapter.ensure_paid_window(100)  # even with an open paid window...
    with pytest.raises(PaidOperationsDisabled) as exc:
        adapter.execute("generate_image", {"prompt": "x"})
    assert "paid_ops_enabled" in str(exc.value)
    # no usage was metered and no side effect recorded
    assert conn.execute("SELECT COUNT(*) FROM usage_records WHERE job_id=?",
                        (job_id,)).fetchone()[0] == 0
    event = conn.execute(
        "SELECT outcome, detail_json FROM events WHERE job_id=? AND outcome='BYPASS_BLOCKED'",
        (job_id,)).fetchone()
    assert event is not None


def test_paid_operation_never_attempts_io(settings, conn, monkeypatch):
    """Structural proof: with the flag off, no network I/O is even attempted."""
    def explode(*a, **k):
        raise AssertionError("network I/O attempted while paid_ops_enabled=false")
    monkeypatch.setattr(socket, "socket", explode)
    adapter = MockPaidProvider(conn, settings)
    with pytest.raises(PaidOperationsDisabled):
        adapter.execute("generate_image", {"prompt": "x"})  # NOT AssertionError


def test_paid_lane_executes_only_under_owner_ceremony(paid_settings):
    from avp.db import connect
    from avp.repos import JobsRepo
    conn = connect(paid_settings.db_path)
    try:
        job_id = JobsRepo(conn).create(title="paid-lane demo")["job_id"]
        adapter = MockPaidProvider(conn, paid_settings, job_id=job_id)
        adapter.ensure_paid_window(100)
        result = adapter.execute("generate_image", {"prompt": "x"})
        assert result["usage"]["is_paid"] == 1
        assert result["usage"]["estimated_cost_minor"] == 10
        window = adapter.paid_window
        row = conn.execute("SELECT units_used FROM allowance_ledger WHERE id=?",
                           (window["id"],)).fetchone()
        assert row["units_used"] == 10  # metered against the PAID window
    finally:
        conn.close()


def test_free_mock_consumes_flow_allowance_and_meters_usage(settings, conn, job_id):
    adapter = MockFreeProvider(conn, settings, job_id=job_id)
    r1 = adapter.execute("generate_text", {"prompt": "a"})
    assert r1["usage"]["units"] == 1 and r1["usage"]["is_paid"] == 0
    w = conn.execute("SELECT units_used FROM allowance_ledger WHERE provider_id='mock_free'"
                     " AND window_type='DAY' ORDER BY window_start DESC LIMIT 1").fetchone()
    assert w["units_used"] == 1


def test_unknown_operation_rejected_by_capability_declaration(settings, conn):
    adapter = MockFreeProvider(conn, settings)
    from avp import errors
    with pytest.raises(errors.InvalidStateValueError):
        adapter.execute("synthesize_speech", {})
