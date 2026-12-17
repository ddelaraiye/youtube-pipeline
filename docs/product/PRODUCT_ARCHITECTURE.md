# Product Architecture — Connected Production Studio

**Status:** Owner-approved product direction; implementation details remain evidence-led.  
**Canonical application:** `src/avp/` (M1–M4).  
**Controlling technical specification:** M0 v2.2 and decision YTP-D01.

## 1. Architecture at a glance

The product is one application with one control plane and multiple replaceable execution capabilities.

```text
                    ONE CONNECTED STUDIO GUI
       Intake · Production workspace · Assets · Timeline
            Status · Activity · QA · Review · Approval
                              |
                              v
                   FASTAPI APPLICATION / API
       Product workflows · validation · commands · queries
                              |
             +----------------+----------------+
             |                |                |
             v                v                v
       SQLite + files     LangGraph         Event/history
       production truth   execution         and recovery
             |             checkpoints
             |
             +----------------+----------------+
                              |
                     PROVIDER / TOOL PORTS
             AI text · visual · voice · imports
                   FFmpeg · ffprobe · storage
                 optional external automation
                              |
                              v
                 OUTPUTS + HUMAN DECISIONS
             Render · QA · revision · approval
                   distribution eligibility
```

The GUI is the operator's single entry point. It communicates with the existing FastAPI application. It does not connect directly to SQLite, provider credentials, FFmpeg internals or workflow checkpoints.

## 2. Responsibility boundaries

### Studio GUI

Owns presentation and interaction:

- Shows productions, stage progress, blockers, recent activity and available actions.
- Guides the operator through the lifecycle without splitting work across unrelated tools.
- Displays assets, script/scene/manifest versions, timeline and render previews.
- Makes failures, retries, approval state and evidence visible.
- Calls documented application endpoints; it does not implement production rules itself.

### Application control plane

The existing `avp` application remains the owner of:

- Production jobs, state transitions and durable history.
- Channel/profile association, scripts, scenes and manifests.
- Character/voice/reference registries, assets, provenance and rights.
- Provider capability checks, operation keys, usage records and allowance enforcement.
- Timeline construction, media inspection, render registration and render identity.
- Future QA, reviews, revisions, approvals and distribution eligibility.

Business rules belong here, not in browser code or external workflow tools.

### Persistence and storage

- SQLite in WAL mode is the sole authoritative production database.
- The existing local storage backend owns production files and job-scoped paths.
- Schema changes are additive migrations.
- LangGraph checkpoints remain in the separate checkpoint database and record execution progress only.
- No second job database, asset registry, render identity, approval authority or media store.

### Execution layer

Specialist tools perform bounded work behind provider or service contracts:

- Python for application and media coordination.
- FFmpeg CLI and ffprobe for deterministic media engineering.
- Replaceable AI text, image/video and voice providers.
- Manual import routes for tools without a supported official API.
- Local or hosted execution routes, with no mandatory local GPU.
- n8n remains optional; embedded LangGraph is the current orchestration default. Do not add n8n merely to provide a GUI or duplicate application orchestration.

### External interfaces

- Notion, if enabled, is a projection/review interface, never the production database.
- YouTube distribution is a later capability and cannot bypass the application's approval and checksum checks.
- External providers do not own production state.

## 3. First delivery architecture

The first product delivery is a personal, local-first studio using the existing FastAPI service as its backend.

The initial GUI should be served by the same application process and use the existing API. Prefer a small, maintainable frontend with no separate backend, no second state store and no mandatory paid hosting. Avoid introducing a frontend framework, bundler, desktop wrapper or additional service until the first connected workflow demonstrates a concrete need.

This is a reversible implementation choice, not a restriction on future packaging. A desktop shell or hosted deployment may later wrap the same application boundary; it must not create a second production authority.

The interface should be responsive enough for inspection and basic operation. A polished native mobile app is not part of the first delivery.

## 4. Production and execution model

A `ProductionJob` represents one video from intake through distribution. It is not an individual LangGraph run, n8n execution or provider request.

The application records the durable production state. Individual tasks use stable operation keys and idempotent repository operations. A provider or worker returns artifacts and execution metadata; the application validates and registers them.

The four execution routes remain first-class:

- **A — Hosted creative interface / manual import:** operator uses a creative UI, then imports outputs with provenance.
- **B — Hosted provider API:** application calls an official provider adapter after validation and explicit owner authorization.
- **C — Remote compute:** stateless worker receives a bounded job envelope and returns artifacts; it never owns production state. Deferred until the documented trigger.
- **D — Local execution and external import:** FFmpeg, supported local tools and operator-supplied assets.

Every route writes to the same asset registry, manifest and usage/allowance records. No unofficial browser automation becomes a production dependency.

## 5. User-facing workflow mapping

| Studio area | Application capability | Current status |
|---|---|---|
| Home / Productions | Jobs, state, events, health, allowance | M1 implemented; GUI not yet built |
| Brief / Content | Ideas, scripts, scene breakdown, manifest validation | M2 implemented; GUI not yet built |
| Characters / Assets | Character versions, references, voice profiles, rights, generation requests | M3 implemented; GUI not yet built |
| Assembly / Render | Inspection, subtitles, timelines, FFmpeg render, previews, invalidation | M4 implemented; GUI not yet built |
| QA / Editorial | QA reports, findings, reviews, revisions, checksum-bound approvals | M5 reference recovered; M4 integration not yet done |
| Distribution | YouTube upload, reconciliation, publication state | M6 not started |

This table distinguishes engine capability from product usability. An API endpoint or demo is not a completed GUI workflow.

## 6. Integrity and security boundaries

- Browser code never reads or writes the SQLite database directly.
- The GUI never stores provider secrets or enables paid operations.
- All mutations go through validated application endpoints and existing repository/service boundaries.
- Rights and provenance remain attached to assets through production.
- A render is immutable once completed; a new output receives a new identity.
- QA evidence and approval must bind to the exact render identity and checksum.
- A new completed render invalidates any approval for an older render.
- Distribution eligibility is computed by the application, not inferred by the GUI.
