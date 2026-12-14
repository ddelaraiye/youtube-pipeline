"""M2 content-intelligence pipeline (embedded LangGraph).

Extends the M1 orchestration pattern with the content stage:

    intake -> generate_script -> approve_script -> breakdown
           -> build_manifest (interrupt_before for checkpoint/resume)

BOUNDARY (unchanged from M1, D-ADD-7):
- SQLite (production DB) is the SOLE authoritative store of production
  state; nodes mutate it exclusively through the repos in avp.repos and
  avp.content.* - never through graph state.
- LangGraph checkpoints (separate AVP_CHECKPOINT_DB_PATH file) manage
  workflow EXECUTION PROGRESS only.
- Content nodes run on MOCK providers only (M2 live-call rule); the
  generate_script node is idempotent through operation keys so a resumed
  run never duplicates script versions.
- The M1 skeleton graph (orchestration/graph.py) is untouched.
"""
from __future__ import annotations

import sqlite3
from typing import Annotated, TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph

from avp.config import Settings
from avp.content.breakdown import SceneBreakdownRepo
from avp.content.generation import ScriptGenerationService
from avp.content.manifest import ManifestBuilder, ManifestValidator
from avp.content.scripts import ScriptsRepo
from avp.logging_setup import correlation, get_logger, log
from avp.operations import Operations, build_key
from avp.repos import JobsRepo
from avp.storage import StorageBackend

log_ = get_logger("avp.orchestration.content")

WORKFLOW_NAME = "m2_content_pipeline"


class ContentWorkflowState(TypedDict):
    job_id: str
    notes: Annotated[list[str], lambda a, b: (a or []) + (b or [])]
    error: str | None


def _conn_factory(settings: Settings):
    def factory() -> sqlite3.Connection:
        from avp.db import connect
        return connect(settings.db_path)
    return factory


def _node(name: str, settings: Settings, step):
    def node(state: ContentWorkflowState) -> dict:
        job_id = state["job_id"]
        with correlation(job_id=job_id, operation=f"wf:{name}"):
            conn = _conn_factory(settings)()
            try:
                note = step(conn, job_id, settings)
                log(log_, 20, f"content node {name} completed", job_id=job_id)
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
                        reason="idea accepted into the content pipeline")
    return "state=RESEARCHING"


def _generate_script(conn, job_id: str, settings: Settings) -> str:
    ops = Operations(conn)
    key = build_key(job_id, "SCRIPT", job_id, "generate_script")
    outcome = ops.run_idempotent(
        key=key, job_id=job_id, stage="SCRIPT", operation="generate_script",
        target_id=job_id,
        execute=lambda: {"script_id": ScriptGenerationService(
            conn, StorageBackend(settings.storage_root), settings
        ).generate(job_id)["script_id"]},
    )
    if outcome["status"] == "SKIPPED":
        return f"script already generated ({outcome['result']['script_id']})"
    script_id = outcome["result"]["script_id"]
    repo = JobsRepo(conn)
    job = repo.get(job_id)
    if job["current_state"] == "RESEARCHING":
        repo.transition(job_id, "SCRIPT_READY", actor="orchestration",
                        reason=f"script version persisted ({script_id})")
    return f"script_id={script_id}, state=SCRIPT_READY"


def _approve_script(conn, job_id: str, settings: Settings) -> str:
    script = ScriptsRepo(conn, StorageBackend(settings.storage_root)).approve(job_id)
    return f"approved={script['script_id']}@v{script['version']}"


def _breakdown(conn, job_id: str, settings: Settings) -> str:
    repo = SceneBreakdownRepo(conn, StorageBackend(settings.storage_root))
    scripts = ScriptsRepo(conn, StorageBackend(settings.storage_root))
    script = scripts.approved(job_id)
    ops = Operations(conn)
    key = build_key(job_id, "PLANNING", script["script_id"], "scene_breakdown")
    outcome = ops.run_idempotent(
        key=key, job_id=job_id, stage="PLANNING", operation="scene_breakdown",
        target_id=script["script_id"],
        execute=lambda: {"breakdown_id": repo.build_from_script(
            job_id, script["script_id"])["breakdown_id"]},
    )
    bd_id = (outcome["result"] or {}).get("breakdown_id")
    return f"breakdown_id={bd_id} ({outcome['status']})"


def _build_manifest(conn, job_id: str, settings: Settings) -> str:
    builder = ManifestBuilder(conn, StorageBackend(settings.storage_root))
    ops = Operations(conn)
    breakdown_id = SceneBreakdownRepo(
        conn, StorageBackend(settings.storage_root)).latest_breakdown_id(job_id)
    key = build_key(job_id, "PLANNING", f"manifest:{breakdown_id}", "build_manifest")
    outcome = ops.run_idempotent(
        key=key, job_id=job_id, stage="PLANNING", operation="build_manifest",
        target_id=f"manifest:{breakdown_id}",
        execute=lambda: {"manifest_id": builder.build(job_id)["manifest"]["manifest_id"]},
    )
    manifest_id = outcome["result"]["manifest_id"]
    # validate_manifest performs the gate AND the SCRIPT_READY->PLANNING
    # transition when production-ready (centralised in the validator)
    validation = ManifestValidator(conn, StorageBackend(settings.storage_root)) \
        .validate_manifest(job_id, manifest_id)
    return (f"manifest={manifest_id} passed={validation['passed']}"
            f" production_ready={validation['production_ready']}"
            f" errors={len(validation['errors'])}"
            f" blockers={len(validation['blockers'])}")


def build_content_workflow(settings: Settings):
    """Compile the M2 content graph with the LangGraph SQLite checkpointer.
    interrupt_before=['build_manifest'] keeps the M1 checkpoint/resume
    demonstration alive on the content stage."""
    cp_conn = sqlite3.connect(str(settings.checkpoint_db_path), check_same_thread=False)
    saver = SqliteSaver(cp_conn)

    graph = StateGraph(ContentWorkflowState)
    graph.add_node("intake", _node("intake", settings, _intake))
    graph.add_node("generate_script", _node("generate_script", settings, _generate_script))
    graph.add_node("approve_script", _node("approve_script", settings, _approve_script))
    graph.add_node("breakdown", _node("breakdown", settings, _breakdown))
    graph.add_node("build_manifest", _node("build_manifest", settings, _build_manifest))
    graph.add_edge(START, "intake")
    graph.add_edge("intake", "generate_script")
    graph.add_edge("generate_script", "approve_script")
    graph.add_edge("approve_script", "breakdown")
    graph.add_edge("breakdown", "build_manifest")
    graph.add_edge("build_manifest", END)
    return graph.compile(checkpointer=saver, interrupt_before=["build_manifest"])


def thread_config(job_id: str) -> dict:
    return {"configurable": {"thread_id": f"content_{job_id}"}}


def run_content_pipeline(settings: Settings, job_id: str,
                         resume: bool = False) -> dict:
    """Run (or resume) the content pipeline, recording a DESCRIPTIVE
    workflow_executions row. job state changes happen only inside nodes via
    repos."""
    graph = build_content_workflow(settings)
    factory = _conn_factory(settings)
    conn = factory()
    try:
        repo = JobsRepo(conn)
        repo.get(job_id)
        execution = repo.start_execution(job_id, WORKFLOW_NAME)
    finally:
        conn.close()
    try:
        graph_input = None if resume else {"job_id": job_id, "notes": [], "error": None}
        result = graph.invoke(graph_input, thread_config(job_id))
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
