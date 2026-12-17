# AGENTS.md — instructions for coding agents

This file governs any agent or engineer working in this repository. Read it
before changing anything. Also read `docs/PROJECT_HANDOFF.md`, `docs/TECHNICAL_AUDIT.md` and
`docs/product/AGENT_GUIDE.md` plus the product vision, architecture,
principles and roadmap in `docs/product/`.

## Canonical boundaries (do not violate)

1. **M4 is the canonical application.** The application lives in `src/avp/`
   with `migrations/0001–0008`. Everything under `docs/` is specification,
   record or evidence — never running code.
2. **M5 capabilities are integrated INTO M4; the M5 host is not.** The
   recovered archive remains a capability reference only (see
   `docs/source-record/M5_RECOVERY_NOTICE.md`). Its reconstructed host
   (`app/` layout, own migrations/services) must NOT be merged into M4.
   The QA/review/revision/approval capabilities live in `src/avp/qa/` and
   `migrations/0007_qa_editorial.sql`, adapted to canonical M4 contracts
   (P3, owner-authorized).
3. **SQLite is the single authoritative production store** (`AVP_DB_PATH`,
   WAL mode). Do not introduce a second production database, a second asset
   registry, a second render identity or a second media store. LangGraph
   checkpoints live only in the separate `AVP_CHECKPOINT_DB_PATH`.
4. **Notion is a projection/interface, never the authoritative database.**
5. **Do not reverse approved decisions** — see
   `docs/decisions/DECISION_RECORD_YTP-D01.md`. Changes to approved
   architecture require a new owner-approved decision record.
6. **Migrations are additive.** Never drop/retype existing tables; add new
   migrations with sequential numbers.
7. **Media engineering stays separated from creative generation.** M4 media
   modules are deterministic; AI providers produce creative inputs only.
8. **Distribution is a separate lifecycle, operator-controlled and
   approval-gated** (P4, owner-authorized): `src/avp/distribution/` +
   migration 0008. It consumes only exact approved renders through the P3
   consumption-time verification; it must NEVER change production job
   state, never upload without an explicit operator initiation, never store
   OAuth tokens in the database/logs, and never silently duplicate a
   completed publication. No speculative second-platform adapters; the
   extension seam is the adapter factory in
   `avp.distribution.service.default_adapter_factory`.

## Testing requirements

- Every change keeps the full suite green: `pytest` → 202 baseline tests
  (59 M1 + 43 M2 + 49 M3 + 51 M4); the product branch additionally carries
  4 Studio shell tests, 1 cross-thread regression test, 1 asset-file serving
  test, 7 P2 workspace journey tests, 1 P2 workspace marker test, 12 P3
  QA/editorial/approval tests and 23 P4 distribution tests (247 total on
  `product/personal-studio-v1`). Add tests for new behaviour.
- Do not weaken a test to make it pass. If a contract must change, record a
  deliberate, owner-visible change in `CHANGELOG.md` (established practice:
  see CHANGELOG entries 2.0.0 and 3.0.0).
- Rendering tests require `ffmpeg`/`ffprobe` on PATH and the `pillow`
  package (A-01's dependency declaration is corrected and clean-install
  verified; see `docs/TECHNICAL_AUDIT.md`).
- Idempotency matters: operation-key semantics (§6 of DATA_MODEL) are
  exercised by `test_operations_idempotency.py` — keep them intact.

## Security rules

- Never commit `.env`, credentials, tokens, private URLs, personal data or
  machine-specific configuration. `.env.example` carries placeholders only.
- All `AVP_`-prefixed configuration; secrets never enter code, logs or the
  committed tree. The event/log redaction filter (`src/avp/logging_setup.py`)
  must stay intact.
- **Distribution credentials (P4):** OAuth refresh/access tokens live ONLY in
  the local credential store (`src/avp/distribution/credentials.py`: OS
  keyring when importable, else a chmod-600 file store) — NEVER in SQLite,
  API responses or logs. The Google Cloud client-configuration file is
  referenced by `AVP_YOUTUBE_CLIENT_SECRETS_PATH` and read at use time.
  Keep the redaction and store boundaries intact; a regression test asserts
  tokens never reach the database.
- `AVP_PAID_OPS_ENABLED` must remain `false`. The structural paid-operations
  guard in `src/avp/providers/base.py` must stay intact. Any paid API,
  subscription, account creation, cloud service or deployment requires
  explicit owner approval first. (YouTube Data API usage is free-tier only;
  the upload path stays operator-initiated.)
- If you ever find a credential in an old artifact, flag it to the owner for
  rotation; do not reproduce or commit it.

## Product direction and milestone scope

The owner-approved product is one connected AI-assisted production Studio:
personal studio first (one operator/active channel), architected for reusable
multi-channel/platform capability, with SaaS potential preserved but no
premature teams, multi-tenancy or billing. Follow `docs/product/` for the
product contract and required order: P0 direction → P1 Studio shell → P2
M1–M4 connected workspace → P3 M5 integration → P4 M6 distribution (separate
authorization) → P5 second-format validation/expansion.

M0 v2.2 remains the controlling engineering specification. M1–M4 backend
engine is implemented. The P1 Studio shell and the P2 M1–M4 connected
workspace are implemented on the product branch (workspace tabs, creative
library, lifecycle actions, recovery — see `docs/product/PRODUCT_ROADMAP.md`
§2). The P3 M5 QA/editorial integration is implemented on it as well
(`src/avp/qa/`, migration 0007, Studio Review workspace — reports,
findings, revisions, render-bound approvals). The P4 distribution
integration is implemented on it under the owner-authorized P4 assignment
(`src/avp/distribution/`, migration 0008, Studio Distribution workspace —
prepare/preflight/confirm/initiate lifecycle, YouTube adapter, manual mode);
live publishing still requires the operator's own Google OAuth setup and
has not been executed. M7 reliability/expansion and second platforms are
not started; do not begin them without separate explicit owner
authorization.

## How to make and document changes

1. Work on a feature branch; keep commits logically separated.
2. Update `CHANGELOG.md` for any contract-visible change (the file's own
   convention: "no silent contract changes").
3. Update `docs/MILESTONE_STATUS.md` and `docs/TECHNICAL_AUDIT.md` when your
   change alters milestone reality or resolves/records a defect (A-xx).
4. Keep `docs/source-record/SOURCE_INVENTORY.md` accurate if you add or move
   source material.
5. Honest reporting is a hard rule: distinguish implemented / demonstrated /
   mocked / deferred. Never upgrade a recorded claim to "independently
   reproduced" unless you actually reproduced it, and cite how.

## Explicit warning

**The recovered M5 archive itself is still not merged into this
repository.** Recorded M5 results (20/20 demo steps, 71/71 tests) were
produced against a reconstructed M1–M4 host inside the M5 sandbox, not
against this application. The P3 integration (2026-12-17) re-implemented
the capabilities natively on M4 contracts and proves them with
`tests/test_qa_editorial_m5.py` against real M4 renders — treat THOSE
tests as the integration evidence, never the archive's recorded numbers.
Do not use the archive's host code, migrations or test numbers as proof of
anything in this repository.
