# Agent Guide — Building the Connected Production Studio

Read this before implementing product work. Also read root `AGENTS.md`, `docs/PROJECT_HANDOFF.md`, the controlling M0 v2.2 documents and YTP-D01.

## Product direction

Build one connected AI-assisted video production studio with a central application control plane.

- Deliver the personal studio first: one operator, one active channel.
- Architect for reusable multi-channel/platform capability.
- Preserve future SaaS potential, but do not build teams, multi-tenancy, billing or subscriptions now.
- The product journey is brief → script/plan → assets → assembly → QA → revisions → render-specific approval → distribution eligibility.
- Specialist tools execute bounded work. The application owns workflow, production state, history, recovery and approval authority.
- n8n is optional. Embedded LangGraph remains the current orchestration default.
- The first Studio UI is a thin interface over the existing FastAPI application, not a second application or database.

## Required work order

Follow `PRODUCT_ROADMAP.md` exactly:

1. P0: product direction contract.
2. P1: Studio shell, production dashboard and create/open production workflow.
3. P2: expose the existing M1–M4 content, creative and media capabilities through the Studio.
4. P3: integrate M5 QA/review/revision/approval capabilities into canonical M4 and expose them in the Studio.
5. P4: M6 YouTube distribution only after separate explicit owner authorization.
6. P5: second-format validation and evidence-led expansion.

Do not start M5 implementation before P1 and P2 are complete. The owner has approved this sequence. M5's source is a capability reference only; its reconstructed host and migrations are not to be merged. See YTP-D01 and `M5_RECOVERY_NOTICE.md`.

## Engineering rules

- Inspect the existing code, API contracts, migrations and tests before changing them.
- Use `src/avp/` and the existing FastAPI service as the canonical application.
- SQLite is the only authoritative production-state store. Browser code must call the API; it must never access the DB directly.
- LangGraph checkpoints are execution progress only. Notion is a projection. n8n is optional and must not become a second orchestrator by default.
- Use additive migrations only. Never duplicate jobs, assets, manifests, renders, events, operation keys or approval authorities.
- Keep deterministic FFmpeg media engineering separate from creative generation.
- Preserve idempotency, operation keys, provenance, rights and checksums.
- The user's machine is a control plane and assembly point, not a required AI inference host.
- Paid operations remain structurally blocked. Do not make live provider calls, create accounts, subscribe to services or deploy infrastructure without explicit authorization.
- Do not add a framework, service, queue, cloud database, object store or desktop wrapper without a demonstrated need and an owner-visible rationale.
- Do not fake progress, assets, provider connectivity, rights clearance or publication status.

## Delivery discipline

- Work on a feature branch; keep commits small and logically separated.
- Every milestone must move the production journey forward.
- Add tests for new behaviour and preserve the existing regression suite.
- Update CHANGELOG and milestone evidence for contract-visible changes.
- Report exactly what is implemented, tested, mocked, manual, blocked or deferred.
- Do not claim a GUI feature works unless it has been exercised against the real API and its state survives a restart.
