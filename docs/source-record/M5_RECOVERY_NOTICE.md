# M5 SOURCE RECOVERY AND COMPATIBILITY NOTICE

**Status: Source recovered; capabilities integrated into canonical M4 on
branch `product/personal-studio-v1` (P3, 2026-12-17). This notice remains
the authoritative record of the recovery, the host incompatibility and the
capability map that guided the integration. The reconstructed M5 host,
its migrations and its repositories are still NOT merged and must not be.**

The M5 implementation archive has been located in the user's Library. It is
not part of this repository. The P3 integration implemented the §5
capability map natively on M4 contracts: see `migrations/0007_qa_editorial.sql`,
`src/avp/qa/`, `src/avp/service/routes_m5.py`, `src/avp/web/static/`
(Studio Review workspace) and `tests/test_qa_editorial_m5.py` (the §6
acceptance items proven against real M4 renders). The archive's recorded
demo/test numbers below remain what they were: evidence about the archive,
not about this application.

## 1. Recovered source

Archive chain in the Library:

`UNPACK.zip` → `UNPACK/Youtube-Pipeline.zip` →
`Youtube-Pipeline/M5_video_platform_source.zip`

- Recovered archive: `M5_video_platform_source.zip`
- SHA-256: `177aebb54321019cb2ec4dc67771f99af9b2cc47c177ae94f4d6a415a093e4e1`
- ZIP entries: 74
- Uncompressed contents: 331,962 bytes
- Contents: `app/` source, migrations 001/002, seven test modules,
  VS-1 demo and artifacts, API/architecture/decision docs, README and
  implementation report.
- Archive member timestamp: 2026-12-06 11:57:12.

The archive was found inside the Library's nested `UNPACK.zip` container,
outside the eight `ai-video-production-*.zip` project archives examined
during repository establishment. The earlier negative search was accurate
for those eight archives, but incomplete for the wider Library. The same
outer archive also contains the original `AI Video Production System.txt`
and `ChatGPT_YouTube-Pipeline-Recall_20261129-2341.md` records; both were
inspected and confirm M5 as QA/editorial review/approval and M6 as YouTube
distribution.

## 2. What the recovered implementation actually is

The recovered `REPORT.md` explicitly states that the M5 execution
environment did not contain the M1–M4 source tree. The implementer therefore
reconstructed a minimal host baseline so M5 could run against real media
files. It does **not** claim that this reconstructed host is the canonical
M1–M4 implementation.

M5 capabilities present in the archive:

- Automated media QA, policy profiles, immutable reports and findings.
- Human editorial reviews and immutable review history.
- Revision records linking review feedback to replacement renders.
- Render-bound approvals, automatic invalidation, consumption-time
  checksum verification and tamper rejection.
- Notion projection through a mock-backed, outage-tolerant adapter.

The archive also contains a demo-grade actor/role header model and a Notion
HTTP stub. Human editorial judgement in the demo is scripted operator input,
not automated quality judgement. M6 publishing is not implemented.

## 3. Independent reproduction

Environment used: Python 3.13.5, pytest 9.0.2, FFmpeg/ffprobe 7.1.5.

- **VS-1 demo:** independently executed; transcript reports 20/20 steps
  passed. It exercised real local renders, QA measurements, review/revision,
  approval invalidation, exact-render binding, checksum verification and
  tamper rejection. Notion remained mock-backed.
- **Tests:** all seven modules passed in module-wise runs, totalling 71/71:
  API 12, approval binding 16, Notion mock 4, QA engine 12,
  M1–M4 regression 9, reviews/revisions 8, subtitles 10.
- **Single-process suite:** attempts to run all 71 tests in one process did
  not complete within the available 90–300 second execution windows.
  No assertion failure was reported before timeout. Therefore this record
  claims module-wise reproduction, not a completed one-process full-suite
  run.

The original demo artifacts were preserved before re-execution. The fresh
demo output was generated in the inspection workspace and has not been
committed to this repository.

## 4. M4 compatibility finding — do not merge the reconstructed host

The M5 archive's migration set creates a 15-table reconstructed host.
Canonical M4 migrations 0001–0006 create 31 tables. Only four table names
overlap — `assets`, `events`, `manifests`, and `renders` — and all
four have different column contracts.

Examples:

- M5 render records use `id`, `file_path`, `checksum`, `duration_s`;
  M4 uses `render_id`, registered output assets, `output_sha256`,
  `output_duration_seconds`, `timeline_id` and `render_identity`.
- M5 manifests use `id`, `content_json` and `fingerprint`;
  M4 uses `manifest_id`, `content_uri`, `content_hash` and
  `validated`.
- M5 assets use `id`, `file_path`, `checksum` and `rights_state`;
  M4 uses `asset_id`, `storage_uri`, `sha256`, provenance fields and
  the canonical asset lifecycle.
- M5 events use `event_type`, `entity_id` and `payload_json`;
  M4 uses `operation`, `job_id`, `detail_json` and its established
  event contract.

Consequently, M5's `001_m1m4_core.sql`, reconstructed host repositories,
and local render engine must not be copied into M4. M5's QA, review,
revision and approval services are reference implementations. They must
be adapted to M4's existing `RenderRegistry`, `AssetsRepo`, jobs,
manifests, storage and event contracts. Any new schema must be an additive
M4 migration, designed against the canonical M4 tables.

