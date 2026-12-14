# M2 IMPLEMENTATION REPORT — CONTENT INTELLIGENCE

**Project:** AI Video Production Platform
**Milestone:** M2 — Content Intelligence
**Status:** Implemented, tested, demonstrated
**Prerequisite:** M1 production infrastructure (previously approved and delivered)
**Boundaries:** no live provider calls, no paid operations, no cloud deployment, no publishing, no browser automation, no M3+ features

---

## 1. What was built (directive §2, section by section)

| Directive section | Delivered component(s) | Where |
|---|---|---|
| A. Idea intake | `IdeasRepo` — unique `idea_` IDs; title, description, intended audience, format (profile), target duration, language, creative direction; required-field validation with the missing fields named; out-of-range duration rejected against the profile's constraints; `production_jobs.idea_id` persists the idea ↔ job relationship | `src/avp/content/ideas.py`, migration 0004 |
| B. Production profiles | Five seed profiles (ACTION_CINEMATIC v3 = approved v2 parameters + structured definition; ANIMATED_EXPLAINER, FACELESS_NARRATED, EDUCATIONAL, DOCUMENTARY v1). Each definition declares narrative structure (weighted beats), scene composition (scene/shot counts, characters/dialogue/narration rules), duration constraints, visual/audio/subtitle requirements, QA requirements, default + allowed routes. Profiles are DB rows — configuration, not code; changes create new version rows and structure validation rejects malformed definitions | `src/avp/content/profiles.py`, migration 0004 seeds |
| C. Script generation + versioning | `ScriptGenerationService` (provider-abstracted; M2 lane = deterministic `mock_text` adapter) → structured script (title, premise, opening hook, narrative beats, scene-level content, dialogue/narration, ending, estimated duration) persisted as immutable versioned rows through the M1 `scripts` table + StorageBackend (sha256). Previous versions preserved; manual edit + resubmit creates a new version (`source=manual_edit`, change_note required); exactly one approved version per job; scripts carry `idea_id` provenance | `src/avp/content/scripts.py`, `src/avp/content/generation.py`, `src/avp/providers/mock_text.py`, `src/avp/content/mock_script.py` |
| D. Scene breakdown | `SceneBreakdownRepo.build_from_script` — approved script → scenes with scene ID/sequence, narrative purpose, description, characters, location/environment, visual direction, camera direction, dialogue/narration, audio requirements, estimated duration, required-asset descriptors; deterministic shot splitting per profile (`shots_per_scene`); shots sum exactly to scene durations. Formats differ: faceless/animated/educational breakdowns legitimately carry no characters or dialogue | `src/avp/content/breakdown.py` |
| E. Character & scene references | `content_references` table + repo: asset-backed references (`ref_mode='asset'`, resolved against the M1 asset registry, foreign-job and superseded assets rejected) and logical references (`ref_mode='logical'`) for CHARACTER / CHARACTER_VERSION / ENVIRONMENT / VISUAL_STYLE. **The Character Registry is NOT implemented (M3):** logical references define the integration surface without inventing character management; the deferred dependency is documented here and in code | `src/avp/content/breakdown.py`, migration 0004 |
| F. Per-shot production routes | Config-driven `RouteRegistry` (`route_definitions.json`): `flow_assisted` (VS-1 default, manual-assisted import lane), `provider_api` (provider_id + operation from route_config), `imported_media` (requires imported assets), `procedural` (requires a procedural spec), `deferred`. Assignments validated at write time against the route registry, provider capability declarations and the profile's `allowed_routes`. Assignment never implies connection or authorization; **no unofficial browser automation exists anywhere** | `src/avp/content/routes.py` |
| G. Production manifest | `ManifestBuilder` — versioned, immutable, machine-readable, self-contained manifest v1 connecting job, idea, profile (pinned version), script version (+ hash), scenes/shots, character/scene references, per-shot routes, required assets (resolved sha256/storage_uri), dependencies, render requirements; `reproducibility.inputs_hash` makes identical inputs byte-reproducible; stored via the M1 `ManifestsRepo` (version rows + sha256) | `src/avp/content/manifest.py` |
| H. Manifest validation | `ManifestValidator` — required fields, valid profile reference (+ job pin match), script relationship (exists / version / hash / approved), unique scene & shot IDs, duration consistency (shots→scene, scenes→totals, profile min/max, script divergence warning), required-asset resolution (missing/superseded/foreign), route validity (unknown route, not allowed by profile, undeclared provider/operation), dependency integrity (PROFILE + SCRIPT_VERSION present, referenced assets listed, no dangling refs), version consistency. Every finding is actionable: `{code, severity, object_type, object_id, field, message, fix}`. **The gate:** a manifest is marked `validated` only when validation passes AND no production blockers remain — an invalid manifest can never proceed as production-ready; outcomes are recorded in `manifest_validations` (immutable audit rows) | `src/avp/content/manifest.py` |

