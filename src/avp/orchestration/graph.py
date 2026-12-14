"""Embedded LangGraph orchestration skeleton (D-ADD-7 resolution).

BOUNDARY (binding, IMPLEMENTATION_ROADMAP M1):
- SQLite (production DB) is the sole authoritative store of production
  state: jobs, assets, approvals, costs, dependencies.
- LangGraph checkpoints manage WORKFLOW EXECUTION PROGRESS ONLY (resume /
  interrupt of in-flight runs). They live in a SEPARATE SQLite file
  (AVP_CHECKPOINT_DB_PATH) so the boundary is physically verifiable: the
  checkpoint DB contains only LangGraph's own tables, never production data.
- Workflow execution status is descriptive (workflow_executions rows); job
  state changes ONLY through the application layer (repos.JobsRepo).
- n8n is NOT introduced (alternative only if the owner explicitly selects it).

The skeleton walks one job through intake -> research -> script -> plan,
pausing before `plan` (interrupt) to demonstrate checkpoint + resume. Nodes
mutate production state exclusively via repos (SQLite); graph state carries
only job_id and ephemeral progress notes.
"""
from __future__ import annotations

import sqlite3
from typing import Annotated, TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph

from avp import statemachine
from avp.config import Settings
from avp.events import record_event
from avp.logging_setup import correlation, get_logger, log
from avp.operations import Operations, build_key
from avp.repos import JobsRepo, ManifestsRepo

log_ = get_logger("avp.orchestration")

WORKFLOW_NAME = "m1_skeleton_pipeline"


class WorkflowState(TypedDict):
    job_id: str
    notes: Annotated[list[str], lambda a, b: (a or []) + (b or [])]
    error: str | None


def _conn_factory(settings: Settings):
    def factory() -> sqlite3.Connection:
        from avp.db import connect
        return connect(settings.db_path)
    return factory


def _make_node(name: str, settings: Settings, step):
    """Wrap a production-state step so every node logs with correlation."""
    def node(state: WorkflowState) -> dict:
        job_id = state["job_id"]
        with correlation(job_id=job_id, operation=f"wf:{name}"):
            factory = _conn_factory(settings)
            conn = factory()
            try:
                note = step(conn, job_id, settings)
                log(log_, 20, f"node {name} completed", job_id=job_id)
                return {"notes": [f"{name}: {note}"]}
            finally:
                conn.close()
    node.__name__ = name
    return node


def _intake(conn, job_id: str, settings: Settings) -> str:
    repo = JobsRepo(conn)
    job = repo.get(job_id)
    if job["current_state"] == "IDEA":
        repo.transition(job_id, "RESEARCHING", actor="orchestration",
                        reason="intake accepted (workflow skeleton)")
    return "state=RESEARCHING"


def _research(conn, job_id: str, settings: Settings) -> str:
    repo = JobsRepo(conn)
    ops = Operations(conn)
    key = build_key(job_id, "RESEARCH", job_id, "mock_research")
    outcome = ops.run_idempotent(
        key=key, job_id=job_id, stage="RESEARCH", operation="mock_research",
        target_id=job_id,
        execute=lambda: {"findings": "mock research complete"},
    )
    repo.transition(job_id, "SCRIPT_READY", actor="orchestration",
                    reason="script version persisted (mock research output)")
    repo.write_checkpoint(job_id, "RESEARCH")
    return f"research={outcome['status']}, state=SCRIPT_READY"


def _script(conn, job_id: str, settings: Settings) -> str:
    repo = JobsRepo(conn)
    repo.write_checkpoint(job_id, "SCRIPT")
    return "checkpoint=SCRIPT"


def _plan(conn, job_id: str, settings: Settings) -> str:
    from avp.storage import StorageBackend
    repo = JobsRepo(conn)
    manifests = ManifestsRepo(conn, StorageBackend(settings.storage_root))
    # stub manifest content: manifest v1 schema itself arrives at M2
    manifests.create(job_id, {"stub": True, "note": "M1 skeleton manifest"})
    repo.transition(job_id, "PLANNING", actor="orchestration",
                    reason="manifest persisted by the orchestration skeleton")
    repo.write_checkpoint(job_id, "PLANNING")
    return "state=PLANNING"


def build_workflow(settings: Settings):
    """Compile the skeleton graph with the LangGraph SQLite checkpointer."""
    cp_conn = sqlite3.connect(str(settings.checkpoint_db_path), check_same_thread=False)
    saver = SqliteSaver(cp_conn)

    graph = StateGraph(WorkflowState)
    graph.add_node("intake", _make_node("intake", settings, _intake))
    graph.add_node("research", _make_node("research", settings, _research))
    graph.add_node("script", _make_node("script", settings, _script))
    graph.add_node("plan", _make_node("plan", settings, _plan))
    graph.add_edge(START, "intake")
    graph.add_edge("intake", "research")
    graph.add_edge("research", "script")
    graph.add_edge("script", "plan")
    graph.add_edge("plan", END)
    # interrupt before `plan`: demonstrates checkpoint/resume of execution
    # progress (workflow level only - job state is untouched in SQLite)
    return graph.compile(checkpointer=saver, interrupt_before=["plan"])


def thread_config(job_id: str) -> dict:
    return {"configurable": {"thread_id": f"wf_{job_id}"}}


def run_with_execution_record(settings: Settings, app, job_id: str, graph_input) -> dict:
    """Invoke the graph while recording a DESCRIPTIVE workflow_executions row
    (job state changes happen only inside node steps via repos). Pass
    graph_input=None together with the SAME thread_id/job_id to resume an
    interrupted run from its LangGraph checkpoint."""
    factory = _conn_factory(settings)
    conn = factory()
    try:
        repo = JobsRepo(conn)
        execution = repo.start_execution(job_id, WORKFLOW_NAME)
    finally:
        conn.close()
    try:
        result = app.invoke(graph_input, thread_config(job_id))
        conn = factory()
        try:
            JobsRepo(conn).finish_execution(execution["execution_id"], "SUCCEEDED")
        finally:
            conn.close()
        return {"execution_id": execution["execution_id"], "status": "SUCCEEDED",
                "result": result}
    except Exception as exc:
        conn = factory()
        try:
            JobsRepo(conn).finish_execution(execution["execution_id"], "FAILED",
                                             error_detail=str(exc))
        finally:
            conn.close()
        raise
