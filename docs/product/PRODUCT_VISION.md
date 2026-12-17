# Product Vision — AI Video Production Studio

**Status:** Owner-approved product direction (2026-12-13).  
**Product delivery:** Personal production studio first.  
**Architecture horizon:** Reusable multi-channel/platform capability; future SaaS preserved, not built prematurely.

## 1. Product definition

Build one connected, AI-assisted video production studio that takes an operator from a content idea to a finished, reviewed and distribution-ready video through one coherent interface.

This is a production application, not a dashboard for operating n8n, a collection of disconnected automation scripts, or a thin wrapper around third-party creative tools.

The studio owns the production journey and its durable state. Specialist tools and providers perform bounded tasks; the studio coordinates them, records their outputs, makes work recoverable and presents the operator with one consistent workspace.

**Outcome:** reduce repetitive production effort while retaining human editorial control, traceability and the ability to recover work without restarting a production.

## 2. Delivery strategy

Three horizons are deliberately separated:

| Horizon | Decision | Meaning |
|---|---|---|
| A — Personal studio | **Deliver first** | A usable single-operator production studio for the owner's own videos and channel. |
| B — Reusable platform | **Architect toward now** | Provider-neutral contracts, production profiles and channel-aware data boundaries; avoid assumptions that prevent other formats or channels later. |
| C — SaaS/business | **Preserve as a future option** | Do not build multi-tenancy, teams, billing, subscriptions, public onboarding or commercial operations before real demand and a separate decision. |

The first release is for one operator and one active channel. The existing channel-aware data model may remain reusable; multi-channel administration is deferred until a second channel is actually commissioned.

## 3. Supported creative direction

The production engine must support materially different formats without requiring a separate application or a rebuild of the media engine:

- Cinematic/action shorts.
- Animated explainers.
- Educational videos.
- Faceless storytelling.
- Documentary-style videos.

The first validation remains VS-1: a 30–60 second AI-stylised action short. A second, materially different format (initially an animated explainer or faceless documentary) validates that the platform is genuinely reusable.

A production profile defines format-specific creative and technical settings. A production is one durable video job, not one workflow execution.

## 4. The single production journey

The operator should experience one connected journey:

`Production / Format → Brief / Topic → Script / Plan → Assets → Assembly → QA → Revisions → Inspect / Approve Render → Distribution`

The UI may expose stages as a guided workspace, but the underlying application must preserve the entire job and its history.

- Start with a brief or idea and choose a production profile.
- Research and develop the content plan, script and scene breakdown.
- Create or import character references, voice, visual and audio assets.
- Assemble a versioned manifest and media timeline.
- Render and inspect a concrete output.
- Run technical/editorial QA, review, revise and approve a specific render.
- Only an approved, checksum-verified render becomes eligible for distribution.

Completed work remains available. A failure should resume or retry the smallest safe unit, not regenerate unrelated stages.

## 5. Human involvement

Automation should remove repetitive coordination, not remove the operator's authority.

The operator remains responsible for creative direction, asset/rights decisions, editorial judgement and final publication authorization. Human approval is bound to the exact render being approved; a replacement render must not inherit an earlier approval.

The studio should make it clear what is automated, mocked, manually supplied, awaiting input, failed, blocked or complete. Never imply that a mock provider generated a real asset or that an unverified asset is cleared for publication.

## 6. Product boundaries

### In scope for the personal studio

- One connected GUI for the full production lifecycle.
- Durable production jobs, state, history, assets, versions and recovery.
- Content planning, creative asset workflows and FFmpeg-based media assembly.
- Provider-independent execution routes and usage/allowance visibility.
- Technical QA, human review, revision and checksum-bound approval.
- A safe distribution-eligibility boundary.

### Explicitly deferred

- Multi-user accounts, teams, permissions and multi-tenancy.
- Billing, subscriptions, monetization and commercial SaaS operations.
- Multi-channel management UI before a second channel is commissioned.
- Native mobile application.
- Autonomous public publishing.
- Distributed rendering or mandatory local GPU inference.
- A large n8n control centre or a separate workflow product.

## 7. Product success

The first meaningful success is not a beautiful dashboard. It is one real production moving through the connected studio with its work and evidence preserved, and with the operator able to see what happened, correct failures and make the final editorial decision.

The second-format validation then demonstrates that the same engine and interface can support a different creative format without duplicating the application.
