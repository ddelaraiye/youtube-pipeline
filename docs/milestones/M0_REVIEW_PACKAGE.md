# M0 Review Package — Owner Approval Gate

**Milestone:** M0 — Architecture and Environment Foundation
**Status:** Submitted for owner review. **No implementation has begun. No paid provider subscriptions, API costs, video uploads or external deployments have been made.**
**Prepared:** 29 November 2026
**Basis:** Implementation Blueprint v1.0 (owner-approved), ChatGPT architecture session of 29 November 2026, and the owner's production-first architectural instruction of 29 November 2026; aligned to the v2.2 package (IMPLEMENTATION_ROADMAP v2.2, REMOTE_COMPUTE_ARCHITECTURE v2.2, M0_DELTA_CHANGELOG, M0_FINAL_CLOSURE_CHANGELOG, M0_V2.2_CORRECTIONS_CHANGELOG).
**v2.2 alignment correction (2026-11-29):** decision register reorganized (M1 architecture decisions vs. milestone-deferred production decisions); orchestration, visual-provider and subtitle-timing entries aligned with the owner-directed v2.2 architecture; account/key creation removed from the immediate M0/M1 prerequisites. Every change of this pass is listed in [M0_REVIEW_PACKAGE_ALIGNMENT_CHANGELOG.md](M0_REVIEW_PACKAGE_ALIGNMENT_CHANGELOG.md).

---

## 1. What this package contains

| Document | Purpose |
|---|---|
| [ARCHITECTURE.md](ARCHITECTURE.md) | System architecture, binding production-first principles, **minimum infrastructure for the first action short vs. deferrable features**, decision log |
| [DATA_MODEL.md](DATA_MODEL.md) | Core entities, asset dependency graph, cost and checkpoint records, SQLite schema sketch |
| [STATE_MACHINE.md](STATE_MACHINE.md) | Production lifecycle, transition rules, failure and recovery semantics, approval integrity |
| [PROVIDER_CONTRACTS.md](PROVIDER_CONTRACTS.md) | Adapter contracts for visual, voice, text, storage providers; capability declarations; usage/cost metadata contract |
| [IMPLEMENTATION_ROADMAP.md](IMPLEMENTATION_ROADMAP.md) | M1–M7 re-sequenced around the vertical slice; acceptance criteria; first-short budget estimate |
| [ENVIRONMENT_ASSESSMENT.md](ENVIRONMENT_ASSESSMENT.md) | Measured build environment, production-host requirements, external service prerequisites |
| [RISK_REGISTER.md](RISK_REGISTER.md) | Risks with mitigations, including provider-market volatility discovered during verification |
| [M0_VERIFICATION_RECORD.md](M0_VERIFICATION_RECORD.md) | Blueprint §27 checklist with status and evidence for every item |

### 1a. Addendum document set (v2.0 → v2.2, corrected 2026-11-29)

The cloud-compute addendum (v2.0) and the owner's delta revision (v2.1) extend this package. **v2.1 supersedes v2.0 in the documents listed; every material correction is recorded in [M0_DELTA_CHANGELOG.md](M0_DELTA_CHANGELOG.md)** — including the recomputed Flow credit budget (official per-model table), the Kaggle single-T4-fit correction, the simplified voice critical path (GPT-SoVITS deferred; Kokoro benchmark-gated), the four-status asset-rights scheme replacing "commercial-safe", the content-conditional YouTube AI-disclosure rule, the reduced media toolchain, and the resolved orchestration recommendation (LangGraph default).

