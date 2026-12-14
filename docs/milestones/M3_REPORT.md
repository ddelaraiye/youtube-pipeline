# M3 IMPLEMENTATION REPORT — CHARACTERS & CREATIVE PROVIDERS

**Project:** AI Video Production Platform
**Milestone:** M3 — Characters & Creative Providers
**Status:** Implemented, tested, demonstrated, packaged
**Prerequisites:** M1 production infrastructure + M2 content intelligence
(verified before implementation: 102 tests green on the delivered tree)
**Boundaries:** no live provider calls, no paid operations, no accounts or
keys, no cloud deployment, no publishing, no browser automation, no M4+
features

---

## 1. What was built (directive section by section)

| Directive section | Delivered component(s) | Where |
|---|---|---|
| §2 Character Registry | `CharacterRegistry` — persistent identity (unique `char_` ID, name, description, narrative role, personality, backstory, status, ownership/likeness metadata); versioned visual identity (appearance, body proportions, facial characteristics, hair/features, clothing/accessories, colour palette, visual style), voice identity (voice-profile reference, description, delivery, accent/language, speaking style) and character-specific continuity rules; **new revision = NEW row** (UNIQUE(character_id, version), change_note required); freeze rule (DATA_MODEL §3.7): versions referenced by a scene/shot association, a manifest build or a generated asset become FROZEN — previously approved versions are never silently altered; historical versions preserved byte-for-byte | `src/avp/creative/characters.py`, migration 0005 |
| §2 continuity — exact version usage | `character_scene_associations` records the exact character version used per scene/shot AND mirrors a `content_references` row (kind CHARACTER_VERSION) onto the M2 surface so manifests pin the exact version | same |
| §3 Reference Asset Management | `ReferenceManager` — every reference IS a registered M1 asset (sha256, source_type, license gate, storage, supersession) plus a `reference_assets` row adding: reference category (9 categories: CHARACTER_REFERENCE, CHARACTER_TURNAROUND, EXPRESSION_REFERENCE, CLOTHING_REFERENCE, ENVIRONMENT_REFERENCE, LOCATION_REFERENCE, VISUAL_STYLE_REFERENCE, VOICE_SAMPLE, OTHER), character/environment association, per-(category, association) version, rights pointer. Approval flows through the existing M1 asset approval state machine (imported references still require license metadata before VALIDATED). Supersession = new asset + new reference row (version+1), original preserved and linked. No second asset store exists | `src/avp/creative/references.py` |
| §4 Voice Profile Registry | `VoiceProfileRegistry` — reusable voice profiles independent of any provider: ID, name, intended role (NARRATION/CHARACTER), language, accent, characteristics, delivery instructions, pace, emotional range, provider preference + provider config as DATA ONLY (never a connection), rights/consent metadata. Cloning guard: a cloned profile without a documented `consent_record` is refused | `src/avp/creative/voice.py` |
| §5 Creative Provider Architecture | `ProviderDeclaration` extended with the directive §5 fields: input/output formats, reference-image support, character-reference support (only where verified), duration/resolution constraints, auth requirements, allowance characteristics, commercial-use/licensing status, availability. Lanes: connected mocks (`mock_visual` image/video with genuine reference/character support, `mock_voice` WAV synthesis), `asset_import` (manual import lane), `flow` (HUMAN-ASSISTED — no API adapter, no verified capability claims), `kokoro_local` + `hosted_voice` (DECLARED, not connected), plus the M1/M2 lanes. Capability validation refuses anything a declaration does not advertise | `src/avp/providers/registry.py`, `providers/mock_visual.py`, `providers/mock_voice.py`, `src/avp/creative/generation.py` (validation) |
| §6 Generation Request Management | `GenerationRequestRepo` + `GenerationService` — provider-independent lifecycle REQUESTED → VALIDATING → READY → SUBMITTED → PROCESSING → COMPLETED with FAILED/CANCELLED/REJECTED/IMPORT_REQUIRED/EXPIRED; every request captures generation ID, job, manifest version, scene/shot refs, character versions, reference asset IDs, provider+route, prompt+parameters, input dependencies, output asset IDs, timestamps, failure details, rights aggregation. Validation enforces declared capabilities + rights (PROHIBITED inputs reject). Execution runs on the connected mock lane only and registers the output asset in the SAME M1 registry with the DATA_MODEL §4 input fingerprint + `asset_dependencies` provenance rows. Retries are safe by construction: (1) a prior SUCCEEDED operation record is reconciled, not re-executed; (2) a fingerprint-matching live asset is reused. Execution attempts live in the approved `generation_jobs` table (one row per attempt, UNIQUE per-attempt operation keys) — complete generation history with no schema change | `src/avp/creative/generation.py` |
| §7 Rights and Provenance | `RightsRepo` — exactly the four directive statuses CLEARED / CONDITIONALLY_CLEARED / UNVERIFIED / PROHIBITED tracked per subject (asset, reference, character, character version, voice profile, provider, model); CLEARED requires supporting evidence (source attribution / license ref / consent record / evidence refs) and is never asserted by the system; CONDITIONALLY_CLEARED requires stated conditions; PROHIBITED requires an audit note and blocks generation requests; newest evaluation wins, full history preserved. Generated/imported outputs default to UNVERIFIED | `src/avp/creative/rights.py` |
| §8 Integration with M1/M2 | Single SQLite authority (all M3 tables in migration 0005 in the SAME production DB; checkpoint DB verified free of production tables); single asset registry (references and generated outputs register through `AssetsRepo`); manifests stay immutable and pin exact character versions (new revisions never inherited silently); operation-key idempotency + allowance ledger + append-only events reused unchanged; state-machine transitions still flow only through `JobsRepo.transition` | throughout |

