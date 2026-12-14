# AI Video Production System — M1 Infrastructure + M2 Content Intelligence + M3 Creative Production

**Status:** M1 implemented per the owner's M1 authorization (M0 approval);
M2 Content Intelligence implemented per the owner's M2 directive on top of
it; M3 Characters & Creative Providers implemented per the owner's M3
directive on top of both.
**Boundaries honoured:** no live provider calls (Gemini/Flow/Kokoro/hosted
voice stay mocked or declared-but-unconnected), no accounts or API keys, no
paid operations or subscriptions, no deployments, no publishing, no browser
automation, no M4–M7 features. `paid_ops_enabled=false` by default; paid
operations remain **structurally blocked**.

**Approved sources implemented (no new architecture):** DATA_MODEL v1.0
(§3 field lists incl. §3.7 characters/versions and §3.8 voice_profiles, §6
operation keys, §7 checkpoints, §4 input fingerprint), STATE_MACHINE v1.0
(§2 states, §3 transitions, §4 failure semantics, §5 recovery),
PROVIDER_CONTRACTS (capability declarations, usage/cost metadata, mock
determinism), IMPLEMENTATION_ROADMAP v2.2 (incl. `allowance_ledger` and
`PAUSED_ALLOWANCE_EXHAUSTED`), D-ADD-7 orchestration boundary (SQLite
authoritative; LangGraph checkpoints = execution progress only).

---

## 1. Quick start

```bash
cd m1
python3 -m venv .venv && . .venv/bin/activate   # Python 3.12+ (matches production host)
pip install -r requirements.txt                 # pinned, verified versions
cp .env.example .env                            # optional; defaults are safe

python -m avp.bootstrap                         # initialize DB + storage + default allowance
# (src layout: if `python -m avp.bootstrap` reports ModuleNotFoundError,
#  either run `pip install -e .` once or prefix commands with PYTHONPATH=src)
uvicorn avp.service.main:create_app --factory --port 8000
# → http://127.0.0.1:8000/health

pytest                                          # 151 tests (59 M1 + 43 M2 + 49 M3)
python scripts/demo_recovery.py                 # M1: simulated-interruption recovery demo
python scripts/demo_content_pipeline.py         # M2: idea → validated manifest + P3 demo
python scripts/demo_creative_pipeline.py        # M3: VS-1 creative workflow (13 steps)
```

M2 content flow (HTTP equivalent shown in the report):

```bash
POST /ideas                                      # idea intake (validated)
POST /ideas/{id}/jobs                            # production job from the idea
POST /jobs/{id}/transitions  {"to_state":"RESEARCHING"}
POST /jobs/{id}/scripts/generate                 # mock text provider (structured script)
POST /jobs/{id}/scripts/approve                  # gate before breakdown
POST /jobs/{id}/scene-breakdown                  # scenes + shots + references
POST /shots/{id}/route                           # per-shot production route
POST /jobs/{id}/manifest/build                   # versioned manifest v1 + gated validation
POST /jobs/{id}/content-pipeline                 # or run the whole stage on LangGraph
```

M3 creative flow (added on top of a validated manifest):

```bash
POST /characters                                 # persistent character identity
POST /references                                 # multipart upload -> registered ASSET + reference row
POST /characters/{id}/versions                   # visual/voice identity + approved refs (DRAFT)
POST /character-versions/{id}/status             # approve (references must be APPROVED/VALIDATED)
POST /voice-profiles                             # narration or character voice (provider-independent)
POST /character-versions/{id}/associations       # exact-version scene/shot usage (freezes the version)
POST /jobs/{id}/generation-requests              # request bound to manifest version
POST /generation-requests/{id}/validate          # capability + rights validation
POST /generation-requests/{id}/execute           # mock lane; registers output asset + provenance
POST /generation-requests/{id}/retry             # FAILED -> READY -> execute (reconcile, never blind)
POST /generation-requests/{id}/import            # IMPORT_REQUIRED -> registered imported media
POST /rights                                     # CLEARED/CONDITIONALLY_CLEARED/UNVERIFIED/PROHIBITED (+evidence)
```