## 2. Architectural requirements — how M1 was preserved

- **SQLite remains the sole authoritative production store.** All M2 content (ideas, scripts, scenes, shots, references, validations) lives in the same production DB behind migrations; manifest/script content goes through the existing `StorageBackend`. The LangGraph checkpoint DB stays a separate file holding only execution progress — verified unchanged.
- **No duplicated repositories, no second state store.** M2 repos (`avp.content.*`) operate on the M1 tables and reuse `JobsRepo`/`AssetsRepo`/`ManifestsRepo` directly; job state changes flow only through `JobsRepo.transition` (validated against STATE_MACHINE §3, recorded with actor + reason: IDEA→RESEARCHING→SCRIPT_READY→PLANNING).
- **Provider abstraction kept.** New `providers/registry.py` declares capability lanes: `mock_free`, `mock_paid`, `mock_text` (connected — mock adapters only) and `flow`, `gemini_text` (DECLARED, **not connected** — constructing an adapter for them raises `ProviderNotConnected` before any I/O). The M1 structural paid guard is untouched and re-proven under M2.
- **Structured logging + execution history kept.** All M2 operations record append-only `events` with correlation (idea_create, script_version_create, script_approve, scene_breakdown, route_assign, reference_add, manifest_build, manifest_validate); the M2 LangGraph pipeline writes descriptive `workflow_executions` rows.
- **API contract consistency.** Same FastAPI app, same dependency-injection pattern, same error envelope `{"error": {code, message, detail}}`, same status-code semantics (404/409/422).
- **Migrations for every schema change.** Migration `0004_content_intelligence.sql` is purely additive (new tables + nullable/defaulted columns + seed rows); no M1 table or column was dropped or retyped.
- **Content intelligence is separate from media generation and rendering.** The content layer stops at a validated manifest; no generation, voice, render or publish functionality was built.

## 3. Database and migration summary (0004, additive)

| Change | Detail |
|---|---|
| New table `ideas` | unique `idea_id`, capture fields, status, timestamps |
| `production_jobs` | + `idea_id` (FK → ideas) |
| `scripts` | + `idea_id`, `source` (`generated`/`manual_edit`), `approved`, `approved_at` |
| `scenes` | + `breakdown_id`, `script_version_id`, `title`, `narrative_purpose`, `location`, `visual_direction`, `camera_direction`, `characters_json`, `audio_json`, `required_assets_json` |
| New table `shots` | per-scene shot units: sequence, description, `route_id`, `route_config_json`, `required_assets_json`, durations; UNIQUE(scene_id, sequence) |
| New table `content_references` | kind, mode (`asset`/`logical`), asset FK, character/character-version logical refs, scene/shot/breakdown scoping |
| New table `manifest_validations` | immutable validation outcomes per manifest version (passed, production_ready, errors, warnings) |
| Profile seeds | ACTION_CINEMATIC **v3** (v2 parameters + structured M2 fields), ANIMATED_EXPLAINER v1, FACELESS_NARRATED v1, EDUCATIONAL v1, DOCUMENTARY v1 |

## 4. API summary (M2 additions — same error envelope)