## 2. Architectural constraints — how they were preserved

- **SQLite remains the sole authoritative production database.** Migration
  `0005_creative_layer.sql` is purely additive; no M1/M2 table or column was
  dropped or retyped. Test `test_single_authority_and_no_second_registry`
  proves the M3 tables live in the production DB and the checkpoint DB
  holds none of them.
- **LangGraph remains the embedded orchestration framework.** No new graph
  was required: asset production is request-driven and reconcilable through
  operation keys; the M2 content pipeline and M1 skeleton are untouched.
- **Existing M1 storage abstraction remains in use** — references, mock
  generation outputs and imported media all register through
  `AssetsRepo`/`StorageBackend`.
- **Provider abstraction is mandatory** — every generation request resolves
  through the capability registry; declared-but-unconnected lanes have no
  adapter to construct.
- **API error and logging conventions intact** — same envelope
  `{"error": {code, message, detail}}`, same 404/409/422 semantics,
  append-only events with redaction for all M3 operations
  (character_create, character_version_create/status/freeze,
  character_associate, reference_register/approval/supersede,
  voice_profile_create/archive, rights_assert,
  generation_request_create/transition, provider:* …).
- **Allowance and idempotency safeguards intact** — mock_visual (1
  flow_credit/call, DAY window) and mock_voice (1 api_request/call, DAY
  window) run the same pre-flight; the paid structural guard is re-proven
  under M3 (`test_paid_lane_still_structurally_blocked_under_m3`).
- **Migrations for every schema change; no rewrite of M1/M2.** Three
  existing tests were updated deliberately and visibly (migration list
  pins 0005; the connected-lane set enumerates the new mock/manual lanes —
  the no-connected-LIVE-lane intent is preserved and additionally asserted
  per lane). Documented in CHANGELOG and README §8.

## 3. Database and migration summary (0005, additive)

| Table | Purpose (key columns) |
|---|---|
| `voice_profiles` | DATA_MODEL §3.8 + directive §4: role, language, accent, characteristics, delivery, pace, range, `provider_preference` (data), `provider_config_json`, `rights_consent_json` |
| `characters` | identity: name, description, narrative_role, personality, backstory, status, `ownership_json` |
| `character_versions` | UNIQUE(character_id, version); `visual_identity_json`, `voice_profile_id` FK, `voice_identity_json`, `continuity_rules_json`, `approved_reference_ids_json` (snapshot), status DRAFT/APPROVED/FROZEN/ARCHIVED, `source_version_id` |
| `character_scene_associations` | exact-version usage: version FK, job FK, scene/shot FKs, role_in_scene |
| `reference_assets` | asset FK (the file lives in `assets`), category, character/version/environment association, version, `superseded_by` |
| `generation_requests` | directive §6 request record + `input_fingerprint`, `dependencies_json`, `output_asset_ids_json`, `state_history_json`, `failure_json`, per-request `operation_key` |
| `rights_records` | subject_type/subject_id, rights_status, `evidence_json`, conditions, evaluator, notes |

