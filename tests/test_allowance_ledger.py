"""M1 acceptance: allowance pre-flight refuses exhausted operations; ledger
windows behave per ZERO_COST_IMPLEMENTATION_PLAN §4."""
from __future__ import annotations

import pytest

from avp import errors
from avp.ledger import AllowanceLedger
from avp.repos import JobsRepo


def test_bootstrap_seeds_flow_day_window(settings, conn):
    led = AllowanceLedger(conn)
    windows = led.status("flow")
    assert windows and windows[0]["window_type"] == "DAY"
    assert windows[0]["units_granted"] == 50
    assert windows[0]["units_type"] == "flow_credits"
    assert windows[0]["remaining"] == 50  # E1: 50 credits/day


def test_consume_updates_ledger_and_usage_records(conn, settings, job_id):
    led = AllowanceLedger(conn)
    r1 = led.consume("flow", 30, job_id=job_id, operation="mock_consume")
    assert r1["remaining"] == 20
    r2 = led.consume("flow", 20, job_id=job_id)
    assert r2["remaining"] == 0
    rows = conn.execute("SELECT units FROM usage_records WHERE job_id=?",
                        (job_id,)).fetchall()
    assert [r["units"] for r in rows] == [30, 20]
    window = led.active_window("flow")
    import json
    assert json.loads(window["source_usage_ids"]) == [r1["usage_id"], r2["usage_id"]]


def test_preflight_refuses_exhausted_window(conn, job_id):
    led = AllowanceLedger(conn)
    led.consume("flow", 50, job_id=job_id)
    before = conn.execute("SELECT COUNT(*) FROM usage_records").fetchone()[0]
    with pytest.raises(errors.AllowanceExhaustedError) as exc:
        led.preflight("flow", 1)  # even 1 unit: window exhausted
    assert exc.value.extra["remaining"] == 0
    after = conn.execute("SELECT COUNT(*) FROM usage_records").fetchone()[0]
    assert after == before  # refused pre-flight writes NO usage row


def test_no_window_means_refusal(conn):
    led = AllowanceLedger(conn)
    with pytest.raises(errors.AllowanceExhaustedError):
        led.preflight("unknown_provider", 1)


def test_day_window_recurrs_next_period(conn):
    led = AllowanceLedger(conn)
    led.consume("flow", 50)
    # age the current window into the past (simulates the next day)
    row = led.active_window("flow")
    conn.execute("UPDATE allowance_ledger SET window_start='2026-11-28T00:00:00Z',"
                 " window_end='2026-11-29T00:00:00Z' WHERE id=?", (row["id"],))
    fresh = led.ensure_window("flow", "RECURRING_ALLOWANCE", "DAY", 50, "flow_credits")
    assert fresh["id"] != row["id"]
    assert AllowanceLedger.remaining(fresh) == 50
    assert led.active_window("flow")["id"] == fresh["id"]


def test_one_time_window_reused(conn):
    led = AllowanceLedger(conn)
    w1 = led.ensure_window("kaggle", "INTRODUCTORY", "ONE_TIME", 30, "gpu_hours")
    w2 = led.ensure_window("kaggle", "INTRODUCTORY", "ONE_TIME", 30, "gpu_hours")
    assert w1["id"] == w2["id"]


def test_jobs_spent_rollup(conn, settings, job_id):
    led = AllowanceLedger(conn)
    led.consume("flow", 10, job_id=job_id)
    conn.execute("UPDATE usage_records SET estimated_cost_minor=5 WHERE job_id=?", (job_id,))
    spent = JobsRepo(conn).refresh_spent(job_id)
    assert spent == 5
