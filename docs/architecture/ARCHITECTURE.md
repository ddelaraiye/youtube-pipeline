# ARCHITECTURE

**Status:** M0 deliverable, submitted for owner review.
**Source of truth:** Implementation Blueprint v1.0 (owner-approved) + owner production-first instruction (2026-11-29). Where this document tightens the blueprint, the tightening is listed in §14 and requires owner approval.

---

## 1. Purpose and scope

This document defines the system architecture for the AI Video Production System and is the reference for milestones M1–M7. It exists to answer one question first: **what is the minimum set of infrastructure needed to produce, review and publish the first 30–60 second AI-stylised action short?** Everything else is deferred until real production evidence justifies it.

The architecture is deliberately conservative:

- One host, one operator, one channel, one production profile for the vertical slice.
- Boring, replaceable components (SQLite, local filesystem, FFmpeg, n8n, Notion).
- All creativity outsourced to replaceable providers behind adapters.
- All state owned by a durable application database, never by workflow tools or the editorial UI.

---

## 2. Production-first principles (binding)

The owner's instruction of 29 November 2026 is adopted as the nine binding principles below. Any implementation decision that conflicts with them is a defect.

| # | Principle | Practical rule |
|---|---|---|
| P1 | Vertical slice first | Every milestone must demonstrably move one real video closer to published. A milestone that produces no forward progress on the vertical slice is rejected by default. |
| P2 | Minimum viable infrastructure | For every capability, implement the simplest version that survives real production. Expansion requires evidence, not speculation. |
| P3 | Dependency-scoped regeneration | A revision to any input (script line, subtitle, character version, profile) invalidates only the assets that depend on it. Unaffected assets are reused byte-for-byte. |
| P4 | Character continuity is first-class data | Characters, versions, reference images and voice profiles are durable registry records bound into manifests by immutable version IDs. |
| P5 | Provider isolation | Provider names, SDKs and payload formats exist only inside adapters. Domain logic sees capabilities and normalized results. Swapping a provider is a configuration change plus adapter work, never a refactor. |
| P6 | Total observability | Every generation, processing step, render, state transition, publication and failure is recorded and traceable to a production job ID. |
| P7 | Cost awareness | Every paid API call is metered into usage records attributed to a generation job, an asset and a production job. Paid calls without a pre-flight estimate and within-budget check are forbidden. Automated tests never make paid calls. |
| P8 | Graceful recovery | Every stage writes a durable checkpoint. An interrupted workflow resumes from the last valid checkpoint. A failure never destroys completed work. |
| P9 | Two-tier quality | Automated QA verifies technical integrity; human review judges creative quality; approval binds to the exact render checksum. Nothing publishes without it. |

---

## 3. Logical architecture

```text
                NOTION CONTROL DESK
          ideas / scripts / review / approval
                        |
                        v
                 n8n ORCHESTRATOR
          (conductor; never media processing)
                        |
                        v
          PYTHON APPLICATION LAYER (FastAPI)
                        |
     +------------------+-------------------+
     |                  |                   |
     v                  v                   v
 CONTENT           CHARACTER &          PRODUCTION
 INTELLIGENCE      ASSET REGISTRIES     JOBS + MANIFESTS
 (text provider)   (versions, refs,     (state machine,
                   voice profiles)       checkpoints, events)
     |                  |                   |
     +------------------+-------------------+
                        |
                        v
               PROVIDER ADAPTER LAYER
        (capability declarations, usage metering)
             /                \
            v                  v
     VISUAL PROVIDERS      VOICE PROVIDER
     Google Flow (manual)  Fish Audio
     Google APIs (auto)    (+ any later TTS)
     External import       Text provider (scripts)
            \                  /
             v                v
                    ASSET LIBRARY
              (registered, checksummed, provenance)
                        |
                        v
              MEDIA ENGINE (Python + FFmpeg)
          inspect / sequence / mix / subtitle / render
                        |
                        v
                    AUTOMATED QA
                        |
                        v
                 NOTION REVIEW GATE
                /                  \
               v                    v
          REVISE (scoped)       APPROVE (checksum-bound)
               |                    |
               v                    v
        RE-RENDER            YOUTUBE PUBLICATION
                              (verification + reconciliation)
```

Beneath the visible layers:

- **Production database** (SQLite for MVP): the single source of truth for execution state.
- **Media storage**: local filesystem behind a `StorageBackend` abstraction, job-scoped directory tree (blueprint §10.4).
- **Configuration and secrets**: YAML profiles plus `.env`; secrets never in code, logs or Notion.

---

## 4. Component responsibilities

