# MILESTONE_STATUS.md

Actual status of M0–M7 with evidence, per the controlling M0 v2.2 map
(`docs/milestones/M0_REVIEW_PACKAGE.md`, `IMPLEMENTATION_ROADMAP.md`).
Rule: a milestone is not marked complete merely because a report exists —
each row states what was verified and what remains open. Dates are
completion dates from evidence (file timestamps inside the implementation
ZIPs and report contents); repository commits carry establishment dates
only and do not claim historical dates.

| Milestone | Scope (M0 v2.2) | Status | Evidence | Outstanding exit criteria |
|---|---|---|---|---|
| M0 | Architecture, requirements, milestone definition | **Complete** — closed by owner review | `M0_REVIEW_PACKAGE.md`, `M0_VERIFICATION_RECORD.md`, `M0_FINAL_CLOSURE_CHANGELOG.md` (all committed); controlling v2.2 docs committed under `docs/architecture/` | None recorded; v2.2 is the controlling baseline |
| M1 | Production infrastructure: SQLite+WAL, state machine, asset registry, storage, FastAPI, embedded LangGraph, allowance guard, idempotency/recovery | **Complete** — 59 M1 tests; re-verified inside the 202-test suite on 2026-12-14 | `CHANGELOG.md` [1.0.0]; `scripts/demo_recovery.py`; suite run (VERIFICATION_REPORT V-03) | None open |
| M2 | Content intelligence: ideas, profiles, versioned scripts, scene breakdown, routes, gated manifests | **Complete** — 43 M2 tests; re-verified in suite | `CHANGELOG.md` [2.0.0]; `M2_REPORT.md`; suite run | None open |
| M3 | Characters & creative providers: character registry/versioning, references, voice profiles, generation-request lifecycle, rights/provenance | **Complete** — 49 M3 tests; re-verified in suite | `CHANGELOG.md` [3.0.0]; `M3_REPORT.md`; suite run | None open |
| M4 | Media engineering & rendering: FFprobe inspection, timelines, audio mix, subtitles, FFmpeg render, render versioning, invalidation, previews | **Complete** — 51 M4 tests; suite reproduced 2026-12-14; **VS1 demo re-executed** producing a real playable animatic (1280×720@12fps, 60 s, H.264/AAC) with byte-identical previews | `M4_REPORT.md`; `scripts/demo_vs1_render.py`; `assets/vs1/README.md`; VERIFICATION_REPORT V-04/V-05 | A-01 corrected on the product branch and clean-install verified 2026-12-16 (fresh Python 3.12.16 venv, documented dependencies only, full suite passed, VS1 reproduced with byte-identical previews) |
| M5 | QA, editorial review, revision, approval (capability/reference implementation per YTP-D01) | **Capabilities integrated into M4 on branch `product/personal-studio-v1` (P3, 2026-12-17); archive itself still un-copied** | Recovered `M5_video_platform_source.zip` remains the capability reference (20/20 demo steps, 71/71 module-wise tests recorded in `M5_RECOVERY_NOTICE.md`). P3 implements the capability map: `migrations/0007_qa_editorial.sql`, `src/avp/qa/` (checks/engine/reviews/revisions/approvals), `src/avp/service/routes_m5.py`, Studio Review workspace, `tests/test_qa_editorial_m5.py` (12 tests over real FFmpeg renders) | Recovered M5 host, migrations and repositories deliberately NOT merged (YTP-D01). Notion projection out of scope (recovered adapter was a mock-backed stub). P4 (M6 distribution) is now implemented separately on the same branch |
| M6 | YouTube distribution | **Implemented on branch `product/personal-studio-v1` (P4, 2026-12-17, owner-authorized); live publishing requires operator-supplied OAuth credentials and is NOT yet verified against a real account** | `migrations/0008_distribution.sql` (additive: distribution_accounts / distribution_jobs / distribution_metadata_revisions / distribution_upload_attempts, append-only evidence + active-job uniqueness), `src/avp/distribution/` (adapter boundary, credential store, YouTube adapter over the official Data API v3 resumable protocol, lifecycle service), `src/avp/service/routes_m6.py`, Studio Distribution workspace, `tests/test_distribution_m6.py` (23 tests over real FFmpeg renders with a mocked platform adapter); full suite 247 passed (224 of those reproduced in the dev sandbox) | Google Cloud OAuth configuration is the operator's task (`docs/setup/YOUTUBE_CREDENTIALS.md`); no live upload has been executed — honesty boundary: mocked-platform tests only. Scheduling (publishAt flows through metadata), multi-account selection per upload and second platforms are future work |
| M7 | Reliability, cost management, analytics, expansion | **Not started** | No source, no records | — |