## 5. Capability map for the canonical M4 application

| M5 capability/source | Canonical M4 integration point | Treatment |
|---|---|---|
| QA engine: `app/services/qa_engine.py` | M4 `RenderRegistry`, `AssetsRepo`, `TimelineRegistry`, `media/inspection.py`, `media/audio.py`, `media/subtitles.py` | Adapt checks to M4 render/asset records. Reuse FFprobe, audio and subtitle primitives; do not import M5's host media or render engine. |
| QA policies/reports/findings: `app/repos/qa.py` | New additive M4 schema and QA service/repository | Add policy versioning, immutable report snapshots, immutable finding evidence and forward-only finding resolution. |
| Editorial reviews/notes: `app/services/review_service.py`, `app/repos/reviews.py` | New review records bound to M4 `render_id`, `output_sha256` and `render_identity` | Preserve immutable history and exact-render binding. |
| Revision lifecycle: `app/services/revision_service.py`, `app/repos/revisions.py` | M4 `AssetsRepo`, `ManifestsRepo`, `TimelineRegistry`, `classify_invalidation()` | M5 revision records track work; M4 remains responsible for creating new asset/manifest/timeline/render versions. Never overwrite a completed render or source asset. |
| Approval lifecycle: `app/services/approval_service.py`, `app/repos/approvals.py` | M4 `RenderRegistry`, M4 event log and new approval records | Bind approval to render id + render identity + output checksum + manifest/timeline versions + QA report checksum. Re-hash the actual output file at consumption. |
| Idempotency/audit | M4 `Operations`, `operation_records`, `events`, `record_event()` | Reuse M4's operation keys and append-only event log; do not add M5's second idempotency/event store. |
| Job state | M4 `JobsRepo` and `statemachine.py` | Required states already exist: QA, REVIEW_REQUIRED, REVISION_REQUIRED, APPROVED and APPROVAL_VERIFIED. No parallel state machine or direct state writes. |
| API | M4 FastAPI service/router conventions | Add QA/review/revision/approval endpoints using the existing error envelope and dependency injection. M5's actor-header role model remains demo-grade, not production IAM. |
| Notion projection | M5 `app/services/notion_sync.py` | Keep as a non-authoritative projection boundary. The archived HTTP client is a stub; no live Notion API or credentials are implied. |

### M0 v2.2 requirements missing from the recovered M5 archive

The archive's QA engine has five technical categories and 34 checks, but a
source scan found no implementation of these controlling M0 v2.2 additions.
They must be included in the M4 integration rather than silently inherited
as "complete":

1. **Per-scene AI-content disclosure assessment**, applying the content-
   conditional rule (realistic synthetic content discloses; clearly
   unrealistic/stylised content generally does not; AI-generated music with
   a main focus is assessed separately).
2. **SynthID/provenance evidence**, recorded independently of the YouTube
   disclosure setting.
3. **Allowance-report check** in the QA report, using M4's existing
   allowance ledger/usage records rather than an M5-specific accounting
   store.

### Integration invariants

- A new render invalidates approvals only after a distinct render has
  successfully completed and been registered. M4's `RenderRegistry.execute()`
  is the central success boundary; do not invalidate on `prepare()` or a
  failed render.
- A reused render identity does not create a new approval target.
- Approval consumption must resolve the exact M4 output path through
  `RenderRegistry.output_path()`, recompute SHA-256 from file bytes, and
  compare it with the approval's bound checksum and render identity.
- QA reports and approvals are immutable evidence. Findings may only move
  forward through the approved resolution workflow.
- A revision is not complete merely because its status changed: the new
  versioned assets/manifest/timeline and resulting M4 render must exist and
  be linked to the revision.
- M4 SQLite remains the only authoritative production database. No second
  job, asset, manifest, render, event or idempotency authority is permitted.

## 6. M5→M4 product milestone acceptance

M5 integration is complete only when tests against a real M4 render prove:

1. Technical QA runs and stores an immutable report bound to the exact
   render identity and output checksum.
2. Findings preserve measurements/evidence; blocking findings prevent
   approval; accepted warnings require a recorded justification.
3. Human reviews and scoped notes bind to the exact render and checksum.
4. Revision records link review feedback to new M4 asset/manifest/timeline
   versions and a distinct resulting render; original records remain intact.
5. A new completed render invalidates prior approvals; approvals cannot
   transfer across render IDs, render identities or checksums.
6. A QA report from one render cannot approve another; unresolved blocking
   findings/revisions prevent approval.
7. Consumption-time checksum verification rejects tampered output bytes.
8. Idempotency, append-only audit history and M1–M4 regression tests remain
   green; Notion projection failure cannot break core operations.

Out of scope: M6 YouTube publishing, live Notion integration, production
OAuth/IAM, a new GUI, cloud rendering and paid provider services.

## 7. Current decision and next work

YTP-D01 remains in force: M4 is the only canonical application; M5
contributes capabilities, not a second host or database. M6 remains out of
scope.

The source-recovery prerequisite and capability map are complete. The owner
has authorized the M5→M4 integration **after P1 and P2** in
`docs/product/PRODUCT_ROADMAP.md`: first deliver the Studio shell, then expose
the existing M1–M4 production workflow through that Studio. Integration will
then proceed in a separate, controlled change set. No M5 code, migration,
runtime dependency or API has been merged into M4 during this recovery pass.
