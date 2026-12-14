"""M1 acceptance: the LangGraph skeleton executes and resumes WITHOUT
becoming a second production-state authority."""
from __future__ import annotations

import sqlite3

from avp.orchestration.graph import build_workflow, run_with_execution_record, thread_config
from avp.repos import JobsRepo


def test_workflow_pauses_resumes_and_respects_boundary(settings, conn, job_id):
    app = build_workflow(settings)

    # run 1: intake -> research -> script, then INTERRUPT before plan
    first = run_with_execution_record(settings, app, job_id,
                                      {"job_id": job_id, "notes": [], "error": None})
    job = JobsRepo(conn).get(job_id)
    assert job["current_state"] == "SCRIPT_READY"  # production state in SQLite
    plan = JobsRepo(conn).resume_plan(job_id)
    assert plan["checkpoint"]["stage"] == "SCRIPT"

    # run 2 (resume, same thread): graph continues from its checkpoint
    second = run_with_execution_record(settings, app, job_id, None)
    job = JobsRepo(conn).get(job_id)
    assert job["current_state"] == "PLANNING"
    notes = second["result"]["notes"]
    assert any("plan" in n for n in notes)

    # transition history shows only application-layer changes, with actors
    history = JobsRepo(conn).transitions(job_id)
    actors = {h["actor"] for h in history}
    assert actors == {"orchestration"}
    assert [h["to_state"] for h in reversed(history)] == \
        ["RESEARCHING", "SCRIPT_READY", "PLANNING"]

    # workflow_executions rows are DESCRIPTIVE records (two invoke segments)
    rows = conn.execute("SELECT status FROM workflow_executions WHERE job_id=?",
                        (job_id,)).fetchall()
    assert [r["status"] for r in rows] == ["SUCCEEDED", "SUCCEEDED"]

    # idempotent research: completed operation key survives the resume
    assert any("research=EXECUTED" in n for n in first["result"]["notes"])
    pending = JobsRepo(conn).resume_plan(job_id)["pending_operations"]
    assert pending == []  # nothing left in-flight after resume completed


def test_checkpoint_db_contains_no_production_tables(settings, conn, job_id):
    # materialize the checkpoint DB with one workflow segment first
    app = build_workflow(settings)
    run_with_execution_record(settings, app, job_id,
                              {"job_id": job_id, "notes": [], "error": None})
    ck = sqlite3.connect(str(settings.checkpoint_db_path))
    try:
        tables = {r[0] for r in ck.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        ck_cols = {r[1] for r in ck.execute("PRAGMA table_info(checkpoints)")}
    finally:
        ck.close()
    production_tables = {
        "production_jobs", "assets", "state_transitions", "events",
        "checkpoints", "usage_records", "allowance_ledger", "manifests",
        "operation_records", "generation_jobs", "production_profiles",
        "channels", "scripts", "scenes", "workflow_executions",
    }
    # LangGraph's own checkpoint table is coincidentally named "checkpoints"
    # too - exclude the NAME from the check and instead verify its SCHEMA is
    # LangGraph's (thread-keyed), not the production checkpoints schema.
    overlap = (tables & production_tables) - {"checkpoints"}
    assert not overlap, f"checkpoint DB must never hold production state: {overlap}"
    assert "thread_id" in ck_cols and "job_id" not in ck_cols and "stage" not in ck_cols


def test_interrupted_operation_recovery_from_fresh_process(settings, conn, job_id):
    """Simulated crash: drop all objects, reopen, resume via plan + graph."""
    app = build_workflow(settings)
    run_with_execution_record(settings, app, job_id,
                              {"job_id": job_id, "notes": [], "error": None})
    # -- crash boundary: every handle below is newly created from disk --
    fresh_conn = sqlite3.connect(str(settings.db_path))
    fresh_conn.row_factory = sqlite3.Row
    state = fresh_conn.execute("SELECT current_state FROM production_jobs"
                               " WHERE job_id=?", (job_id,)).fetchone()["current_state"]
    assert state == "SCRIPT_READY"
    fresh_conn.close()
    resumed = run_with_execution_record(settings, build_workflow(settings), job_id, None)
    assert resumed["status"] == "SUCCEEDED"