Product phases (`docs/product/PRODUCT_ROADMAP.md`, outside the M0–M7 map):
P0 direction approved. **P1 Studio shell is implemented on branch
`product/personal-studio-v1` (PR #3, draft) and was verified on
2026-12-16**: clean Python 3.12.16 install of the documented dependencies,
full suite passed at that point (207 tests), VS1 reproduced with
byte-identical previews, interactive browser smoke test covering creation,
filtering, detail navigation and error handling. Three defects found by
that verification (A-07, A-08, A-09 — see `docs/TECHNICAL_AUDIT.md`) are
fixed on the branch. **P2 connected M1–M4 workspace was implemented on the
same branch on 2026-12-16** (workspace tabs, creative library, lifecycle
actions, recovery flows, one read-only backend endpoint) and is covered by
service-boundary journey tests. **P3 M5 QA/editorial integration was
implemented on the same branch on 2026-12-17** under explicit owner
authorization: persistent QA reports and findings, per-scene AI-disclosure
assessment, provenance/allowance evidence, editorial reviews, revision
workflow and render-bound approval with invalidation and consumption-time
checksum verification, all inside the canonical M4 application (migration
0007 additive; no second database or host). The full suite passes at 228
tests including FFmpeg renders; the Studio Review workspace drives the
complete Render → QA → Inspect → Revise → Re-render → Reassess → Approve
lifecycle. **P4 (M6) YouTube distribution was implemented on the same
branch on 2026-12-17** under the owner-authorized P4 assignment: a
distribution lifecycle fully separate from the production workflow
(prepare → metadata revisions → preflight → operator confirmation →
explicit upload initiation → publication tracking), gated on exact approved
renders via the P3 consumption-time verification, an adapter boundary with
YouTube as the first implementation (official Data API v3, OAuth
youtube.upload scope, resumable uploads, processing-status tracking), a
local credential store outside the database (keyring with chmod-600 file
fallback), duplicate-publication prevention, retry/reconcile semantics for
interrupted and unknown-outcome uploads, and a manual export path that
works without any credentials. The full suite passes at 247 tests (23 new
P4 tests over real renders with a mocked platform adapter; no live
publishing has been executed). None of the phases is merged; all await
owner review on PR #3.

## Recorded completion dates (from evidence)

| Milestone | Evidence-based date | Note |
|---|---|---|
| M0 closure | 2026-11-29 (v2.2 final closure changelog timestamp inside the M0 v2.2 ZIP) | Controlling baseline established |
| M1 implementation | 2026-11-30 (file dates in M1 ZIP, 11:57–11:59 UTC offsets) | First implementation snapshot |
| M2 implementation | 2026-11-30 (M2 ZIP + `M2_REPORT.md` timestamps) | |
| M3 implementation | 2026-11-30 (M3 ZIP + `M3_REPORT.md`) | |
| M4 implementation + VS1 | 2026-11-30 (M4 ZIP + `M4_REPORT.md` + VS1 asset timestamps) | |
| M5 | 2026-12-06 (archive member timestamp) | Archive timestamp only; not asserted as independently verified completion date. Source and demo recovered later from Library |
| Repository establishment | 2026-12-14 | This repository; verification runs recorded in VERIFICATION_REPORT |

## Honesty notes

1. The M4 output is an **animatic**, not cinematic footage; all creative
   inputs are locally generated fixtures; rights are UNVERIFIED.
2. The 202/202 suite result is an establishment-sandbox reproduction
   (pinned versions, ffmpeg 7.1.5, Python 3.12.16) — a real reproduction,
   not merely a restatement of the M4 report.
3. M5 source has now been recovered. Its VS-1 demo was independently
   reproduced at 20/20 steps, and its 71 tests passed in module-wise runs.
   A single-process full-suite run did not complete in this environment;
   see `docs/source-record/M5_RECOVERY_NOTICE.md` for exact scope.
4. "Complete" for M1–M4 means the recorded exit criteria were met and the
   cumulative suite passes today; it does not assert production readiness,
   production IAM, verified media rights, or cloud-scale rendering.