| Document | Purpose |
|---|---|
| [FREE_TOOL_ASSESSMENT.md](FREE_TOOL_ASSESSMENT.md) | $0 default toolchain v2.1 — stage table, rights statuses, computed Flow budget, disclosure rule, orchestration recommendation |
| [CLOUD_COMPUTE_ASSESSMENT.md](CLOUD_COMPUTE_ASSESSMENT.md) | Remote compute options (Kaggle/Colab/ZeroGPU/Modal/Lightning/RunPod/GitHub/Cloudflare-optional) with regional and card-requirement discipline |
| [HOSTED_GENERATION_ASSESSMENT.md](HOSTED_GENERATION_ASSESSMENT.md) | Route A/B deep assessments — Flow credits (E1 table), Gemini free tier (exact TTS model IDs + data-use warning), voice lanes, rights matrix |
| [REMOTE_COMPUTE_ARCHITECTURE.md](REMOTE_COMPUTE_ARCHITECTURE.md) | Four execution routes, worker-authority model, deferred `RemoteComputeProvider` contract, **VS-1 stage-by-stage execution route + computed credit budget** |
| [ZERO_COST_IMPLEMENTATION_PLAN.md](ZERO_COST_IMPLEMENTATION_PLAN.md) | Binding cost policy, allowance ledger, cost controls, card-offer register |
| [M0_ARCHITECTURE_REVISION.md](M0_ARCHITECTURE_REVISION.md) | P10 hardware independence, route architecture, revised defaults, ADR-010…ADR-019, consolidated owner decisions D-ADD-1…8 |
| [M0_VERIFICATION_RECORD.md](M0_VERIFICATION_RECORD.md) | Evidence per claim (E1–E4), owner test cards T1–T7 + T-V (Kokoro benchmark), risks R-19…R-24 |
| [M0_DELTA_CHANGELOG.md](M0_DELTA_CHANGELOG.md) | Every v2.0→v2.1 correction with evidence class and rationale |
| [M0_FINAL_CLOSURE_CHANGELOG.md](M0_FINAL_CLOSURE_CHANGELOG.md) | Every v2.1→v2.2 closure-pass correction: complete Flow visual budget (stills included), Generation Yield metric, strengthened T-V acceptance, campaign-estimate reconciliation, and the final readiness assessment |
| [M0_V2.2_CORRECTIONS_CHANGELOG.md](M0_V2.2_CORRECTIONS_CHANGELOG.md) | v2.2 pre-approval corrections — ceiling-rule scenario arithmetic, M2/M3 live-provider boundary resolution (owner-preferred interpretation), M0.5/M1 distinction made explicit |
| [M0_REVIEW_PACKAGE_ALIGNMENT_CHANGELOG.md](M0_REVIEW_PACKAGE_ALIGNMENT_CHANGELOG.md) | This review package's v2.2 alignment correction — decision-register reorganization, orchestration/visual/subtitle-timing alignment, account-and-key prerequisite correction |

**v2.2 final closure pass (2026-11-29):** the campaign budget is now complete — character reference images and storyboard/keyframe stills are separate budget lines with a defined owner measurement procedure (T1), a Generation Yield metric (50% planning floor, first-attempt acceptance tracked separately) replaces the vague "50% first-pass acceptance" phrasing, and the T-V Kokoro benchmark has seven explicit acceptance criteria. The feasibility verdict is **conditionally $0-feasible, not yet demonstrated** until the owner executes the validation tests. The subsequent v2.2 corrections pass (M2/M3 live-provider boundary, M0.5/M1 distinction, ceiling-rule scenario arithmetic) and this package's own alignment correction are recorded in [M0_V2.2_CORRECTIONS_CHANGELOG.md](M0_V2.2_CORRECTIONS_CHANGELOG.md) and [M0_REVIEW_PACKAGE_ALIGNMENT_CHANGELOG.md](M0_REVIEW_PACKAGE_ALIGNMENT_CHANGELOG.md).

## 2. How the owner's production-first instruction is addressed

The 29 November instruction is treated as **binding architecture**, not commentary. Mapping:

| Instruction | Where it is built in |
|---|---|
| 1. Asset dependency management | ARCHITECTURE §7; DATA_MODEL §5 (`input_fingerprint`, `asset_dependencies`); revision invalidation algorithm regenerates only affected assets |
| 2. Character continuity | ARCHITECTURE §8; DATA_MODEL §4 (`characters`, `character_versions`, reference assets, voice profiles); manifests bind character **versions**, not mutable characters |
| 3. Provider abstraction | PROVIDER_CONTRACTS (all provider I/O behind adapters; capability declarations; provider names stored as data, never in domain logic) |
| 4. Production observability | ARCHITECTURE §10; DATA_MODEL §8 (`events` append-only log, `workflow_executions`, `state_transitions`; every operation correlates to a production job) |
| 5. Cost awareness | ARCHITECTURE §11; DATA_MODEL §9 (`usage_records`, pre-flight cost estimates, per-job budget gate); paid calls forbidden in automated tests (mock providers) |
| 6. Graceful recovery | ARCHITECTURE §12; STATE_MACHINE §5–6; DATA_MODEL §10 (`checkpoints`, idempotency operation keys); resume from last valid checkpoint |
| 7. Actual output quality | ARCHITECTURE §13; automated technical QA gates, human creative review gates, approval bound to render checksum |
| Vertical slice first | ARCHITECTURE §5–6; ROADMAP §2 (every milestone must move the first short forward) |
| Minimum infrastructure, MVP vs. defer | ARCHITECTURE §6 (two explicit tables) |
| No overengineering for hypothetical scale | ARCHITECTURE §14 decision log (SQLite, local storage, **LangGraph embedded as the M1 orchestration default — SQLite the sole authoritative production-state store; n8n only as an owner-selected alternative**); ROADMAP §2 deferral triggers |

## 3. Key findings from provider verification (M0 tasks 3–6 of blueprint §28)

Evidence and citations in M0_VERIFICATION_RECORD §4.

