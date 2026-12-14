"""M1 acceptance: approved transitions succeed, invalid ones are rejected;
transition history persists; PAUSED_ALLOWANCE_EXHAUSTED semantics."""
from __future__ import annotations

import pytest

from avp import errors, statemachine
from avp.repos import JobsRepo
from avp.statemachine import PAUSED_STATE


def test_job_starts_in_idea(conn, job_id):
    job = JobsRepo(conn).get(job_id)
    assert job["current_state"] == "IDEA" and job["current_stage"] == "INTAKE"


def test_happy_path_transitions_record_history(conn, job_id):
    repo = JobsRepo(conn)
    for to_state, reason in [
        ("RESEARCHING", "intake accepted"),
        ("SCRIPT_READY", "script persisted"),
        ("PLANNING", "script accepted"),
        ("ASSET_PRODUCTION", "manifest validated"),
    ]:
        t = repo.transition(job_id, to_state, actor="tester", reason=reason)
        assert t["from_state"] != t["to_state"]
    job = repo.get(job_id)
    assert job["current_state"] == "ASSET_PRODUCTION"
    assert job["current_stage"] == "ASSET_PRODUCTION"  # stage mapping
    history = repo.transitions(job_id)
    assert [h["to_state"] for h in reversed(history)] == \
        ["RESEARCHING", "SCRIPT_READY", "PLANNING", "ASSET_PRODUCTION"]
    assert all(h["actor"] == "tester" for h in history)


def test_invalid_transition_rejected_and_recorded(conn, job_id):
    repo = JobsRepo(conn)
    with pytest.raises(errors.InvalidTransitionError):
        repo.transition(job_id, "PUBLISHED", actor="tester")  # IDEA -> PUBLISHED
    job = repo.get(job_id)
    assert job["current_state"] == "IDEA"  # unchanged
    events = conn.execute(
        "SELECT detail_json FROM events WHERE job_id=? AND outcome='BYPASS_BLOCKED'",
        (job_id,)).fetchall()
    assert len(events) == 1 and "PUBLISHED" in events[0]["detail_json"]


def test_unknown_state_value_rejected(conn, job_id):
    with pytest.raises(errors.InvalidTransitionError):
        JobsRepo(conn).transition(job_id, "NOT_A_STATE")


def test_terminal_states_accept_no_outgoing(conn, job_id):
    repo = JobsRepo(conn)
    repo.transition(job_id, "RESEARCHING")
    repo.transition(job_id, "FAILED", reason="unrecoverable")  # active -> FAILED
    with pytest.raises(errors.InvalidTransitionError):
        repo.transition(job_id, "RESEARCHING")  # FAILED is terminal


def test_cancelled_allowed_from_any_active_state(conn, job_id):
    repo = JobsRepo(conn)
    repo.transition(job_id, "CANCELLED", actor="owner", reason="owner decision")
    assert repo.get(job_id)["current_state"] == "CANCELLED"


def test_allowance_pause_and_resume(conn, job_id):
    repo = JobsRepo(conn)
    repo.transition(job_id, "RESEARCHING")
    repo.transition(job_id, PAUSED_STATE, actor="allowance_guard",
                    reason="flow credits exhausted for today")
    assert repo.get(job_id)["current_state"] == PAUSED_STATE
    # resume to anything other than the paused-from state is rejected
    with pytest.raises(errors.InvalidTransitionError):
        repo.transition(job_id, "PLANNING")
    # resume returns to the paused-from state (derived from history)
    t = repo.transition(job_id, "RESEARCHING", actor="operator",
                        reason="daily window reset")
    assert t["from_state"] == PAUSED_STATE and t["to_state"] == "RESEARCHING"


def test_pause_requires_reason(conn, job_id):
    with pytest.raises(errors.InvalidTransitionError):
        JobsRepo(conn).transition(job_id, PAUSED_STATE, actor="allowance_guard")


def test_approved_transition_table_covers_spec():
    # spot-check the approved §3 table is encoded as written
    assert statemachine.is_valid_transition("QA", "REVIEW_REQUIRED")
    assert statemachine.is_valid_transition("QA", "REVISION_REQUIRED")
    assert statemachine.is_valid_transition("REVIEW_REQUIRED", "APPROVED")
    assert statemachine.is_valid_transition("APPROVED", "APPROVAL_VERIFIED")
    assert statemachine.is_valid_transition("UPLOADING", "UPLOADED_PRIVATE")
    assert statemachine.is_valid_transition("UPLOADED_PRIVATE", "PUBLISHED")
    assert statemachine.is_valid_transition("SCHEDULED", "PUBLISHED")
    assert statemachine.is_valid_transition("REJECTED", "ARCHIVED")
    assert statemachine.is_valid_transition("REVISION_REQUIRED", "RENDERING")
    assert not statemachine.is_valid_transition("IDEA", "RENDERING")
    assert not statemachine.is_valid_transition("PUBLISHED", "RESEARCHING")