| Component | Owns | Must not |
|---|---|---|
| Notion | Human review surface: ideas, scripts, previews, QA summary, approval actions | Be the primary binary store or execution-state authority |
| n8n | Triggers, stage sequencing, notifications, retries at workflow level | Contain media logic, business rules, or state authority |
| Python application layer | Job lifecycle, state machine, registries, manifests, dependency graph, checkpoints, provider calls, FFmpeg orchestration, QA, checksums, YouTube service | Leak provider specifics into domain logic |
| Provider adapters | Talk to providers; declare capabilities; normalize results; report usage/cost | Be bypassed by any other layer |
| Media engine | Deterministic assembly: sequencing, scaling, mixing, subtitles, encoding | Generate creative content |
| Publishing service | Approval verification, metadata, upload, status reconciliation | Upload without a checksum-verified approval |

---

## 5. The vertical slice (first production)

**VS-1: one 30–60 second AI-stylised action short, published to YouTube (private/unlisted first).**

Concretely scoped so "done" is checkable:

- 1 registered character (e.g. "Kade") with ≥ 3 approved reference images and an assigned Fish Audio voice profile.
- 5 scenes, each backed by an 8–10 second generated clip (automated route) or imported Flow asset where consistency demands it.
- 3–5 dialogue/narration segments via Fish Audio with word-level timestamps driving subtitles.
- 1 licensed music track, 2–3 sound effects (imported, registered with license metadata).
- FFmpeg assembly to 1920x1080 @ 24 fps, 16:9, subtitles burned in, loudness-checked audio mix.
- Automated QA pass; Notion review record; explicit human approval bound to render checksum; YouTube upload; publication state recorded.

A second validation run with a second profile (animated explainer or faceless narration) follows before any expansion — it is the proof that the engine is format-independent, per blueprint §23.

---

## 6. Minimum infrastructure: MVP vs. deferred

### 6.1 Essential for VS-1 (the MVP system)

| # | Capability | Why VS-1 needs it | Milestone |
|---|---|---|---|
| 1 | SQLite schema (core subset) + migrations + WAL | Durable jobs, assets, state — everything else hangs off this | M1 |
| 2 | Production job lifecycle + state machine + transition history | Traceable, recoverable jobs; approval integrity | M1 |
| 3 | Local `StorageBackend` + job-scoped directory layout | Media must live outside Notion and the DB | M1 |
| 4 | Structured logging + `events` table | P6 observability from day one | M1 |
| 5 | FastAPI service (job, asset, manifest, review endpoints) | The stable interface n8n calls | M1 |
| 6 | Minimal n8n set: intake, asset preparation, render request, QA notify, review sync, upload | Orchestration with minimal moving parts (D5) | M1–M6 |
| 7 | Script/scene planning + Manifest v1 schema + validator | The machine-readable production contract | M2 |
| 8 | Character Registry: characters, versions, reference assets, voice profiles | P4; VS-1 requires a consistent character | M3 |
| 9 | Provider framework + capability declarations + usage metering | P5, P7 foundation | M3 |
| 10 | Fish Audio adapter (with timestamps); Flow manual import route; one automated visual adapter; mock providers | VS-1 audio and visuals; zero-cost tests | M3 |
| 11 | Media engine: ffprobe inspection, audio mixing, subtitle generation, FFmpeg render, checksum | The actual video | M4 |
| 12 | Automated QA v1 (technical checks only, blueprint §13) | Gate before human review | M5 |
| 13 | Notion sync (Production Jobs + Reviews) + review/approval records | Human gate with checksum binding | M5 |
| 14 | YouTube upload service + approval verification + upload reconciliation | The publish step, safely retryable | M6 |
| 15 | Cost recording (usage records) + pre-flight estimate + per-job budget gate | P7 from the first paid call | M3 |

### 6.2 Explicitly deferred (with evidence triggers)

| Deferred capability | Deferral trigger (build only when this is observed) |
|---|---|
| PostgreSQL | Concurrent workers, remote DB access, or multi-user operation actually needed; SQLite lock contention observed |
| Object/cloud storage | Local disk pressure, or production moves off one host |
| Multi-channel operation (UI/config) | A second channel is really commissioned; data model is already multi-channel-ready |
| Additional production profiles as code | The second-profile validation run demands it |
| Automated character-continuity scoring | Drift frequency across VS-1 and VS-2 makes manual review the bottleneck |
| Cost dashboards / analytics | Cost *recording* is MVP; dashboards wait until recorded data exists |
| Batch production, scheduling | One-at-a-time throughput becomes a real bottleneck |
| Distributed/cloud rendering | Render time on the single host becomes a bottleneck (measure at VS-1) |
| Provider failover pools | A provider outage actually interrupts production |
| Full 16-workflow n8n suite | Consolidated set proves insufficient for orchestration clarity |
| Advanced dependency-graph tooling/UI | The database-level dependency model proves insufficient |
| Unofficial Flow browser automation | Never — excluded by blueprint §9 as a production dependency |
| Team permissions, monetization, autonomous publishing | Blueprint §2.3 non-goals; revisit only after vertical slice |