Configuration (all `AVP_`-prefixed, `.env` supported, never committed):
`AVP_DB_PATH` (production SQLite), `AVP_CHECKPOINT_DB_PATH` (LangGraph
checkpoints — deliberately a separate file), `AVP_STORAGE_ROOT`,
`AVP_LOG_LEVEL/LOG_FILE`, `AVP_PAID_OPS_ENABLED` (false),
`AVP_DEFAULT_ALLOWANCE_UNITS` (50/day `flow_credits`, E1).

Secret conventions: M1 requires **no** credentials; when M2+ introduce them
they arrive as host-side `AVP_` env vars only. Anything logged or persisted
through the event/log pipeline passes a redaction filter (`api_key`,
`token`, `secret`, `password`, `authorization`, `credential` →
`***REDACTED***`).

## 2. Layout

```
m1/
├── migrations/            0001 core (jobs/transitions/checkpoints/events/manifests…
│                          + seeds), 0002 assets, 0003 generation/usage/allowance_ledger,
│                          0004 content intelligence (ideas/shots/references/validations
│                          + 5 production profiles), 0005 creative layer (characters/
│                          character_versions/voice_profiles/reference_assets/
│                          generation_requests/rights_records/associations)
├── src/avp/
│   ├── config.py          settings + validation; paid_ops_enabled default false
│   ├── db.py              WAL connections, FKs ON, transactional migration runner
│   ├── statemachine.py    approved states/transitions + PAUSED_ALLOWANCE_EXHAUSTED
│   ├── events.py          append-only events (DB triggers enforce no UPDATE/DELETE)
│   ├── operations.py      operation-key mechanics: register/skip/reconcile (§6)
│   ├── ledger.py          allowance_ledger + pre-flight refusal (v2.2 extension)
│   ├── storage.py         local StorageBackend, job-scoped tree, no overwrite
│   ├── repos.py           jobs / transitions / checkpoints / manifests / assets
│   ├── providers/         adapter base with STRUCTURAL paid guard; capability
│   │                      registry (mock + manual lanes connected; live lanes
│   │                      declared-not-connected); mock text/visual/voice providers
│   ├── content/           M2: profiles (config-driven) · ideas · scripts (versioning)
│   │                      · breakdown (scenes/shots/references) · routes (per-shot
│   │                      registry) · manifest (builder + validator) · generation service
│   ├── creative/          M3: characters (registry + versions + freeze) · references
│   │                      (asset-backed) · voice profiles · provider capability
│   │                      validation · generation-request lifecycle · rights/provenance
│   ├── orchestration/     M1 skeleton graph + M2 content pipeline (separate
│   │                      checkpoint DB; interrupt/resume; idempotent nodes)
│   ├── service/           FastAPI factory + M1 routes + M2 routes + M3 routes
│   └── bootstrap.py       idempotent init (migrations + layout + `flow` window)
├── scripts/demo_recovery.py · demo_content_pipeline.py · demo_creative_pipeline.py
└── tests/                 151 tests (59 M1 + 43 M2 + 49 M3)
```

## 3. Database (SQLite, WAL, migrations only)

M1 implements the DATA_MODEL §8 core subset **plus the v2.2 additions**:
`channels`, `production_profiles` (composite PK `profile_id+version`),
`production_jobs`, `scripts`, `scenes`, `manifests`, `state_transitions`
*(append-only triggers)*, `checkpoints`, `events` *(append-only triggers)*,
`workflow_executions`, `operation_records` (§6 mechanics, generic form),
`assets`, `asset_dependencies`, `generation_jobs`, `usage_records` (+
`v_job_cost` view), **`allowance_ledger`** (ZCIP §4). Seeds: one channel,
the approved `ACTION_CINEMATIC` 720p v2 profile, and the default `flow`
50-credit DAY window.