| Area | Endpoints |
|---|---|
| Ideas | `POST /ideas` · `GET /ideas` · `GET /ideas/{id}` · `POST /ideas/{id}/jobs` · `GET /jobs/{id}/idea` |
| Profiles | `GET /profiles` · `GET /profiles/{id}[?version=]` · `POST /profiles/{id}/versions` |
| Providers | `GET /providers` (capability declarations; connected = mock lanes only) |
| Scripts | `POST /jobs/{id}/scripts/generate` · `GET /jobs/{id}/scripts[/{script_id}][/content]` · `POST /jobs/{id}/scripts/{script_id}/manual-edit` · `POST /jobs/{id}/scripts/approve` |
| Breakdown | `POST /jobs/{id}/scene-breakdown` · `GET /jobs/{id}/scenes` · `GET /scenes/{id}` · `GET /shots/{id}` · `POST/GET /jobs/{id}/references` |
| Routes | `POST /shots/{id}/route` |
| Manifest | `POST /jobs/{id}/manifest/build` · `POST /jobs/{id}/manifests/{manifest_id}/validate` (gated) |
| Pipeline | `POST /jobs/{id}/content-pipeline` (`{"resume": true}`) |

One deliberate contract change (recorded, owner-visible): M1's unconditional `POST /jobs/{id}/manifests/{id}/validate` is now the M2 gated validator — the old behaviour could mark arbitrary content validated, which directive §H forbids. The corresponding M1 test was updated to assert the gate.

## 5. Test results

```
$ pytest
..........................................................   [100%]
102 passed in ~3s
```

- **59 M1 tests — unchanged in intent, all passing** (one updated to assert the new manifest-validation gate, documented above).
- **43 new M2 tests** across four files:
  - `tests/test_content_intelligence.py` (17) — ideas, profiles, script generation/versioning, breakdown, references, pipeline interrupt/resume + idempotency
  - `tests/test_manifest_validation.py` (13) — manifest build/reproducibility/validation checks, P3 route re-assignment, deferred/provider/imported-media gating
  - `test_routes_providers.py` (9) — capability registry, no live adapter constructible, offline socket-poisoned mock-text proof, paid structural gate under M2, route-vs-capability validation
  - `test_m2_api.py` (5) — full HTTP surface end-to-end
- **Demonstrations:** `python scripts/demo_content_pipeline.py` (idea → pipeline interrupt → resume → manifest v1 production-ready → P3 re-assignment → asset-untouched proof → deferred-shot gating) and the existing `python scripts/demo_recovery.py` (M1 recovery, still passing).

## 6. Startup / usage

```bash
cd m1
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python -m avp.bootstrap                        # migrations 0001–0004 + storage + allowance
uvicorn avp.service.main:create_app --factory --port 8000
pytest                                         # 102 tests
python scripts/demo_content_pipeline.py        # M2 end-to-end demo
```

All configuration stays `AVP_`-prefixed (`.env`, never committed); M2 requires no credentials and no network.

## 7. Known limitations and deferred dependencies

1. **Mock-only text lane.** `mock_text` is deterministic and offline; the `gemini_text` lane is declared-not-connected. First live Gemini text calls require owner validation **plus explicit owner authorization** (roadmap live-call rule) — M2 acceptance explicitly runs on mocks.
2. **Character Registry deferred (M3).** Character/character-version references are logical only; freeze/approval behaviour for characters does not exist yet and the manifest validator therefore treats them as descriptive references.
3. **Imported-media backing is scene-scoped.** One archival asset may back all shots of its scene; per-shot asset binding can be tightened at M3 when Route A import arrives.
4. **Script generation is profile-shaped templating, not creative AI.** It proves the full interface (provider → structured script → versioning → breakdown → manifest); swapping in a live adapter later is a registry change, not a pipeline change.
5. **Stale-manifest semantics.** Manifests are immutable; after a route re-assignment the newest validated manifest version is the authoritative plan (a `route_assign` event records this; no `superseded` flag was added to the approved manifests table).
6. **M0.5 owner-validation items remain owner-held** (T1–T7 out of scope for M2, unchanged from M0).

## 8. Compliance confirmation

- [x] No live provider calls (Gemini/Flow/Fish Audio or any external service) — mocked or declared-not-connected; offline proof by socket-poisoning tests
- [x] No paid API calls, no subscriptions — `paid_ops_enabled=false` default, structural guard re-proven
- [x] No cloud deployment, no publishing, no account creation
- [x] No unofficial browser automation (no such route exists in the registry)
- [x] No M3+ functionality implemented (character registry, voice, render, QA, review, publish all deferred)
- [x] SQLite remains the sole authoritative production-state store; LangGraph checkpoints remain execution-progress-only
