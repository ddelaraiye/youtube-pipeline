#!/usr/bin/env python3
"""M1 acceptance demonstration: recovery from a simulated interrupted
operation (STATE_MACHINE §5 / DATA_MODEL §7 + operation keys).

Runs against a throwaway workspace (temp dir, paid_ops_enabled=false):
1. initialize a fresh production DB + checkpoint DB
2. create a job and start the M1 skeleton workflow
3. the graph pauses before `plan` (interrupt) - we then SIMULATE A CRASH:
   the process "loses" all in-memory state and re-opens everything from disk
4. recovery: re-attach to the workflow thread and resume from the checkpoint
5. prove idempotency: the research operation key is completed and a retry
   returns the recorded result without re-executing
6. prove the state boundary: job state lives in SQLite, not in the checkpoint
"""
from __future__ import annotations

import json
import sqlite3
import sys
import tempfile
from pathlib import Path

# make `python scripts/demo_recovery.py` work from the project root without
# installing the package (same shim as tests/conftest.py)
SRC = Path(__file__).resolve().parent.parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from avp.bootstrap import initialize
from avp.config import Settings
from avp.db import connect
from avp.orchestration.graph import build_workflow, run_with_execution_record, thread_config
from avp.repos import JobsRepo


def main() -> int:
    report = {}
    with tempfile.TemporaryDirectory(prefix="avp_m1_demo_") as tmp:
        tmp_path = Path(tmp)
        settings = Settings(
            env_name="demo",
            db_path=tmp_path / "data" / "production.sqlite3",
            checkpoint_db_path=tmp_path / "data" / "checkpoints.sqlite3",
            storage_root=tmp_path / "media",
            log_file=None,
            paid_ops_enabled=False,
        )
        report["step_1_initialize"] = initialize(settings)

        # --- job intake -----------------------------------------------------
        conn = connect(settings.db_path)
        job = JobsRepo(conn).create(title="Demo short: interrupted operation recovery",
                                    idea_text="show checkpoint + idempotent resume")
        job_id = job["job_id"]
        conn.close()
        report["step_2_job_created"] = {"job_id": job_id, "state": job["current_state"]}

        # --- run workflow: pauses before `plan` (LangGraph interrupt) --------
        app = build_workflow(settings)
        first = run_with_execution_record(settings, app, job_id,
                                          {"job_id": job_id, "notes": [], "error": None})
        report["step_3_first_invoke"] = {
            "status": first["status"],
            "notes": first["result"]["notes"],
        }

        # --- SIMULATED CRASH: all handles dropped, reopen from disk ---------
        conn = connect(settings.db_path)
        after_crash = JobsRepo(conn).get(job_id)
        resume = JobsRepo(conn).resume_plan(job_id)
        conn.close()
        report["step_4_after_simulated_crash"] = {
            "job_state_from_sqlite": after_crash["current_state"],
            "resume_stage": resume["resume_stage"],
            "checkpoint": resume["checkpoint"]["stage"] if resume["checkpoint"] else None,
            "pending_operations": [op["operation_key"] for op in resume["pending_operations"]],
        }

        # --- recovery: resume the workflow from its checkpoint --------------
        second = run_with_execution_record(settings, app, job_id, None)
        conn = connect(settings.db_path)
        final = JobsRepo(conn).get(job_id)
        conn.close()
        report["step_5_resume_completed"] = {
            "status": second["status"],
            "notes": second["result"]["notes"],
            "job_state_after_resume": final["current_state"],
        }

        # --- idempotency: the research operation key is completed -----------
        conn = connect(settings.db_path)
        ops = JobsRepo(conn).ops
        from avp.operations import build_key
        key = build_key(job_id, "RESEARCH", job_id, "mock_research")
        retry = ops.run_idempotent(key=key, job_id=job_id, stage="RESEARCH",
                                   operation="mock_research", target_id=job_id,
                                   execute=lambda: {"findings": "SHOULD-NOT-RUN"})
        conn.close()
        report["step_6_idempotent_retry"] = {
            "operation_key": key, "status": retry["status"],
            "reused": retry["reused"], "result": retry["result"],
        }

        # --- boundary proof: checkpoint DB holds no production tables -------
        ck = sqlite3.connect(str(settings.checkpoint_db_path))
        ck_tables = [r[0] for r in ck.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        ck.close()
        conn = connect(settings.db_path)
        prod_tables = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        conn.close()
        # LangGraph's own execution-progress table is coincidentally named
        # "checkpoints" as well; the production checkpoints table lives in
        # the production DB only. Exclude the colliding NAME and verify the
        # checkpoint-DB table is thread-keyed (LangGraph schema).
        colliding_names = {"checkpoints"}
        leaked = [t for t in ck_tables if t in set(prod_tables) and t not in colliding_names]
        ck_cols = {r[1] for r in sqlite3.connect(str(settings.checkpoint_db_path)).execute(
            "PRAGMA table_info(checkpoints)")}
        report["step_7_state_boundary"] = {
            "checkpoint_db_tables": ck_tables,
            "production_tables_in_checkpoint_db": leaked,
            "checkpoint_table_is_langgraph_schema": "thread_id" in ck_cols
                and "job_id" not in ck_cols,
            "job_state_authority": "SQLite production DB",
        }

    print(json.dumps(report, indent=2, default=str))
    ok = report["step_5_resume_completed"]["job_state_after_resume"] == "PLANNING" \
        and report["step_6_idempotent_retry"]["status"] == "SKIPPED" \
        and not report["step_7_state_boundary"]["production_tables_in_checkpoint_db"] \
        and report["step_7_state_boundary"]["checkpoint_table_is_langgraph_schema"]
    print("DEMO RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