## 4. API summary (M3 additions — same error envelope)

| Area | Endpoints |
|---|---|
| Characters | `POST /characters` · `GET /characters` · `GET /characters/{id}` · `POST /characters/{id}/versions` · `POST /characters/{id}/revise` · `GET /characters/{id}/versions` · `GET /character-versions/{id}` · `POST /character-versions/{id}/status` · `POST /character-versions/{id}/associations` · `GET /jobs/{id}/character-associations` |
| References | `POST /references` (multipart) · `GET /references` (category/character/version/label/job filters) · `GET /references/{id}` · `POST …/approval` · `POST …/supersede` (multipart) |
| Voice | `POST /voice-profiles` · `GET /voice-profiles[?intended_role=]` · `GET /voice-profiles/{id}` · `POST …/archive` |
| Providers | `GET /providers` (now carries the full §5 capability fields) |
| Generation | `POST /jobs/{id}/generation-requests` · `GET /jobs/{id}/generation-requests` · `GET /generation-requests/{id}` · `GET …/attempts` · `POST …/validate` · `POST …/execute` · `POST …/retry` · `POST …/cancel` · `POST …/expire` · `POST …/import` (multipart) |
| Rights | `POST /rights` · `GET /rights[?subject_type=&subject_id=]` · `GET /rights/{id}` |

## 5. Test results

```
$ pytest
........................................................................   [ 95%]
.......                                                                    [100%]
151 passed in ~5s
```

- **102 M1/M2 tests — all passing** (three updated deliberately, see §2).
- **49 new M3 tests** across eight files, covering directive §12 items 1–19
  (mapping table in README §7): characters, versioning, freeze rule,
  references, voice profiles, provider declarations + capability
  validation, offline-deterministic-mocked adapters (socket-poisoned proof
  for mock_visual), request lifecycle, capability/rights rejections,
  import lane, retries without duplicates, lost-success reconciliation,
  fingerprint reuse, provenance chains, rights evidence rule, manifest
  version integrity, persistence/recovery across connections, and M1/M2
  regression guards.

## 6. VS-1 demonstration (13 steps, all mock lanes)

`python scripts/demo_creative_pipeline.py` runs the complete §9 workflow on
the initial cinematic action short (idea → validated manifest v1 first, then):

1. Character creation — **Kira Vale**, fictional recurring protagonist,
   persistent identity + ownership/likeness metadata (fully fictional).
2. Reference registration — character turnaround + expression sheet
   (asset-backed, sha256, versioned) **and an environment reference**
   (Dawn rooftop district) as the second reference demonstration.
3. Character version v1 — full visual identity + continuity rules +
   approved reference snapshot, approved.
4. Voice profile — **Storyteller A** (narration voice,
   `provider_preference=kokoro_local` as data only).
5. Assignment to M2 scenes/shots — exact-version associations → v1 FROZEN.
6. Provider capability validation — declarations printed; request
   validation enforced.
7. Generation request creation — bound to manifest v1, scene 0/shot 0,
   character v1 + both references.
8. Mock generation execution — mock_visual, deterministic bytes.
9. Output asset registration — same registry, input_fingerprint,
   asset_dependencies (ASSET + CHARACTER_VERSION kinds).
10. Rights & provenance — output UNVERIFIED by default; owner asserts
    CONDITIONALLY_CLEARED with conditions; evidence rule enforced.
11. Retry & recovery — attempt 1 fails (allowance drained) → retry
    succeeds with exactly ONE registration; simulated lost-success →
    reconcile returns the SAME asset.
12. Historical preservation — revision v2 (winter costume) created; v1
    stays FROZEN with its original identity; nothing switched silently.
13. Imported media — human-assisted `flow` lane → IMPORT_REQUIRED →
    `complete_import` registers the clip with license metadata.

## 7. Capability classification (required by directive §13)

**Implemented (real, exercised in this repo):**
Character registry with versioning/freeze/continuity; reference asset
management over the M1 registry; voice profile registry; provider
capability declarations + validation; generation-request lifecycle with
idempotent retries/recovery; rights taxonomy with the evidence rule;
provenance chains (asset_dependencies); M3 API; VS-1 demonstration.

