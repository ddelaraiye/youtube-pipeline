"""M1 acceptance: idempotency operation keys - skip completed, reconcile
in-flight, safe retry after failure (DATA_MODEL §6)."""
from __future__ import annotations

import pytest

from avp import errors
from avp.operations import Operations, build_key


def test_operation_key_formula(job_id):
    key = build_key(job_id, "RESEARCH", "tgt1", "mock_research", 1)
    assert key == f"{job_id}:RESEARCH:tgt1:mock_research:1"


def test_absent_key_registers_then_executes(conn, job_id):
    ops = Operations(conn)
    key = build_key(job_id, "RESEARCH", job_id, "mock_research")
    calls = []

    def execute():
        calls.append(1)
        return {"findings": "done"}

    r1 = ops.run_idempotent(key=key, job_id=job_id, stage="RESEARCH",
                            operation="mock_research", execute=execute)
    assert r1["status"] == "EXECUTED" and r1["reused"] is False and len(calls) == 1
    r2 = ops.run_idempotent(key=key, job_id=job_id, stage="RESEARCH",
                            operation="mock_research", execute=execute)
    assert r2["status"] == "SKIPPED" and r2["result"] == {"findings": "done"}
    assert r2["reused"] is True and len(calls) == 1  # completed key -> skip


def test_in_flight_reconciles_not_blind_retry(conn, job_id):
    ops = Operations(conn)
    key = build_key(job_id, "ASSET_PRODUCTION", "asset_1", "mock_generate")
    ops.register(key=key, job_id=job_id, stage="ASSET_PRODUCTION",
                 operation="mock_generate", target_id="asset_1")
    ops.begin(key)
    with pytest.raises(errors.OperationInFlightError):
        ops.run_idempotent(key=key, job_id=job_id, stage="ASSET_PRODUCTION",
                           operation="mock_generate", execute=lambda: {})
    # with a reconciler: adopt the provider-reported result
    r = ops.run_idempotent(key=key, job_id=job_id, stage="ASSET_PRODUCTION",
                           operation="mock_generate", execute=lambda: {},
                           reconcile=lambda rec: {"adopted": True})
    assert r["status"] == "RECONCILED" and r["result"] == {"adopted": True}


def test_failure_recorded_then_safe_retry(conn, job_id):
    ops = Operations(conn)
    key = build_key(job_id, "ASSET_PRODUCTION", "asset_2", "mock_generate")
    attempts = []

    def flaky():
        attempts.append(1)
        if len(attempts) == 1:
            raise errors.AVPError("simulated provider outage", )
        return {"attempt": len(attempts)}

    with pytest.raises(errors.AVPError):
        ops.run_idempotent(key=key, job_id=job_id, stage="ASSET_PRODUCTION",
                           operation="mock_generate", execute=flaky)
    rec = ops.lookup(key)
    assert rec["status"] == "FAILED" and rec["error_class"] == "AVP_ERROR"
    r = ops.run_idempotent(key=key, job_id=job_id, stage="ASSET_PRODUCTION",
                           operation="mock_generate", execute=flaky)
    assert r["status"] == "EXECUTED" and r["result"] == {"attempt": 2}


def test_pending_operations_survive_for_resume_plan(conn, settings, job_id):
    from avp.repos import JobsRepo
    from avp.storage import StorageBackend
    ops = Operations(conn)
    k1 = build_key(job_id, "RESEARCH", job_id, "mock_research")
    k2 = build_key(job_id, "ASSET_PRODUCTION", "a", "mock_generate")
    ops.register(key=k1, job_id=job_id, stage="RESEARCH", operation="mock_research")
    ops.begin(k1)
    ops.complete(k1, {"findings": "done"})
    ops.register(key=k2, job_id=job_id, stage="ASSET_PRODUCTION",
                 operation="mock_generate", target_id="a")
    repo = JobsRepo(conn)
    plan = repo.resume_plan(job_id)
    keys = [op["operation_key"] for op in plan["pending_operations"]]
    assert k2 in keys and k1 not in keys  # completed keys are skipped on resume
