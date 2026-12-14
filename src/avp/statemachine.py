"""Approved production job states and validated transitions.

Source: STATE_MACHINE §2 (states) and §3 (transition table), plus the v2.2
addition PAUSED_ALLOWANCE_EXHAUSTED (IMPLEMENTATION_ROADMAP M1): any active
state may pause into it when its applicable allowance is exhausted; resuming
returns the job to the state it was paused from (derived from the
state_transitions history - no schema change to production_jobs).

Invalid transitions are rejected and recorded as BYPASS_BLOCKED events
(STATE_MACHINE §3); every accepted transition writes state_transitions.
"""

STATES = {
    "IDEA", "RESEARCHING", "SCRIPT_READY", "PLANNING", "ASSET_PRODUCTION",
    "RENDERING", "QA", "REVIEW_REQUIRED", "REVISION_REQUIRED", "APPROVED",
    "APPROVAL_VERIFIED", "UPLOAD_PENDING", "UPLOADING", "UPLOADED_PRIVATE",
    "SCHEDULED", "PUBLISHED", "CANCELLED", "REJECTED", "FAILED", "ARCHIVED",
    "PAUSED_ALLOWANCE_EXHAUSTED",
}

ACTIVE_STATES = {
    "IDEA", "RESEARCHING", "SCRIPT_READY", "PLANNING", "ASSET_PRODUCTION",
    "RENDERING", "QA", "REVIEW_REQUIRED", "REVISION_REQUIRED", "APPROVED",
    "APPROVAL_VERIFIED", "UPLOAD_PENDING", "UPLOADING", "UPLOADED_PRIVATE",
    "SCHEDULED",
}

TERMINAL_STATES = {"PUBLISHED", "CANCELLED", "REJECTED", "FAILED", "ARCHIVED"}
PAUSED_STATE = "PAUSED_ALLOWANCE_EXHAUSTED"

# STATE_MACHINE §3 explicit transitions (from_state, to_state)
EXPLICIT_TRANSITIONS = {
    ("IDEA", "RESEARCHING"),
    ("RESEARCHING", "SCRIPT_READY"),
    ("SCRIPT_READY", "PLANNING"),
    ("PLANNING", "ASSET_PRODUCTION"),
    ("ASSET_PRODUCTION", "RENDERING"),
    ("RENDERING", "QA"),
    ("QA", "REVIEW_REQUIRED"),
    ("QA", "REVISION_REQUIRED"),
    ("REVIEW_REQUIRED", "REVISION_REQUIRED"),
    ("REVIEW_REQUIRED", "APPROVED"),
    ("REVISION_REQUIRED", "ASSET_PRODUCTION"),
    ("REVISION_REQUIRED", "RENDERING"),
    ("APPROVED", "APPROVAL_VERIFIED"),
    ("APPROVAL_VERIFIED", "UPLOAD_PENDING"),
    ("UPLOAD_PENDING", "UPLOADING"),
    ("UPLOADING", "UPLOADED_PRIVATE"),
    ("UPLOADED_PRIVATE", "SCHEDULED"),
    ("UPLOADED_PRIVATE", "PUBLISHED"),
    ("SCHEDULED", "PUBLISHED"),
    ("REJECTED", "ARCHIVED"),
}

# Exceptional transitions from any active state (STATE_MACHINE §3 rows
# "Any active state → FAILED / CANCELLED") plus the v2.2 allowance pause.
DYNAMIC_TARGETS = {"FAILED", "CANCELLED", PAUSED_STATE}

# DATA_MODEL §7 stages; a state maps to the stage the job is executing/awaiting.
STAGES = ["INTAKE", "RESEARCH", "SCRIPT", "PLANNING", "ASSET_PRODUCTION",
          "RENDERING", "QA", "REVIEW", "APPROVAL", "PUBLISH"]

STAGE_FOR_STATE = {
    "IDEA": "INTAKE",
    "RESEARCHING": "RESEARCH",
    "SCRIPT_READY": "SCRIPT",
    "PLANNING": "PLANNING",
    "ASSET_PRODUCTION": "ASSET_PRODUCTION",
    "RENDERING": "RENDERING",
    "QA": "QA",
    "REVIEW_REQUIRED": "REVIEW",
    "REVISION_REQUIRED": "REVIEW",
    "APPROVED": "APPROVAL",
    "APPROVAL_VERIFIED": "PUBLISH",
    "UPLOAD_PENDING": "PUBLISH",
    "UPLOADING": "PUBLISH",
    "UPLOADED_PRIVATE": "PUBLISH",
    "SCHEDULED": "PUBLISH",
    "PUBLISHED": "PUBLISH",
    "CANCELLED": "INTAKE",
    "REJECTED": "REVIEW",
    "FAILED": "INTAKE",
    "ARCHIVED": "INTAKE",
}


def is_valid_transition(from_state: str, to_state: str) -> bool:
    """Pure validation of the approved transition table."""
    if from_state not in STATES or to_state not in STATES:
        return False
    if from_state == PAUSED_STATE:
        # resume: back to the paused-from state (validated against history
        # by the caller, which resolves it from state_transitions)
        return to_state in ACTIVE_STATES
    if to_state == PAUSED_STATE:
        return from_state in ACTIVE_STATES
    if to_state in {"FAILED", "CANCELLED"}:
        return from_state in ACTIVE_STATES
    return (from_state, to_state) in EXPLICIT_TRANSITIONS


def resolve_resume_target(history_rows: list) -> str | None:
    """Given a job's state_transitions rows (any order), return the state the
    job was in when it most recently paused into PAUSED_ALLOWANCE_EXHAUSTED."""
    best = None
    for r in history_rows:
        if r["to_state"] == PAUSED_STATE:
            if best is None or (r["created_at"], r["transition_id"]) > (best["created_at"], best["transition_id"]):
                best = r
    return best["from_state"] if best else None
