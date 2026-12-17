# Product Principles — AI Video Production Studio

These principles govern product and implementation decisions. They extend the controlling M0 v2.2 engineering principles without weakening them.

1. **One studio, one journey.** The operator should not need to coordinate a collection of disconnected scripts, n8n screens and provider dashboards to complete a production.
2. **The application owns production truth.** SQLite and the application repositories own jobs, state, assets, versions, costs, QA and approvals. The GUI, Notion, LangGraph and n8n are not competing authorities.
3. **Specialists execute; the studio coordinates.** FFmpeg, AI, voice, storage and remote workers perform bounded tasks behind replaceable contracts.
4. **Progress survives failure.** Preserve completed stages, artifacts, versions and evidence. Retry only the smallest safe failed operation.
5. **Human authority is explicit.** The operator controls creative direction, rights decisions, editorial review and final publication authorization.
6. **Approval is render-specific.** Approval is bound to an immutable render identity and checksum. A different render is a different approval target.
7. **Provider independence.** No single model, vendor, creative UI or workflow platform owns the architecture.
8. **Hardware independence.** The owner's machine is the control plane and assembly point, not a required AI inference host. No GPU purchase or heavy local inference requirement.
9. **Zero mandatory spend.** Paid operations remain structurally blocked by default. Every live free-tier call still requires the relevant validation and explicit owner authorization.
10. **Rights and provenance are product data.** Free access does not imply a license. Preserve source, route, provider, model, prompts, checksums, license evidence and rights state.
11. **Build the personal studio before the SaaS.** One operator and one active channel first. Keep future multi-channel/platform capability possible, but defer teams, tenancy, billing and commercial operations.
12. **Vertical progress over infrastructure theatre.** Each product milestone must move a real video through more of the journey. Do not build abstractions, dashboards or automation platforms without a demonstrated production need.
13. **Honest capability states.** Distinguish implemented, connected, mocked, manual, blocked, unverified and deferred. Never present a mock or placeholder as a completed production capability.
14. **Evidence before expansion.** Add profiles, providers, remote compute, batch processing and analytics when a real production or measured bottleneck justifies them.
