"""QA capability layer (P3 / M5 integration) - package boundary.

The recovered M5 archive is a capability reference only (YTP-D01,
M5_RECOVERY_NOTICE.md §4): its reconstructed host, repositories and schema
are NOT adopted. This package adapts the QA / review / revision / approval
CAPABILITIES onto the canonical M4 contracts:

- renders are read from the M4 `renders` table (render_id + render_identity
  + output_sha256) and outputs are resolved through the M1 StorageBackend;
- job state changes go exclusively through JobsRepo.transition (no direct
  state writes, no parallel state machine);
- audit/idempotency stay in the M1 event log and operation_records;
- reports and approvals are immutable evidence (trigger-enforced); findings
  move forward only through the approved resolution workflow.
"""
from avp.qa.engine import QAService          # noqa: F401
from avp.qa.reviews import ReviewService     # noqa: F401
from avp.qa.revisions import RevisionService  # noqa: F401
from avp.qa.approvals import ApprovalService, invalidate_for_new_render  # noqa: F401
