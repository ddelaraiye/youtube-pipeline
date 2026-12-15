# DECISION RECORD YTP-D01

**Title:** M4 remains the canonical application; M5 becomes a capability/reference implementation whose QA and approval capabilities are integrated into M4.
**Status:** APPROVED by the owner (recorded in the handoff directive establishing this repository; re-affirmed here verbatim in intent).
**Date of approval:** before 2026-12-14 (approved prior to repository establishment).
**Supersedes:** any earlier suggestion that M5's reconstructed host becomes the production application.

## Decision

1. M4's existing application, database, rendering identity and API contracts
   are the foundation. Nothing about them is renegotiated by this record.
2. M5's QA, revision lifecycle, approval invalidation, checksum verification
   and tamper-rejection implementations are to be inspected and mapped onto
   M4's existing architecture.
3. The integration reuses M4's authoritative persistence and render
   registry. No competing production database and no second render identity
   may be introduced.
4. Notion remains a projection/interface, never authoritative.
5. Integration tests must prove that an actual M4 render can be reviewed,
   revised, invalidated, approved against its exact checksum, and rejected
   if its contents are subsequently tampered with.
6. M6 publishing is explicitly outside the scope of the integration task.

## Current implementation status of this decision

- **Not started.** Repository establishment stopped at preservation +
  verification.
- **Source recovered.** The M5 archive was found inside the Library's
  `UNPACK.zip` → `Youtube-Pipeline.zip` nested archive chain. Its SHA-256,
  independent demo/test results and host-compatibility findings are recorded
  in `docs/source-record/M5_RECOVERY_NOTICE.md`.
- **Capability map complete:** the recovered QA/review/revision/approval
  source is mapped to M4's existing registries, persistence and render
  identity in `docs/source-record/M5_RECOVERY_NOTICE.md`.
- **Owner authorization:** the M5→M4 integration is authorized, but must
  follow P1 (Studio shell) and P2 (connected M1–M4 workspace) in
  `docs/product/PRODUCT_ROADMAP.md`. This sequence was reaffirmed on
  2026-12-15.
- The M5 reconstructed host and migration 001 must not be merged. No
  integration has started.

## Provenance caveat

The repository-establishment directive references a previously prepared
handoff package containing this record (`DECISION_RECORD_YTP-D01.md`) plus
updated `PROJECT_HANDOFF.md` and `TECHNICAL_AUDIT.md`. That package was not
present in the accessible archive during establishment (verified — see
`docs/VERIFICATION_REPORT.md`, item V-07). This file is a faithful
restatement of the decision as recorded in the establishment directive, not
a copy of the original document. If the original package surfaces, it should
be preserved under `docs/source-record/` alongside this file.
