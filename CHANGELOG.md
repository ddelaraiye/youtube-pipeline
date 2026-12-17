# CHANGELOG

All notable changes to the AI Video Production System. This file documents
implementation milestones as delivered; no silent contract changes.

## [Unreleased] — Personal Studio productisation

### Added
- **P0 product direction contract:** owner-approved vision, architecture,
  principles, roadmap and agent guide under `docs/product/`. Personal Studio
  first; reusable platform architecture; SaaS infrastructure deferred.
- **P1 Studio shell (initial increment):** a responsive local web interface
  served by the canonical FastAPI application at `/studio/`, with overview,
  production list/search/filter, create-production form, production detail,
  event activity and system status. Browser actions use existing API routes;
  SQLite remains the only production-state authority.
- **Studio static asset packaging** and route smoke tests.

### Fixed
- **A-09 — cross-thread SQLite connections caused intermittent 500s on the
  Studio's parallel first-paint fetches.** `avp.db.connect` now passes
  `check_same_thread=False`; request-scoped connections legitimately cross
  FastAPI threadpool threads (dependency setup / endpoint / teardown).
  Connections remain per-request; WAL and `busy_timeout=5000` unchanged.
  Regression test added (`test_connection_is_usable_across_threads`).
- **A-08 — `tests/test_generation_requests.py` imported `tests.conftest`,
  which fails under the documented setup** (no `tests/__init__.py`; bare
  `pytest` does not put the repository root on `sys.path`). Aligned with the
  established sibling-import convention; no assertion changed.
- **A-07 — Studio detail page showed "Current stage" for archived
  productions.** The `ARCHIVED` state now renders the "Archived here" stage
  caption, matching "Failed here" / "Paused here" / "Stopped here".
  Regression test added (`test_studio_archived_productions_get_archived_caption`).