M2 added **migration 0004** (additive only): `ideas` (+
`production_jobs.idea_id`), script provenance columns, structured scene
columns, `shots` (per-scene shot units carrying routes), `content_references`
(asset-backed or logical references), `manifest_validations`. Seeds the five
M2 production profiles.

M3 adds **migration 0005** (additive only): `voice_profiles` (DATA_MODEL
§3.8 + directive §4 fields), `characters` + `character_versions`
(DATA_MODEL §3.7: new revision = NEW row; referenced versions freeze),
`character_scene_associations` (exact-version usage), `reference_assets`
(reference semantics ON TOP of the M1 assets table - never a second asset
store), `generation_requests` (directive §6 lifecycle; execution attempts
remain in the approved `generation_jobs`), `rights_records` (directive §7
taxonomy + evidence ledger). Deferred to later milestones (documented, not
silently dropped): `renders`, `qa_reports`, `reviews`, `publications`
(M4–M6).

## 4. State machine

Approved §3 table implemented exactly, every accepted transition recorded in
`state_transitions` + events; invalid ones rejected with a `BYPASS_BLOCKED`
event and HTTP 409 `INVALID_TRANSITION`. Failure recording
(`POST /jobs/{id}/failures`) never changes job state (§4). v2.2 addition:
any active state → `PAUSED_ALLOWANCE_EXHAUSTED` (reason required); resume
returns to the **paused-from state derived from the transition history** —
no schema change needed.

M3 adds a second, smaller lifecycle for generation requests (directive §6):
REQUESTED → VALIDATING → READY → SUBMITTED → PROCESSING → COMPLETED, plus
FAILED / CANCELLED / REJECTED / IMPORT_REQUIRED / EXPIRED. Invalid request
transitions are rejected with BYPASS_BLOCKED events; FAILED → READY is the
explicit retry path. This lifecycle tracks requests, not jobs: job state
changes still flow exclusively through `JobsRepo.transition`.

## 5. API summary (consistent envelope `{"error": {code, message, detail}}`)

| Area | Endpoints |
|---|---|
| Health | `GET /health` (status, WAL, migration versions, `paid_ops_enabled`) |
| Jobs | `POST/GET /jobs`, `GET /jobs/{id}`, `POST /jobs/{id}/transitions`, `GET /jobs/{id}/transitions`, `GET /jobs/{id}/events`, `POST /jobs/{id}/failures`, `POST /jobs/{id}/checkpoints`, `GET /jobs/{id}/resume` |
| Manifests | `POST/GET /jobs/{id}/manifests`, `GET …/{manifest_id}`, `GET …/content`, `POST …/validate` (M2-gated) |
| Assets | `POST /jobs/{id}/assets` (multipart), `GET /assets/{id}`, `GET …/content` (checksum proof), `POST …/approval`, `POST …/supersede`, `POST …/dependencies`, `GET /jobs/{id}/assets` |
| Allowance | `GET /allowance/status`, `POST /allowance/windows`, `POST /allowance/consume` (409 `ALLOWANCE_EXHAUSTED` on refusal) |
| Operations | `POST /operations/run` (idempotent demo op), `GET /operations/{key}` |
| Mock providers | `POST /providers/mock_free/execute`, `POST /providers/mock_paid/execute` (403 `PAID_OPS_DISABLED` — structural) |
| **M2 Ideas** | `POST/GET /ideas`, `GET /ideas/{id}`, `POST /ideas/{id}/jobs`, `GET /jobs/{id}/idea` |
| **M2 Profiles** | `GET /profiles`, `GET /profiles/{id}[?version=]`, `POST /profiles/{id}/versions` |
| **M2 Providers** | `GET /providers` (capability declarations incl. full M3 §5 fields) |
| **M2 Scripts** | `POST /jobs/{id}/scripts/generate`, `GET /jobs/{id}/scripts[/{script_id}][/content]`, `POST …/{script_id}/manual-edit`, `POST /jobs/{id}/scripts/approve` |
| **M2 Breakdown** | `POST /jobs/{id}/scene-breakdown`, `GET /jobs/{id}/scenes`, `GET /scenes/{id}`, `GET /shots/{id}`, `POST/GET /jobs/{id}/references` |
| **M2 Routes** | `POST /shots/{id}/route` |
| **M2 Manifest** | `POST /jobs/{id}/manifest/build`, `POST /jobs/{id}/manifests/{manifest_id}/validate` |
| **M2 Pipeline** | `POST /jobs/{id}/content-pipeline` (`{"resume": true}`) |
| **M3 Characters** | `POST/GET /characters`, `GET /characters/{id}`, `POST /characters/{id}/versions`, `POST /characters/{id}/revise`, `GET /characters/{id}/versions`, `GET /character-versions/{id}`, `POST /character-versions/{id}/status`, `POST /character-versions/{id}/associations`, `GET /jobs/{id}/character-associations` |
| **M3 References** | `POST /references` (multipart), `GET /references` (filters), `GET /references/{id}`, `POST …/approval`, `POST …/supersede` (multipart) |
| **M3 Voice** | `POST/GET /voice-profiles`, `GET /voice-profiles/{id}`, `POST …/archive` |
| **M3 Generation** | `POST /jobs/{id}/generation-requests`, `GET /jobs/{id}/generation-requests`, `GET /generation-requests/{id}`, `GET …/attempts`, `POST …/validate`, `POST …/execute`, `POST …/retry`, `POST …/cancel`, `POST …/expire`, `POST …/import` (multipart) |
| **M3 Rights** | `POST /rights`, `GET /rights`, `GET /rights/{id}` |