### 6.3 Rule

Adding any deferred item requires: (1) the observed trigger, (2) a written rationale, (3) owner approval. Hypothetical scale is not a trigger.

---

## 7. Asset dependency management (P3)

Every asset records **what it was made from**, at registration time:

- Direct inputs: prompt text, reference asset IDs (with checksums), character version ID, scene ID, script line IDs, provider ID, model ID, normalized generation parameters, and the manifest version it was planned under.
- These inputs produce a deterministic `input_fingerprint` (SHA-256 over the canonicalized tuple).

Dependencies form a graph via the `asset_dependencies` table (kinds: `REFERENCE`, `SCRIPT_LINE`, `CHARACTER_VERSION`, `VOICE_PROFILE`, `PROFILE`, `MANIFEST`). Renders additionally record the exact asset IDs and checksums they consumed.

**Revision algorithm** (executed on any revision request):

1. Identify the changed inputs (e.g. script lines edited, character version bumped, subtitle text edited).
2. Compute the affected set: assets whose `input_fingerprint` would change, plus assets whose dependency closure reaches a changed input.
3. Mark affected assets `SUPERSEDED` (never deleted); recompute and regenerate only those, preserving their IDs' history.
4. Rebuild the manifest version incrementally; reuse unaffected assets verbatim.
5. Re-render, re-QA, re-review. Approval of the previous render is automatically invalidated (STATE_MACHINE §7).

Worked example — a subtitle line edit invalidates: that subtitle segment, the audio only if the dialogue text changed, and a re-render. **It does not regenerate any visual scene.** A character-version bump invalidates: scenes referencing that character version (their generation used its reference images), and nothing else.

---

## 8. Character continuity (P4)

- `characters` hold the immutable identity; `character_versions` hold the approved visual design, reference asset set, style guidelines and voice profile binding. A version, once used by any asset or manifest, is frozen: editing a character creates a new version.
- Scenes and manifests reference `character_version_id`, so historical productions always record which version they used (blueprint §8.3).
- Generation requests carry reference images + visual description + style guidelines + scene context — never prompt text alone (blueprint §8.4).
- Continuity failures are handled operationally at MVP: the operator rejects the asset; the system records the rejection and supports replacement regeneration. Automated continuity scoring is deferred (§6.2).
- Voice identity is separate from performance: delivery/emotion parameters vary per line; the voice profile binding stays constant.

---

## 9. Provider abstraction (P5)

Details and code-level contracts in PROVIDER_CONTRACTS.md. Architecture-level rules:

1. There are exactly four provider ports: **visual generation**, **voice generation**, **text generation** (research/scripts/scene planning), and **storage**.
2. Every adapter declares capabilities and returns normalized results plus a mandatory usage report (units, estimated cost, provider request ID).
3. Provider selection is configuration (profile + environment), resolved through a registry at call time.
4. Provider-specific data (raw responses, provider job IDs, model IDs) is stored as data on `generation_jobs` — never interpreted by domain logic.
5. Providers unavailable in tests are replaced by deterministic mocks; paid calls are impossible in CI by construction (mock registry is the default in test configuration).

---

## 10. Production observability (P6)

- `production_jobs` is the correlation root: **every** record that describes work on a video carries the job ID (assets, generation jobs, renders, QA reports, reviews, publications, workflow executions, events, usage records).
- `events` is an append-only log: one row per operation start/result/failure, with operation name, outcome, referencing IDs, and a JSON detail blob. It is the audit trail and the debugging surface.
- `workflow_executions` records n8n execution IDs against jobs; `state_transitions` records every lifecycle change with actor and reason.
- Workflow status is never conflated with job status (blueprint §6.1): an n8n execution can succeed while the job remains in review; a failed execution is recorded against the job's current stage without mutating stage state until the application layer decides.
- All application logs are structured JSON with `job_id`, `stage`, `operation` fields. No secrets or absolute user paths in logs.

---

## 11. Cost awareness (P7)