- **A-01 — Pillow test dependency declared** (reconciled from PR #1 without
  discarding the product branch's newer packaging configuration):
  `pillow==11.3.0` added to the pinned `requirements.txt` test dependencies
  and `Pillow>=11,<12` to the `dev` optional extra in `pyproject.toml`.
  Pillow remains a test/fixture dependency, not an application runtime
  dependency. The README setup block no longer instructs a manual Pillow
  install.

### Verification status
- **Full verification executed 2026-12-16 in a clean environment.** A fresh
  Python 3.12.16 venv installed only the documented dependencies
  (`pip install -r requirements.txt && pip install -e .`); the complete
  suite passed: **207 tests (59 M1 + 43 M2 + 49 M3 + 51 M4 + 4 Studio + 1
  cross-thread regression)**.
- **VS1 demonstration re-executed** on the branch: 60 s 1280×720@12fps
  H.264/AAC animatic, manifest validated, render COMPLETED, with both
  preview assets **byte-identical** to the committed checksums in
  `assets/vs1/SHA256SUMS.txt` (master render hash differs per accepted
  A-05 non-determinism).
- **Interactive browser smoke test passed** against a real local server:
  production creation (dialog → 201 → detail view), list filtering
  (all / in progress / needs attention / published / search), detail
  navigation (stage track, brief, activity), error handling (empty-title
  client validation, not-found empty state surfacing the server error,
  graceful degradation when the service is unreachable). Failed-production
  captions verified live; parallel first-paint burst clean after the A-09
  fix (100/100 requests 200).
- P1 is **not merged**; PR #3 remains draft pending owner review.

### P2 — connected M1–M4 production workspace (2026-12-16, same PR #3 branch)

#### Added
- **Production workspace tabs** in the Studio production detail:
  Overview · Content · Creative assets · Assembly · Review, all served from
  the canonical API (no browser-side state, no second database).
- **Content workspace (Plan):** full M2 idea intake in the new-production
  dialog (`POST /ideas` + `POST /ideas/{id}/jobs`), script generation /
  versioned manual edit / approval, scene breakdown display, manifest build
  + gated validation, and the embedded LangGraph content pipeline with
  its documented checkpoint before manifest build and explicit resume.
- **Creative-assets workspace (Create):** generation-request lifecycle
  (create → validate → execute / import / retry / cancel) on connected
  mock lanes and human-assisted import lanes; registered-asset grid with
  checksums, provenance and inline image/audio/video playback; production
  references; allowance visibility.
- **Assembly workspace (Assemble):** subtitle registration with the strict
  timing policy surfaced in the UI (measured/imported only), versioned
  timeline build with audio tracks and burn-in subtitles, render request
  + safe retry, render identity/checksum/command inspection, and FRAME /
  PREVIEW_VIDEO previews tied to the exact render id.
- **Review workspace (Review → Approve):** latest completed render playback
  with identity/sha256/size evidence, approve and request-revision actions
  recorded as state transitions with reasons, revision resumption into
  Create or Assemble, approval verification; QA-report layers (M5) and
  distribution (P4) explicitly marked as future.
- **Creative library view:** characters + versioned revisions, voice
  profiles, reference registration, rights records (CLEARED requires
  evidence; PROHIBITED blocks generation) and the provider-lane
  capability table.
- **Lifecycle state machine in the UI:** per-state next-action bar
  (Configure → Plan → Create → Assemble → Review → Approve), stopped-state
  semantics preserved ("Failed here" / "Paused here" / "Archived here"),
  paused-production resume to the recorded paused-from state, and
  operation-level safe retries for failed renders/generation requests
  that never discard completed upstream work.
- **`GET /assets/{asset_id}/file`** — read-only serving of registered
  asset bytes for inspection/playback over the SAME StorageBackend (no
  second media store); checksum authority remains `GET /assets/{id}/content`.
- **`tests/test_studio_workspace.py`** — 7 service-boundary tests walking
  the operator journey through the same HTTP endpoints the browser calls:
  idea intake linkage, content-pipeline checkpoint/resume, mock generation
  + manual import into one registry, timeline/subtitle/FFmpeg render/
  preview/review-approve/verify loop, paused-resume contract (including
  the 409 BYPASS_BLOCKED on an invalid resume target), asset-file 404,
  and the rights gate (PROHIBITED reference blocks a request with
  RIGHTS_PROHIBITED).

#### Verification status (P2)
- Full suite **216 passed** (202 baseline + 4 Studio shell + 1 cross-thread
  + 1 asset-file + 7 P2 workspace journey + 1 P2 marker test) in the same
  clean environment, including FFmpeg renders (requires ffmpeg 7.1.5).
- PR #3 stays **draft pending owner review**; M5 integration (P3) and M6
  distribution (P4) remain out of scope and authorization-gated.

### P3 — M5 QA, editorial review, revision & render-bound approval (2026-12-17, same PR #3 branch)

Implements the owner-authorized P3 assignment: the recovered M5 QA/review/
revision/approval capabilities integrated INTO the canonical M4 application
(YTP-D01; `docs/source-record/M5_RECOVERY_NOTICE.md` capability map). The
reconstructed M5 host, its migrations and its repositories are NOT merged.

#### Added
- **Migration `0007_qa_editorial.sql`** (additive, no existing table
  dropped or retyped): `qa_policies` (versioned thresholds, seeded
  `policy_default@1`), `qa_reports` (append-only evidence snapshots bound
  to render_id + render_identity + output_sha256, trigger-protected),
  `qa_findings` (forward-only resolution workflow), `editorial_reviews`
  (append-only, bound to the exact render), `revision_requests`
  (source-render → distinct resulting-render linkage), `render_approvals`
  (evidence columns trigger-immutable; lifecycle columns move forward).
- **QA engine (`src/avp/qa/`):** 19 automated checks over the ACTUAL render
  bytes via the existing M4 primitives (FFprobe, volumedetect, registry
  cross-checks) — file/video/audio/subtitle/production categories plus the
  M0 v2.2 additions the recovered archive lacked: per-scene AI-content
  DISCLOSURE assessment (content-conditional rule applied to operator
  declarations — the engine applies the rule, it does not detect AI
  content), PROVENANCE/watermark evidence recorded independently of any
  disclosure setting (watermark status recorded honestly as NOT_APPLIED),
  and an ALLOWANCE report built from the M1 allowance ledger/usage records.
  Every check carries its measurement evidence; checks that cannot be
  established honestly return UNASSESSED. Re-running QA appends a NEW
  immutable report and produces a fresh report checksum.
- **Findings workflow:** FAIL→BLOCKER, WARN→WARNING findings with evidence;
  resolution is forward-only (OPEN → ACKNOWLEDGED → RESOLVED, or WAIVED
  with a recorded justification — BLOCKER can never be waived); every
  change audited through the M1 event log.
- **Editorial reviews:** immutable records bound to the exact render +
  checksum with decision (APPROVE / REQUEST_REVISION / observation-only),
  reviewer, notes and per-aspect observations (M0 §13 human-review
  aspects), clearly separate from automated QA. REQUEST_REVISION creates
  the tracked revision and moves the job through the approved state
  machine.
- **Revision management:** OPEN → IN_PROGRESS → COMPLETED / CANCELLED;
  starting resumes the job into ASSET_PRODUCTION or RENDERING via
  `JobsRepo.transition` (completed upstream work preserved); completing
  requires a DISTINCT resulting render (different id AND identity —
  re-using the source render is refused) and links the resulting identity
  + checksum; the previous render, its file and history are never touched.
- **Render-bound approvals:** binds render_id + render_identity +
  output_sha256 + manifest/timeline version pins + the informing QA report
  and review + an outstanding-findings snapshot + approver + timestamp.
  Approval gates refuse: unresolved BLOCKER findings on that render, an
  unresolved revision against it, a FAILED latest QA report for it, an
  already-ACTIVE approval, and a job not in REVIEW_REQUIRED
  (`APPROVAL_BLOCKED` / `409`). **A new completed render invalidates prior
  ACTIVE approvals of the job at the RenderRegistry success boundary**
  (never on prepare or failure; a reused render identity keeps its
  approval target).
- **Consumption-time verification** (`POST /approvals/{id}/verify`):
  re-hashes the actual output bytes and compares them with the bound
  checksum and identity; a mismatch invalidates the approval with
  `CONSUMPTION_CHECKSUM_MISMATCH` and returns 422
  (`APPROVAL_VERIFICATION_FAILED`) — tamper rejection on the exact gate a
  future publisher would call.
- **M5 API routes (`src/avp/service/routes_m5.py` + `schemas_m5.py`)**:
  `POST/GET /jobs/{id}/qa-reports`, `GET /renders/{id}/qa-reports`,
  `GET /qa-reports/{id}` (+`/findings`), `GET /jobs|renders/{id}/findings`,
  `POST .../findings/{id}/resolution`, `POST/GET /jobs/{id}/reviews`,
  `GET /reviews/{id}`, `POST/GET /jobs/{id}/revisions`,
  `POST /revisions/{id}/start|link-artifacts|complete|cancel`,
  `POST/GET /jobs/{id}/approvals`, `GET /approvals/{id}`,
  `POST /approvals/{id}/verify`, and `GET /jobs/{id}/review-gate`
  (transparency: the exact blockers the gate would apply). Same error
  envelope and dependency conventions as M1–M4.
- **Studio Review workspace rewritten into the QA/editorial workspace:**
  render selector with playback + identity evidence, QA report summary
  with per-check outcomes, findings list with acknowledge/resolve/waive
  actions, per-scene disclosure declarations in the run-QA dialog,
  editorial review history + observations, revision tracking with
  start/complete/cancel, approval gate status (blockers listed verbatim),
  approve/verify actions and approval history with invalidation reasons.
  All placeholder "arrives with P3" notes removed; no decorative controls.
- **`tests/test_qa_editorial_m5.py`** — 12 tests walking the recovery
  notice's acceptance list (§6 items 1–8) against REAL FFmpeg renders over
  the same HTTP endpoints the Studio calls: exact binding + append-only
  immutability (trigger-enforced), evaluation of actual bytes (missing
  file → FAIL findings → restore → reassess), blocking-findings gate +
  forward-only resolution + waiver justification rules, review binding,
  revision lifecycle preserving the original render, automatic
  invalidation on a new render + refusal to transfer approvals, tamper
  rejection, verification success into APPROVAL_VERIFIED, the full
  Render → QA → Inspect → Revise → Re-render → Reassess → Approve journey
  with event-audit assertions, and Studio marker checks.
- Migration-pinned tests updated for 0007 (`test_migrations_db.py`,
  `test_api.py` health) — additive list extension only, no assertion
  weakened.

#### Verification status (P3)
- Full suite **228 passed** (216 prior + 12 P3) on the branch tip,
  including real FFmpeg renders; M1–M4 regression suite untouched and
  green.
- PR #3 stays **draft pending owner review**; M6 distribution (P4) remains
  out of scope and authorization-gated. Notion projection is NOT part of
  P3 (the recovered adapter was a mock-backed stub; no live Notion API is
  implied).

### P4 — YouTube distribution integration (2026-12-17, same PR #3 branch, owner-authorized)

Implements the owner-authorized P4 assignment: the first production-ready
distribution capability, taking a completed, reviewed and APPROVED render
through a controlled publishing workflow from the existing Studio. The
distribution lifecycle is fully separate from the production workflow; a
publishing failure never changes production job state. Built on the P1–P3
architecture — no second application, no second database, no redesign of
working subsystems.

#### Added
- **Migration `0008_distribution.sql`** (additive): `distribution_accounts`
  (public platform-account references; OAuth tokens NEVER stored here),
  `distribution_jobs` (one intended publication bound to render_id +
  render_identity + output_sha256 + approval_id; binding columns
  trigger-immutable; status lifecycle READY → CONFIRMED → UPLOADING →
  PROCESSING → COMPLETED plus FAILED/CANCELLED; partial unique index gives
  one live distribution per (render, platform)),
  `distribution_metadata_revisions` (append-only metadata history; a
  COMPLETED publication with the same metadata hash blocks an exact
  duplicate), `distribution_upload_attempts` (append-only attempt history:
  UPLOADING / INTERRUPTED / OUTCOME_UNKNOWN / COMPLETED / FAILED with
  resumable session URI + byte offsets; at most one in-flight or unresolved
  attempt per distribution).
- **Adapter boundary (`src/avp/distribution/base.py`):** a small
  DistributionAdapter contract (metadata validation, account status,
  preflight, start/resume/reconcile upload, publication status, thumbnail)
  with classified error codes and retry semantics (resume / fresh / manual
  / reconcile). Deliberately no registry or plugin framework — the
  extension seam is the adapter-factory callable; YouTube is the first
  implementation.
- **YouTube adapter (`src/avp/distribution/youtube.py`):** official YouTube
  Data API v3 over httpx — OAuth 2.0 for the `youtube.upload` scope
  (authorization URL + loopback callback route + refresh-token flow),
  resumable upload protocol (session initiation, chunked PUT with
  Content-Range, 308 Resume Incomplete handling, status queries via
  `bytes */N`, expired-session detection, completion resource parsing),
  publication tracking via `videos.list?part=status,processingDetails`
  (upload status and processing status stay DISTINCT facts — a completed
  upload is not a publicly accessible video), `thumbnails.set` support,
  and error classification (quota exceeded, rate limits, auth expiry,
  platform rejection, network interruption, unknown outcome).
- **Credential store (`src/avp/distribution/credentials.py`):** OAuth
  refresh/access tokens live OUTSIDE the database — OS keyring when the
  `keyring` package is importable, otherwise a chmod-600 file store with a
  logged fallback warning; the Google Cloud client-configuration file is
  referenced by `AVP_YOUTUBE_CLIENT_SECRETS_PATH` and read at use time.
  Never hardcoded, never logged (the M1 redaction filter applies), never
  persisted to SQLite (regression-tested).
- **Distribution service (`src/avp/distribution/service.py`):** the
  operator-controlled lifecycle — prepare (binds the exact approved render,
  re-verifies the approval checksum through the P3 gate, refuses missing
  approval, invalidated approval, checksum mismatch, unavailable output,
  invalid metadata and duplicates), metadata revisions (append-only,
  validated per platform, STALE preflight after edits), preflight
  (re-verification + platform checks, PASSED/BLOCKED snapshot on the job),
  confirm (explicit operator confirmation of the exact settings), initiate
  upload (separate explicit action; refuses unconfirmed settings, failed
  preflight, in-flight attempts and unconfigured platforms), background
  upload execution on a daemon thread with its own SQLite connection and
  persisted byte progress, retry with four distinct situations (never
  initiated / interrupted → resume the session / outcome unknown →
  reconcile first / completed → never duplicate), platform reconciliation
  (completed / partial / session-gone resolution), publication-status
  refresh (processing pending vs successfully processed vs rejected),
  cancellation before initiation only, thumbnail attachment (best-effort),
  manual export package + manual publication recording (upload status
  honestly UNVERIFIED), and account connect/disconnect. Every state change
  audited through the M1 event log.
- **Distribution API (`src/avp/service/routes_m6.py`, `schemas_m6.py`):**
  destinations, accounts/OAuth (start, complete, loopback callback,
  disconnect), per-render eligibility (no side effects), approved-renders
  listing, and the full distribution lifecycle endpoints — same error
  envelope and DI conventions as M1–M5; the adapter is injectable so tests
  substitute a mocked platform.
- **Studio Distribution workspace (`studio.js`/`studio.css`):** approved
  render selector, destination/account panel with OAuth connect,
  metadata editor (title/description/tags/category/privacy/made-for-kids/
  thumbnail) with revision history, preflight results with blockers listed
  verbatim, review-and-confirm dialog showing exactly what will be uploaded
  where and under which metadata, explicit upload initiation, live upload
  progress bar with auto-refresh, attempt history with per-attempt states,
  retry/reconcile/refresh actions per situation, publication history with
  video links, manual-mode package export and manual publication recording,
  and clear ineligibility explanations. All stale "arrives with P4"
  placeholder notes removed.
- **`tests/test_distribution_m6.py`** — 23 tests over REAL FFmpeg renders
  with a mocked platform adapter (no real YouTube account is touched):
  exact-binding eligibility, no-approval and invalidated-approval
  rejection, tampered-output rejection (and the production record staying
  intact), platform metadata limits (title 100 / description 5000 / tags
  500 / publishAt rules), append-only metadata revisions + confirm lock,
  active-duplicate and completed-duplicate idempotency, preflight/confirm/
  initiate gating, upload success with processing-then-completed tracking
  and event audit, platform rejection, interrupted upload resuming from
  the recorded offset, outcome-unknown reconciliation before any retry,
  session-gone fresh retry, quota failure requiring operator action, auth
  expiry marking the account, manual mode end-to-end, adapter contract +
  error classification, OAuth flow storing tokens outside the database,
  attempt immutability + in-flight uniqueness, Studio marker checks and
  the full Studio journey over the same HTTP endpoints.
- Migration-pinned tests updated for 0008 (`test_migrations_db.py`,
  `test_api.py` health) — additive list extension only, no assertion
  weakened.
- `requirements.txt`/`pyproject.toml`: `httpx` promoted to a runtime
  dependency (used by the live YouTube adapter); `keyring` documented as
  optional; `.env.example` documents the P4 variables.

#### Verification status (P4)
- Full suite **247 passed** (224 prior + 23 P4) on the branch tip,
  including real FFmpeg renders; M1–M4 + P2/P3 regression suite untouched
  and green.
- **No live publishing has been verified.** All platform interaction in
  tests uses a mocked adapter implementing the documented contract; the
  operator must complete the Google Cloud OAuth setup
  (`docs/setup/YOUTUBE_CREDENTIALS.md`) and explicitly initiate a
  private/unlisted test upload before any claim of live verification.
- PR #3 stays **draft pending owner review**. No second platform, no
  multi-tenancy, no billing, no second application host or database.


## [3.0.0] - M3 Characters & Creative Providers

Implemented per the owner's M3 authorization brief on top of M1 + M2
(no M1/M2 functionality rewritten; migrations additive only).

### Added
- **Migration 0005_creative_layer.sql** (additive): `voice_profiles`,
  `characters`, `character_versions` (UNIQUE(character_id, version)),
  `character_scene_associations`, `reference_assets`,
  `generation_requests`, `rights_records`. No existing table dropped or
  retyped.
- **Character Registry** (`avp.creative.characters`): persistent identity
  (name/description/narrative role/personality/backstory/status/ownership),
  versioned visual + voice identity, continuity rules, exact-version
  scene/shot associations. Freeze rule (DATA_MODEL §3.7): versions referenced
  by associations, manifests or generated assets become FROZEN; revisions
  are NEW rows and require a change_note.
- **Reference Asset Management** (`avp.creative.references`): every reference
  IS a registered M1 asset (checksum, source, license gate, supersession).
  Categories (CHARACTER_REFERENCE, CHARACTER_TURNAROUND, EXPRESSION_REFERENCE,
  CLOTHING_REFERENCE, ENVIRONMENT_REFERENCE, LOCATION_REFERENCE,
  VISUAL_STYLE_REFERENCE, VOICE_SAMPLE, OTHER); per-(category, association)
  versioning; originals + superseded references preserved.
- **Voice Profile Registry** (`avp.creative.voice`): provider-independent
  voice identities (NARRATION/CHARACTER) with accent/pace/range/delivery,
  provider preference as DATA only, cloning-consent guard (cloned profiles
  require a consent_record).
- **Provider capability declarations** (M3 §5): declarations now state
  input/output formats, reference-image and character-reference support,
  duration/resolution constraints, auth requirements, allowance
  characteristics, licensing status and availability. New lanes:
  `mock_visual` (connected mock), `mock_voice` (connected mock),
  `asset_import` (manual import lane), `kokoro_local` (declared,
  not connected), `hosted_voice` (declared, paid, not connected). The
  `flow` lane remains HUMAN-ASSISTED - no API adapter, no browser automation.
- **Generation-request lifecycle** (`avp.creative.generation`):
  REQUESTED → VALIDATING → READY → SUBMITTED → PROCESSING → COMPLETED plus
  FAILED / CANCELLED / REJECTED / IMPORT_REQUIRED / EXPIRED. Validation
  enforces declared capabilities + rights before execution; execution runs on
  the mock lane only, registers output assets with the DATA_MODEL §4 input
  fingerprint and full asset_dependencies provenance; retries reconcile
  (never blind): a prior SUCCEEDED operation record or a fingerprint-matching
  live asset is reused, so successful registrations are never duplicated.
  Execution attempts live in the approved `generation_jobs` table (one row
  per attempt, UNIQUE operation keys).
- **Rights & provenance** (`avp.creative.rights`): CLEARED /
  CONDITIONALLY_CLEARED / UNVERIFIED / PROHIBITED taxonomy tracked per
  subject; CLEARED requires evidence (source attribution, license ref,
  consent record or evidence refs); PROHIBITED blocks generation requests;
  mock/imported outputs default to UNVERIFIED.
- **Manifest integration**: registry-backed CHARACTER_VERSION references
  resolve to the exact version inside the immutable manifest document and
  freeze at build time; the validator rejects dangling character-version
  references (CHARACTER_VERSION_NOT_FOUND). Manifests never silently inherit
  later revisions - v2 enters only via explicit association and a new
  manifest version.
- **M3 API** (`service/routes_m3.py` + `schemas_m3.py`): characters,
  character versions (+ approve/freeze/revise), associations, references
  (multipart upload/approval/supersede), voice profiles, generation requests
  (create/validate/execute/retry/cancel/expire/import/attempts), rights.
  Same error envelope and dependency-injection conventions as M1/M2.
- **Tests**: 49 new tests (`test_characters.py`, `test_references.py`,
  `test_voice_profiles.py`, `test_providers_m3.py`,
  `test_generation_requests.py`, `test_rights_provenance.py`,
  `test_m3_api.py`, `test_m3_regression.py`) covering directive §12 items
  1-19. Suite: **151 passed** (102 M1/M2 + 49 M3).
- **Demonstration**: `scripts/demo_creative_pipeline.py` - the full VS-1
  creative workflow (13 steps) on mock lanes.

### Changed
- `test_health`, `test_fresh_db_applies_all_migrations`: migration list now
  includes `0005_creative_layer.sql` (deliberate, owner-visible).
- `test_provider_listing_shows_no_connected_live_lane`: connected set now
  includes the M3 mock/manual lanes; the intent (no connected LIVE lane)
  is unchanged and additionally asserted per lane.
- `GET /providers` response now carries the full M3 §5 capability fields.
- Package version 3.0.0; service description mentions the creative layer.

### Boundaries (unchanged)
No live provider calls; no accounts/keys; paid operations structurally
blocked (`paid_ops_enabled=false`); no deployment; no publishing; no
browser automation; SQLite remains the sole authoritative production store;
LangGraph checkpoints remain execution-progress-only.

## [2.0.0] - M2 Content Intelligence

- Migration 0004 (additive): ideas, shots, content_references,
  manifest_validations, structured scene columns, script provenance;
  five production profiles seeded (ACTION_CINEMATIC v3 = approved v2
  parameters + structured definition).
- Idea intake with required-field validation; production profiles
  (config-driven, versioned); script generation + versioning on the mock
  text lane; scene breakdown incl. format differences; per-shot route
  registry; versioned reproducible manifest builder + gated validator
  (invalid manifests can never become production-ready); content pipeline
  on embedded LangGraph with idempotent resume.
- 43 tests added; one deliberate contract change recorded: manifest
  validation became gated (M2 directive §H).

## [1.0.0] - M1 Production Infrastructure

- Migrations 0001-0003: core DATA_MODEL subset (channels, profiles, jobs,
  scripts, scenes, manifests, transitions, checkpoints, events,
  workflow_executions, operation_records), asset registry + dependencies,
  generation_jobs/usage_records/v_job_cost, allowance_ledger (v2.2).
- Job state machine (validated transitions, PAUSED_ALLOWANCE_EXHAUSTED
  resume), append-only events/transitions (structural triggers), operation
  keys, local StorageBackend, allowance pre-flight, structural paid guard,
  embedded LangGraph skeleton + recovery demo.
- FastAPI service with the consistent error envelope; 59 tests.