1. **Google Flow has no official public API** (confirmed as of November 2026). VS-1 therefore produces video through **Flow's own interface as the hosted-creative route (Route A import, wired at M3)**, with route and credits-consumed provenance recorded per generation; unofficial Flow wrappers remain excluded as production dependencies per blueprint §9. Programmatic generation would require official Google model APIs — a paid lane that is not authorized and is not part of the $0 default.
2. **The programmatic visual route changed recently.** Veo 3.1 *preview* models in the Gemini API were retired on 22 October 2026. The currently GA Gemini API video model is `gemini-omni-1.1-flash` (paid tier, ~10 s clips, 720p/1080p, 16:9 and 9:16, native audio, image-to-video and video extension). Veo 3.1 remains available on Google's enterprise/Vertex AI platform. This validates the adapter design: the provider is configuration, not architecture. `gemini-omni-1.1-flash` is recorded as an **optional alternative/future provider** behind the adapter — it is not the VS-1 default, and **no paid visual provider is authorized** (decision register B1).
3. **Fish Audio supports word-level timestamps** (`convert_with_timestamps()`), models `s2.1-pro` (production) and `s2.1-pro-free` (free for testing), zero-shot voice cloning from a 10–30 s sample, streaming, and mp3/wav/pcm/opus output. Provider-native timestamps are retained as an **optional** TimingProvider adapter capability; the VS-1 default subtitle alignment is **local faster-whisper**, with `gemini-3.5-transcribe` (free tier) as the documented fallback subject to validation and explicit authorization. Fish Audio is an owner-approved paid alternative, **not a mandatory dependency** (decision register B3).
4. **YouTube Data API quota was restructured in 2025–2026**: uploads now sit in a dedicated bucket of **100 `videos.insert` calls/day** (previously ~1,600 units from a shared 10,000-unit pool); `videos.update` and `thumbnails.set` cost 50 units each from the general pool. Publishing throughput is not a practical constraint for this project.
5. **FFmpeg 7.1 and Python 3.12 are available and compatible** in the build environment (measured; see ENVIRONMENT_ASSESSMENT). The owner's production host still requires measurement via `scripts/environment_check.py`.

## 4. Decision register (v2.2 alignment)

**Only the Group A decisions block M1.** Group B are production decisions deferred to the milestones where they apply and are **not prerequisites for M1**. Each has a recommendation; the owner may override. The former flat register (D1–D8) is reorganized into these two groups with the mapping recorded per row.

### Group A — M1 architecture decisions (the only decisions blocking M1)

| # | Decision | Recommendation | Rationale |
|---|---|---|---|
| A1 | Production database | SQLite (WAL mode, single writer) — **the sole authoritative store of production state** | Single host, one operator, modest concurrency; PostgreSQL deferred until a real trigger (ROADMAP §5) *(was D1)* |
| A2 | Orchestration | **LangGraph embedded (MIT) as the M1 orchestration default**; SQLite remains the sole authoritative production-state store (jobs, assets, approvals, costs, dependencies); **LangGraph checkpoints manage workflow execution progress only** (resume/interrupt of in-flight runs) and are never a second source of truth; **n8n remains an alternative only if the owner explicitly selects it** | D-ADD-7 resolution, confirmed by the final closure pass; replaces the former "n8n scope for MVP" framing (was D5) — the blueprint's 16 logical boundaries are documented and implemented as one LangGraph graph, not as separate n8n workflows |
| A3 | Storage and host | Local `StorageBackend` + directory layout on the owner's production host (local-first rendering and storage, blueprint §3); cloud/object storage deferred | Local-first is the settled blueprint decision; the immediate host action is the owner-executed environment probe (§5) *(was D7, n8n element removed)* |
| A4 | Service boundaries | FastAPI service skeleton (job/asset/manifest/allowance/health endpoints); the blueprint's logical boundaries documented, not built as separate services initially | Minimal service skeleton per ROADMAP M1; fewer moving parts until the vertical slice works |
| A5 | Allowance ledger and paid-operation safeguards | `allowance_ledger` + pre-flight budget gate; `PAUSED_ALLOWANCE_EXHAUSTED` state; `.env` config with **`paid_ops_enabled: false` (default; enabling requires an explicit owner ceremony)** | Structural guarantee: a paid call is impossible by construction while the flag is off; the ledger machinery is M1 scope, the budget *values* are Group B (B4) |

### Group B — production decisions deferred to their relevant milestones (not prerequisites for M1)