- **Metering:** every adapter call writes a `usage_records` row: provider, model, operation, units + unit type (video seconds, TTS characters/bytes, images), estimated cost (minor units + currency), provider request ID, and attribution (job/asset/generation job).
- **Pre-flight estimate:** before any paid call, the adapter computes an estimate; the application refuses calls that exceed the job's remaining budget (default 25 USD-equivalent, D6) and records a `BUDGET_EXCEEDED` event, returning the job to a reviewable state.
- **Avoiding unnecessary paid calls (the other half of cost control):**
  - Idempotency operation keys prevent duplicate generations on retry.
  - Input-fingerprint reuse (§7) prevents regeneration of unchanged assets.
  - Asset caching: identical generation requests within a job reuse the existing asset instead of re-paying.
  - Free-tier and mock paths: Fish Audio `s2.1-pro-free` for development experiments; mock providers in tests; paid models are selected per environment config.
- **Visibility without dashboards:** per-job cost rollup is a single SQL view exposed via the API and shown on the Notion job page (a number, not a dashboard).

---

## 12. Graceful recovery (P8)

- **Checkpoints:** each stage completion writes a `checkpoints` row (job, stage, manifest version, payload reference). The last valid checkpoint defines the resume point.
- **Idempotency:** operations with external side effects (provider generation, upload, Notion write) require a pre-registered operation key; on retry, completed keys are skipped.
- **Failure containment:** a failed operation marks itself failed (event + generation job status); job stage state changes only through the state machine; completed assets are never destroyed (blueprint §6.1 rule 4).
- **Reconciliation over blind retry:** uncertain outcomes (upload response lost, generation status unknown) are resolved by querying the provider/channel for the actual result before any retry (STATE_MACHINE §6).
- **Restart recovery:** on service start, jobs in active states are reconciled: in-flight operations checked against operation keys and provider status; work resumes from the last checkpoint.

---

## 13. Quality model (P9)

- **Automated QA (technical, blocking):** file integrity, duration/resolution/codec vs. profile, stream presence, audio duration and silence/clipping checks, subtitle timestamp validity, manifest completeness, render↔manifest version match, approval presence before publish. QA failure blocks the review gate.
- **Human review (creative, blocking):** story coherence, visual consistency, character continuity, voice quality, audio balance, pacing, subtitle readability (blueprint §13). Recorded as review records; outcomes: approve, request revision, reject.
- **Approval integrity:** approvals bind render ID + SHA-256 checksum; the upload pre-flight re-hashes the file and refuses mismatch; any new render voids prior approvals (STATE_MACHINE §7).
- QA reports distinguish automated findings from human evaluation explicitly (separate sections, separate records).

---

## 14. Architectural decision log (M0)

| ADR | Decision | Alternatives considered | Consequence / revisit trigger |
|---|---|---|---|
| ADR-001 | SQLite (WAL, single-writer) for MVP | PostgreSQL now; pure files | Simple, zero-infra, adequate for one host/one operator; migrate on §6.2 trigger. Access strictly through the data layer. |
| ADR-002 | FastAPI HTTP service as the only n8n↔application interface | Direct DB access from n8n; CLI invocation | One audited entry point; enables later service split without workflow changes. |
| ADR-003 | Automated visual provider = `gemini-omni-1.1-flash` (Gemini API paid tier), Vertex AI Veo 3.1 as alternative behind the same adapter | Veo 3.1 preview (retired 2026-10-22 in Gemini API); third-party Flow wrappers (excluded) | Market volatility handled by adapters; re-verify model IDs/pricing at M3 implementation time. |
| ADR-004 | Manual Flow route implemented as an **import** path with provenance fields, not a generation adapter | Browser automation (forbidden), official Flow API (does not exist) | Honest capability modelling; zero fragile dependencies. |
| ADR-005 | Subtitle timing from Fish Audio word timestamps; external aligner (whisper.cpp) behind the same timing interface as fallback | Assume TTS has no timestamps; always run external alignment | Fewer moving parts; fallback contract fixed now so swapping later is contained. |
| ADR-006 | Append-only `events` table as the observability backbone | Log files only; external APM | Queryable audit trail correlating everything to jobs; pruning policy deferred to M7. |
| ADR-007 | Six consolidated n8n workflows for MVP (D5) | 16 granular workflows | Fewer failure surfaces; logical boundaries documented so splitting later is mechanical. |
| ADR-008 | Budget gate enforced in the application layer before paid calls | Post-hoc cost reporting only | Prevents, not just records, cost overruns. |
| ADR-009 | First publication to YouTube as private/unlisted (D8) | Public immediately | De-risks first publish; visibility change is a separate, explicit owner action. |

---

## 15. Non-goals (inherited and confirmed)

Blueprint §2.3 non-goals remain in force, plus §6.2 of this document. The system is being built to be extended, not to be extended now.
