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

### Verification status
- JavaScript syntax and HTML selector consistency checks passed.
- Three P1 tests passed in a local M4 source snapshot with LangGraph import
  symbols stubbed and minimal fixture static assets: static serving/root
  redirect and the actual jobs/profile/state/history API contract. The actual
  branch JavaScript syntax and HTML selector consistency were checked
  separately. Full dependency and orchestration verification still awaits a
  complete environment. P1 is not marked complete.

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