## 6. Orchestration boundary (D-ADD-7)

Embedded LangGraph skeleton (`orchestration/graph.py`): intake → research →
script → plan, interrupting before `plan` to demonstrate checkpoint/resume.
Nodes mutate production state **only** through `repos` (SQLite); workflow
status rows are descriptive. LangGraph checkpoints live in the **separate**
`AVP_CHECKPOINT_DB_PATH` file; tests prove it holds only LangGraph tables.
n8n is not introduced.

M2 adds the **content pipeline** (`orchestration/content_graph.py`):
intake → generate_script → approve_script → breakdown → build_manifest,
with idempotent nodes via operation keys.

M3 keeps the same boundary unchanged: creative operations run through the
service/repos layer; no new workflow graph was needed (asset production is
request-driven, one request per shot/asset, reconcilable via operation keys
and the DATA_MODEL §4 fingerprint).

## 7. Acceptance-criteria mapping (all covered by tests)

M1 and M2 mappings are unchanged (see M2_REPORT.md §7); the M3 directive §12
items map as follows:

| Directive §12 item | Evidence |
|---|---|
| 1. Character creation and retrieval | `test_characters.py::test_character_creation_and_retrieval`, API test |
| 2. Character versioning | `test_character_versioning_creates_new_rows_not_edits` |
| 3. Reference registration | `test_references.py` suite (asset-backed, checksummed, versioned) |
| 4. Reference approval and supersession | `test_imported_reference_requires_license_before_validated`, `test_supersession_preserves_originals` |
| 5. Voice profile creation | `test_voice_profiles.py` suite |
| 6. Scene and shot associations | `test_freeze_rule_association_and_manifest_usage`, associations API test |
| 7. Provider registration | `test_providers_m3.py::test_provider_declarations_carry_m3_capability_fields` |
| 8. Provider capability validation | `test_no_live_adapter_constructible_including_new_declared_lanes`, request-validation tests (UNDECLARED / NOT_CONNECTED / capability mismatch / constraints) |
| 9. Generation request lifecycle | `test_request_lifecycle_happy_path`, `test_cancel_and_expire`, invalid-transition rejection |
| 10. Mock provider execution | `test_mock_visual_offline_deterministic_and_metered`, `test_mock_voice_produces_valid_wav_deterministically`, lifecycle tests |
| 11. Asset registration and provenance | `test_generation_output_provenance_chain` (asset_dependencies: ASSET + CHARACTER_VERSION kinds) |
| 12. Rights metadata | `test_rights_taxonomy_exact_and_evidence_rule`, `test_aggregation_rules`, PROHIBITED blocks requests |
| 13. Idempotent retries | `test_retry_after_failure_registers_no_duplicates`, `test_same_inputs_reuse_the_same_asset` (DATA_MODEL §4) |
| 14. Failed generation recovery | `test_lost_success_reconciles_without_duplicates`, cross-connection recovery test |
| 15. Manifest version integrity | `test_manifest_pins_exact_character_version`, `test_manifest_validator_rejects_dangling_character_version` |
| 16. Historical character-version preservation | `test_historical_versions_preserved_across_freeze_and_revision`, manifest pin test |
| 17. API integration | `test_m3_api.py` (full HTTP surface + error envelopes) |
| 18. Persistence and recovery | `test_persistence_and_recovery_across_connections` |
| 19. Existing M1/M2 regression | full suite green: **151 passed**; paid lane + single-authority guards re-proven in `test_m3_regression.py` |