| # | Decision | Current recommendation | Applies at |
|---|---|---|---|
| B1 | Visual provider activation | **Google Flow Route A (free tier) is the VS-1 default, subject to T1–T3 plus explicit owner authorization.** Paid `gemini-omni-1.1-flash` (Gemini API) and Vertex AI Veo 3.1 are recorded only as **optional alternatives/future providers** behind the same adapter — **no paid visual provider is authorized** *(was D2)* | M3 (Flow Route A import route); any paid lane only at the explicit owner ceremony |
| B2 | Visual route selection beyond VS-1 defaults | **Six-shot Flow production plan (ROADMAP §3; REMOTE_COMPUTE_ARCHITECTURE §6.1–§6.4):** 6 × 8 s shots — 2 environment (Flow text-to-video) + 4 identity (Flow image-to-video from approved keyframes), 2 chained transitions; keyframe stills curated first (3–4 character reference images + 5–8 storyboard/keyframe stills = 8–12 approved stills as separate budget lines, per-image cost measured at T1); canonical video envelope 6 + 4 + 2 = max 12 generations = 120 credits (Veo 3.1 Lite @ 720p); Generation Yield floor 50%; ≤2 re-rolls per asset, per-asset cap 3 generations; route changes are manifest version changes *(was D3 — superseded the "manual Flow + automated API" split)* | M3 production campaign |
| B3 | Voice and timing provider activation | Voice: **Kokoro 82M local (gated on benchmark T-V)**, with Gemini `gemini-3.8-flash-tts` free tier as the hosted fallback (data-use caveat recorded). Timing/subtitles: **faster-whisper local alignment as the current primary**; `gemini-3.5-transcribe` free tier as the documented fallback (subject to validation plus explicit authorization for live calls); **provider-native timestamps remain an optional adapter capability; Fish Audio is not a mandatory dependency** *(was D4 — reversed the "Fish Audio native timestamps primary" framing)* | M3 |
| B4 | Paid-provider choices and budget authorization | **No paid lane is authorized.** If the owner later enables one: per-job cost cap default 25 USD equivalent (configurable per job and per operation class), first paid calls gated at the M3 boundary via the explicit owner ceremony *(was D6 — the machinery lives in A5, the values here)* | M3 boundary and beyond |
| B5 | First publication visibility | Upload VS-1 as **private/unlisted**; public publication is a separate owner action; content-conditional AI-disclosure assessed at publish QA *(was D8)* | M6 |

**Note:** the production host itself (owner's local machine, local-first) is a settled blueprint §3 decision carried in A3; it is not reopened by this register.

## 5. What approval of M0 authorizes

Approval of M0 authorizes **M1 only** (production infrastructure: job store, state machine, storage, logging, service skeleton, orchestration skeleton per the resolved D-ADD-7 recommendation — **LangGraph embedded (MIT)**, with SQLite remaining the sole authoritative store of production state and LangGraph checkpoints managing workflow execution progress only) and the zero-cost actions listed below.

**Authorization boundaries (owner-directed):** approval of M0 authorizes **M1 infrastructure implementation and the zero-cost owner validation tests (T1–T7, T-V)** — and nothing else. Approval of M0 authorizes no live provider call. M0.5 validation-test failures do not inherently block M1 infrastructure work — they re-route the production plan via the fallback ladder — while production-provider activation remains gated by the relevant successful tests plus explicit owner authorization; **every live free-tier call requires the relevant validation plus explicit owner authorization** (M2's text adapter validates on mocks, and its optional first live Gemini text calls would need their own owner validation + authorization; M3's live creative-generation and voice-provider integrations are validation-gated the same way). **Paid calls, paid subscriptions, external deployments and publishing require separate explicit authorization**; **`paid_ops_enabled` remains false by default** (A5), and enabling it requires the explicit owner ceremony.

Immediate zero-cost action requested alongside M1:

- Owner runs `scripts/environment_check.py` on the production host and shares the output (read-only probe; makes no API calls).

**Accounts and keys (corrected in this pass):** account creation and API-key creation are **removed from the immediate M0/M1 prerequisites**. Provider credentials are created only when the milestone that consumes them requires them — for example, a Gemini API key only if the owner authorizes the optional M2 live text lane or the M3 free-tier TTS fallback; Notion credentials when the M5 review sync is actually built (Notion is **not** an M1 prerequisite unless an actual M1 requirement demonstrates otherwise); a Google Cloud OAuth client for YouTube at M6. **Account or key creation never authorizes live provider calls.**

## 6. Explicitly out of scope until the vertical slice is proven

Fully autonomous publishing; multiple active channels; team permissions; analytics dashboards; cost dashboards (cost *recording* is in scope); automated continuity scoring; cloud/object storage; distributed rendering; batch production; browser automation beyond the documented Flow Route A usage; additional production profiles beyond ACTION_CINEMATIC; any n8n workflow implementation (LangGraph is the M1 orchestration default; n8n is an alternative only if the owner explicitly selects it). Deferral triggers are documented in ARCHITECTURE §6.3.
