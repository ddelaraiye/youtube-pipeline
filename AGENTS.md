# AGENTS.md — instructions for coding agents

This file governs any agent or engineer working in this repository. Read it
before changing anything. Also read `docs/PROJECT_HANDOFF.md`, `docs/TECHNICAL_AUDIT.md` and
`docs/product/AGENT_GUIDE.md` plus the product vision, architecture,
principles and roadmap in `docs/product/`.

## Canonical boundaries (do not violate)

1. **M4 is the canonical application.** The application lives in `src/avp/`
   with `migrations/0001–0006`. Everything under `docs/` is specification,
   record or evidence — never running code.
2. **M5 is recovered but NOT integrated.** The archive is a capability
   reference only (see `docs/source-record/M5_RECOVERY_NOTICE.md`). Its
   reconstructed host (`app/` layout, own migrations/services) must NOT be
   merged into M4. Only its QA/approval capabilities map into M4, and only
   after the P1 Studio shell and P2 M1–M4 connected production workspace are
   delivered per `docs/product/PRODUCT_ROADMAP.md`.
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

## Testing requirements

- Every change keeps the full suite green: `pytest` → 202 baseline tests
  (59 M1 + 43 M2 + 49 M3 + 51 M4); the product branch additionally carries
  4 Studio shell tests, 1 cross-thread regression test, 1 asset-file serving
  test, 7 P2 workspace journey tests and 1 P2 workspace marker test
  (216 total on `product/personal-studio-v1`). Add tests for new behaviour.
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
- `AVP_PAID_OPS_ENABLED` must remain `false`. The structural paid-operations
  guard in `src/avp/providers/base.py` must stay intact. Any paid API,
  subscription, account creation, cloud service or deployment requires
  explicit owner approval first.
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
engine is implemented. The P1 Studio shell is verified on the product branch
and the P2 M1–M4 connected workspace is implemented on it (workspace tabs,
creative library, lifecycle actions, recovery — see `docs/product/PRODUCT_ROADMAP.md`
§2). M5 source is recovered but not integrated. M6 publishing and later
reliability/expansion are not started. Do not skip P3 to start M6, and do not
begin M6 without separate explicit owner authorization.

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

**M5 is not integrated with M4.** Recorded M5 results (20/20 demo steps,
71/71 tests) were produced against a reconstructed M1–M4 host inside the M5
sandbox, not against this application. Treating those numbers as proof of
integration is the single most likely way to break this project's integrity.