## 8. Implementation decisions and recorded deviations

M1/M2 decisions (1-13) are unchanged - see M2_REPORT.md §8. M3 additions:

14. **Request lifecycle vs DATA_MODEL §3.11 statuses.** The approved
    `generation_jobs.status` enum (PENDING/SUBMITTED/RUNNING/SUCCEEDED/…)
    tracks execution attempts; the directive's request lifecycle lives on
    the new `generation_requests` table. Attempts write one
    `generation_jobs` row each with a per-attempt UNIQUE operation key -
    complete history + idempotency via the approved mechanics, no schema
    change to `generation_jobs`.
15. **Reconciliation transitions.** SUBMITTED/PROCESSING → COMPLETED are
    approved only as *reconciliation* transitions (the work already
    succeeded; the completion write was lost). Blind re-execution is
    prevented by the succeeded-op-record guard and the DATA_MODEL §4
    fingerprint-reuse guard.
16. **Rights authority.** `rights_records` is the single rights authority
    (newest record per subject wins; default UNVERIFIED). No materialized
    rights columns on other tables. `assets.license_metadata` keeps its
    approved M1 meaning (import gate). CLEARED requires evidence; the
    system never asserts CLEARED by itself.
17. **Freeze rule scope.** A character version freezes when (a) associated
    with a scene/shot, (b) referenced by a manifest build, or (c) used by a
    generated asset (DATA_MODEL §3.7). A revision alone never switches an
    existing production - the job keeps referencing the exact version it
    associated, and new versions enter only via explicit association +
    manifest rebuild.
18. **Version numbering for references** is per (category, association
    scope); supersession increments within the same scope. Originals are
    never overwritten (the M1 assets rules apply unchanged underneath).
19. **Script generation is NOT a generation-request operation** - requests
    cover asset production (image/video/speech/imports). Script work stays
    on the M2 flow (ScriptsRepo + mock_text lane), so the M2 contract is
    untouched; `generate_script` requests are refused at creation with an
    actionable 422.
20. **Deliberate test updates (owner-visible, same practice as M2):** the
    health/migration-list tests pin migration 0005, and the
    no-connected-live-lane test enumerates the new mock/manual lanes while
    additionally asserting each connected lane is mock or manual.

## 9. Verified environment

Python 3.12.16; SQLite 3.53.1 (WAL verified at runtime); fastapi 0.128.0,
pydantic 2.12.5, pydantic-settings 2.13.1, uvicorn 0.44.0, langgraph 1.2.24,
langgraph-checkpoint-sqlite 3.1.3, python-multipart 0.0.24, pytest 9.0.2,
httpx 0.28.1. No new dependencies were added for M3. Compatible with the
measured production host (ENVIRONMENT_ASSESSMENT; no Docker, no Node).