**Mocked integrations (real code paths, deterministic fake I/O — no
network, no SDK, no accounts):**
`mock_text` (M2 script lane), `mock_visual` (image/video generation),
`mock_voice` (WAV synthesis). Mock outputs are metered through the
allowance ledger and are explicitly NOT commercially cleared.

**Verified external capabilities (none):** No external service was called,
created or verified in M3. The `flow` lane remains a human-assisted
workflow: no officially supported programmatic integration is verified, so
no API adapter exists and none is claimed; unofficial browser automation
does not exist anywhere in the codebase.

**Declared-but-not-connected (documented, cannot execute):**
`gemini_text`, `kokoro_local`, `hosted_voice` — constructing an adapter for
them raises `ProviderNotConnected` before any I/O; each carries honest
licensing/auth/availability metadata.

**Deferred to later milestones:** speech synthesis on a real local runtime
(M4 target, Kokoro RTF ≤ 1.0 owner validation), subtitle timing, visual
rendering, QA, review, publish.

## 8. Exact execution and verification instructions

```bash
cd m1
python3 -m venv .venv && . .venv/bin/activate   # Python 3.12+
pip install -r requirements.txt                 # langgraph==1.2.24 etc. (pinned)
pip install -e .                                # installs the src-layout package (one-time)
# (alternatively prefix every avp command with PYTHONPATH=src)

python -m avp.bootstrap                         # migrations 0001–0005 + storage + flow window
uvicorn avp.service.main:create_app --factory --port 8000   # → /health shows 5 migrations

pytest                                          # 151 passed (59 M1 + 43 M2 + 49 M3)
python scripts/demo_creative_pipeline.py        # M3 VS-1 demonstration (13 steps)
python scripts/demo_content_pipeline.py         # M2 demo (regression)
python scripts/demo_recovery.py                 # M1 demo (regression)
```

Offline proof (optional): the M3 mock adapters are exercised under
socket-poisoning in the test suite (`test_mock_visual_offline_deterministic_
and_metered`) — any network attempt fails the test.

## 9. Known limitations and deferred dependencies

1. **Everything creative-generation runs on mocks.** Swapping in a live
   adapter later is a registry change (declaration + adapter class), not a
   pipeline change — exactly the M2 text-lane precedent. Owner validation
   and explicit authorization are prerequisites for any live lane.
2. **Voice-profile consent metadata is descriptive.** The system refuses
   consent-less cloned profiles and keeps rights UNVERIFIED, but evaluating
   consent evidence remains a human/owner responsibility (rights_records).
3. **Freeze rule is one-way by design** (FROZEN → APPROVED refused); an
   incorrectly frozen version is superseded by a new version, not edited.
4. **Generation requests target asset production only** (image/video/
   speech/imports). Script generation remains the M2 flow; a
   `generate_script` request is refused with an actionable 422.
5. **IMPORT_REQUIRED completion currently accepts one file per request**
   (single output asset per request); multi-output requests are a natural
   M4+ extension once real providers return multi-asset responses.
6. **M0.5 owner-validation items remain owner-held** (T1–T7), unchanged.
7. **Allowed-but-unverified flows:** reference VOICE_SAMPLE registration is
   supported at the registry level, but no lane consumes voice samples yet
   (M4 voice synthesis will declare whether it accepts them).

## 10. Compliance confirmation

- [x] No live provider calls (Gemini/Flow/Kokoro/hosted voice or any
      external service) — mocked or declared-not-connected; offline proof
      by socket-poisoning tests
- [x] No paid API calls, no subscriptions, no account creation, no
      payment-card activation — `paid_ops_enabled=false` default, structural
      guard re-proven under M3
- [x] No cloud deployment, no publishing
- [x] No unofficial browser automation (no such route exists anywhere)
- [x] SQLite remains the sole authoritative production-state store; the
      LangGraph checkpoint DB holds only execution progress (test-proven)
- [x] No second asset registry: references and outputs register through the
      M1 `AssetsRepo`
- [x] Manifests immutable; exact character-version references; no silent
      inheritance of new revisions (test-proven)
- [x] Allowance + idempotency + state-machine safeguards preserved
- [x] No M4+ functionality implemented (no subtitle timing, rendering, QA,
      review or publish logic)
