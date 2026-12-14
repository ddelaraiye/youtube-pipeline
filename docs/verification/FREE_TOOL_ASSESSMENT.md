# FREE TOOL ASSESSMENT

**AI Video Production System — $0 default toolchain (v2.2, final closure pass)**
| | |
|---|---|
| Date | 2026-11-29 (v2.1 delta revision; v2.2 final closure pass the same day — closure corrections listed in M0_FINAL_CLOSURE_CHANGELOG.md) |
| Supersedes | v2.0/v2.1 of the same date. All approved strategic decisions are preserved; v2.2 reconciles the campaign budget to one canonical set of figures (stills included) and tightens test acceptance criteria. Corrections: M0_DELTA_CHANGELOG.md (v2.0→v2.1) and M0_FINAL_CLOSURE_CHANGELOG.md (v2.1→v2.2) |
| Status | Submitted for owner review — documentation only; no implementation, no accounts, no paid resources |
| Companion documents | github-reuse-assessment.md, CLOUD_COMPUTE_ASSESSMENT.md, HOSTED_GENERATION_ASSESSMENT.md, REMOTE_COMPUTE_ARCHITECTURE.md, ZERO_COST_IMPLEMENTATION_PLAN.md, M0_DELTA_CHANGELOG.md |

Evidence classes E1–E4 per CLOUD_COMPUTE_ASSESSMENT §0. All evidence cited below was accessed 2026-11-29.

---

## 0. Asset-rights statuses (replaces the v2.0 "commercial-safe" shorthand)

The v2.0 term "commercial-safe" compressed three different questions — *is it free to access*, *is it technically usable*, *is it cleared for monetized use* — into one label while several rights claims were still E3/E4. That compression is withdrawn. Every asset and provider row now carries an explicit rights status:

| Status | Meaning | Registry rule |
|---|---|---|
| `CLEARED` | The applicable code, model-weight, hosted-service and output terms have been checked and permit the intended monetized use. Citation recorded | Usable in published productions |
| `CONDITIONALLY_CLEARED` | Use permitted subject to documented conditions (attribution, revenue threshold, disclosure, plan tier). Conditions stored with the asset | Usable only while the recorded conditions are met and verified at publish QA |
| `UNVERIFIED` | Rights not established. Do **not** use in a monetized production until reviewed | Quarantined to development/testing |
| `PROHIBITED` | Applicable terms do not permit the intended use | Blocked from production registration |

**The seven rights layers are assessed separately** and a single status is only as strong as its weakest layer:

1. Software/code license (e.g., LGPL vs GPL build, MIT, Apache-2.0)
2. Model-weight license (a code license never covers weights; a weight license never grants voice/likeness rights)
3. Hosted provider/service terms (browser plan vs API tier are different instruments)
4. Generated-output rights and restrictions
5. Third-party asset rights (per-asset, per-track — a platform's aggregate terms are not uniform)
6. Voice, likeness and consent rights (cloning a voice requires the speaker's consent regardless of any software license)
7. YouTube-specific publication and disclosure obligations

**Inference prohibitions (binding):** commercial permission is never inferred from open-source code, from free API access, from a provider not claiming ownership of outputs, or from the absence of an explicit prohibition in an incomplete source.

---

## 1. The $0 toolchain by pipeline stage (v2.1)

| Stage | Default tool ($0) | Type | Rights status | Cost model | Evidence |
|---|---|---|---|---|---|
| Script & research | Gemini API free tier (`gemini-3.8-flash` et al.) | Hosted programmatic (Route B) | `UNVERIFIED` (E3) — free-tier inputs/outputs may be used to improve Google products (E1 for the TTS model page; E2 general). Do not submit confidential or unpublished IP here; use local LLM for sensitive drafts | Free RPD-limited (exact limits E3); Ollama + Qwen3-8B local as off-quota / confidentiality fallback | E1 pricing page; E1 TTS data-use |
| Script/storyboard orchestration | Our own thin LLM stage; patterns extracted from VideoClaw (MIT) / ai-comic-factory (Apache-2.0) | OSS (Route D) | Code: `CLEARED` | — | github-reuse-assessment.md §2.1 |
| Storyboard / keyframe stills | Google Flow images (Nano Banana) | Hosted creative (Route A) | `UNVERIFIED` (E3) pending T7 | Per-image credit cost is **E4, measured at T1** (official credit page lists video/upscale costs only); the still-image budget lines and viable-cost scenario ladder are computed in REMOTE_COMPUTE_ARCHITECTURE §6.4 — **the owner retains the final choice of reference-image source** | E1 credit page (no image row); E2 secondary "images free" claim conflicts with general wording |
| Storyboard stills (programmatic fallback) | Cloudflare Workers AI text-to-image — **OPTIONAL, not on the critical path** | Hosted programmatic (Route B) | `UNVERIFIED` (E3) | 10,000 Neurons/day free (E1); per-image neuron cost is model-specific and **must be measured for the selected model before any image-count claim** | E1 pricing page |
| **Video clips** | **Google Flow, image-to-video with reference mode; Veo 3.1 Lite @ 720p as the budget-primary model** | Hosted creative (Route A) | `UNVERIFIED` (E3) pending T7; SynthID provenance recorded; YouTube disclosure decided per content (§6) | **E1-verified:** 50 credits/day; Veo 3.1 Lite = 10 credits per 4/6/8-s clip (non-Ultra); Omni Flash 1.2 = 3 credits/s @ 720p (24 per 8-s clip). Budget: §3 below | E1 credit page |
| Video clips (fallback) | LTX-Video 2B distilled / Wan2.1-1.3B via diffusers on Kaggle T4 | OSS + free GPU (Route C) | Weights: `CLEARED`/`CONDITIONALLY_CLEARED` per reuse assessment (LTXV community free <$10M rev; Wan Apache-2.0) | Kaggle ~30 GPU-h/week — **variable, experimentation allowance, not guaranteed production capacity** (E1 wording: "30 hours or sometimes higher depending on demand") | E1 Kaggle docs |
| Character identity (visual) | Character Registry + reference images + Flow reference/ingredients mode; PhotoMaker V2 / IP-Adapter on Route C only if triggered | Registry + OSS | `CLEARED` (code/weights verified) | — | reuse assessment |
| Narration voice | **Kokoro 82M local (Apache-2.0) — primary candidate, subject to benchmark T-V on the actual machines** | OSS (Route D) | Weights+code: `CLEARED`; preset voices, no cloning | Free, no quota. Secondary benchmarks: RTF ≈ 0.45–0.5 on 4-core CPU, <1 GB RAM (E2). **No RTF claim is accepted for our hardware until T-V measures it** | E2 benchmarks; E1 GitHub (license) |
| Character dialogue voice (optional) | Second Kokoro preset voice, or Gemini 3.8 Flash TTS free tier (`gemini-3.8-flash-tts` / `gemini-3.8-flash-lite-tts` — exact model IDs) if the story needs it | OSS or Route B | Kokoro: `CLEARED`. Gemini TTS: `UNVERIFIED` (E3) + data-use caveat (E1: free-tier content "Used to improve our products: Yes") | Free RPD-limited; free-of-charge listing carries a "through December 31, 2026" qualifier (E1) — re-verify at adapter go-live | E1 AI Studio model page |
| Voice cloning | **GPT-SoVITS — DEFERRED (was: critical-path character voice)** | OSS (Route D) | Code+weights MIT: `CLEARED`; **voice cloning additionally requires speaker consent and rights documentation — a software license grants no such permission** | Official README reports CPU inference RTF ≈ 0.526 on an M4-class CPU and recommends ≥6 GB VRAM GPUs (E1) — not dependable on the owner's CPU-only machines without a successful test | E1 GitHub README |
| Subtitle timing/alignment | faster-whisper (MIT) local — required only if transcription/alignment is needed | OSS (Route D) | `CLEARED` | Free | reuse assessment |
| Subtitle alignment (hosted fallback) | `gemini-3.5-transcribe` free tier | Hosted programmatic (Route B) | `UNVERIFIED` (E3) + data-use caveat | Free RPD-limited | E1 |
| Music | YouTube Audio Library — **per-track license + attribution flag recorded per asset** | Curated library | `CLEARED`/`CONDITIONALLY_CLEARED` per track (attribution) | Free | E1 |
| SFX | YouTube Audio Library + CC0 (Pixabay, Freesound CC0/CC-BY filter) — per-asset license captured | Libraries | Per-asset; `PROHIBITED` variants excluded | Free | E1/E2 |
| Assembly / render | **FFmpeg CLI + ffprobe + Python (orchestration/manifest/QA) — the only required media dependencies** | OSS (Route D) | `CLEARED` with build record — FFmpeg's license is build-dependent: LGPL v2.1+ base; enabling GPL components (e.g. libx264 via `--enable-gpl`) makes the binary GPL (E1). Record the exact binary and `ffmpeg -version` configuration flags at M4; internal use without distribution makes either acceptable, but the record is mandatory | Free; CPU-only at 720p | E1 ffmpeg.org/legal.html |
| Rendering convenience | MoviePy — **OPTIONAL**, only for a specific operation it materially simplifies | OSS (Route D) | MIT | Free | reuse assessment |
| Pacing utility | auto-editor — **DEFERRED** until a demonstrated requirement | OSS | Unlicense | — | reuse assessment |
| Vendored wrappers | ffmpeg-python — **DEFERRED** (FFmpeg CLI via subprocess is sufficient) | OSS | Apache-2.0 | — | reuse assessment |
| Subtitle alignment extras | WhisperX, stable-ts, ffsubsync — **DEFERRED** (faster-whisper covers VS-1) | OSS | BSD-2 etc. | — | reuse assessment |
| Automated QA | ffprobe checks + our QA suite; ffmpeg-skill toolbox pattern (MIT) | OSS + ours | `CLEARED` | Free | reuse assessment |
| Human review surface | Notion (free tier) | SaaS control desk | Notion terms | Free tier | v1 package |
| Orchestration | **LangGraph (MIT, embedded) — recommended M1 default; n8n self-hosted retained as the alternative** (§7) | — | MIT (LangGraph); n8n Sustainable Use License permits internal self-hosted use and restricts embedding/redistribution | Free | reuse assessment + §7 |
| Publish | YouTube Data API v3 via google-api-python-client (Apache-2.0) | Official API | `CLEARED` | **E1-verified quota:** 100 `videos.insert` calls/day in a dedicated Video Uploads bucket + 100 `search.list` calls/day in a Search bucket + 10,000 units/day combined for all other methods; reset midnight PT. Publishing flow per upload ≈ 450 general units (thumbnail 50 + caption 400) — ample | E1 quota calculator |
| Post-publish verification | yt-dlp (Unlicense) metadata checks | OSS | `CLEARED` | Free | reuse assessment |

---

## 2. Explicitly excluded for license/terms reasons (unchanged from v2.0)

| Tool | Why excluded | Rights status |
|---|---|---|
| ElevenLabs **free** tier | Official: free plan carries no commercial license | `PROHIBITED` (free plan; paid = owner-approved option) |
| Suno / Udio **free** tiers | Official: non-commercial only, cannot monetize | `PROHIBITED` |
| fish-speech open weights (CC-BY-NC-SA) | Non-commercial weights license | `PROHIBITED` (weights); Fish Audio hosted free paths = dev/testing only (`UNVERIFIED`) |
| edge-tts | Undocumented dependence on Microsoft network service; ToS risk | `PROHIBITED` for production (scratch only) |
| InstantID / IP-Adapter-FaceID | Research-only checkpoints; NC insightface dependency | `PROHIBITED` (variants); PhotoMaker/IP-Adapter non-FaceID adopted instead |
| F5-TTS weights | NC weights | `PROHIBITED` |
| Unofficial Flow browser automation (TurboFlow etc.) | Forbidden by blueprint §9 / ADR-004 | REJECT |
| n8n embedding/redistribution | Sustainable Use License restricts embedding/redistribution — **this is not a prohibition on internal self-hosted use** (E2: community/license guidance) | Internal use permitted; never vendored |
| DramaClaw code / Remotion | ELv2 / proprietary licenses | Pattern reference only |

---

## 3. Allowance summary (v2.1 — corrected Flow math)

| Allowance | Window | What it concretely buys (verified/derived) |
|---|---|---|
| Google Flow credits | 50/day, no rollover, refresh triggered by first generation (E1) | **Veo 3.1 Lite @ 720p: 5 clips/day** (10 credits per 4/6/8-s generation, non-Ultra). **Omni Flash 1.2 @ 720p: 2 clips/day** (3 credits/s → 24 per 8-s generation). The 12-credit 8-s Omni figure applies to **Omni Flash 1.1 (retiring 2026-12-05)**, not 1.2. Billing is **per generation, not per request** — one request may produce two videos (E1) — so budgets count generations. **Canonical campaign budget (v2.2, REMOTE_COMPUTE_ARCHITECTURE §6.4): 6 + 4 + 2 = max 12 generations = 120 credits → 2 generation days planned, 3 with contingency**; still-image budget lines (8–12 approved stills, per-image cost E4 measured at T1) add 0–160 credits per the scenario table |
| Failed-generation refunds | — | One secondary source states Google returns credits for failed generations (E2, unconfirmed officially). **No budget relies on refunds**; owner records observed behaviour at T1 |
| Gemini API free tier | Daily per-model limits (exact RPD E3) | Script drafts, ~15–25 TTS lines, alignment fallback. Free-tier TTS listing carries a "through December 31, 2026" qualifier (E1) — monitoring trigger |
| Cloudflare Workers AI | 10,000 Neurons/day (E1), $0.011 per 1,000 Neurons paid reference | **No image-count estimate is claimed** — neuron consumption is per-model and must be measured for the selected model before adoption (§8 reclassification) |
| Kaggle GPUs | ~30 GPU-h/week, "sometimes higher depending on demand" (E1) — **variable** | Experimentation and fallback; **not guaranteed production capacity**. Two separate T4 devices, 16 GB each — no combined 32 GB pool (§ below) |
| Hugging Face ZeroGPU | Minutes-scale daily A100 quota | Model try-outs |
| GitHub Actions | 2,000 min/month private (public = unmetered) (E1) | CI/QA CPU jobs |
| YouTube Data API | 100 uploads/day dedicated bucket + 10,000 general units (E1) | Publishing unaffected |

Full ledger design and consumption policy: ZERO_COST_IMPLEMENTATION_PLAN.md §4.

### 3.1 Kaggle GPU memory — corrected

Kaggle's GPU configuration provides **two NVIDIA T4 devices with 16 GB each**. These are separate cards: their memory does **not** combine into one 32 GB allocation for a model. Consequences recorded in CLOUD_COMPUTE_ASSESSMENT §4:

- A model must fit on **one T4 (16 GB)** unless deliberate multi-GPU/model-parallel configuration is implemented and tested — which is out of scope for VS-1.
- LTX-Video 2B distilled (~12 GB FP16, E2) fits one T4. Wan2.1-1.3B (~8 GB, E2) fits one T4. Wan2.2 TI2V-5B (≥24 GB official, E1) does **not** fit one T4 without offload hacks, and offload configs are untested theory until an owner test runs them.
- Every Route C job spec now records: single-GPU VRAM requirement, fits-one-T4 verdict, multi-GPU support (if any), offload requirement, and tested-vs-theoretical status.

---

## 4. Traceability: v1 → v2 → v2.1

| v1 assumption | v2 status | v2.1 correction |
|---|---|---|
| Automated visuals = `gemini-omni-1.1-flash` paid API (~$0.10/s) | Demoted to owner-approved paid option; default = Flow Route A | Unchanged; model-volatility note stands (omni-1.2 is the priced GA model) |
| Fish Audio `s2.1-pro` production TTS (paid) | Demoted; default = local TTS + Gemini TTS free | Voice default narrowed: **Kokoro narration only; GPT-SoVITS deferred off the critical path** |
| Master resolution 1080p → 720p master | 720p-class for the $0 route (D-ADD-1) | Unchanged (E1: 1080p upscale is subscriber-only, 0 extra credits) |
| Budget cap default 25 USD → $0 | Default per-job paid budget = $0 | Unchanged |
| VS-1 cost estimate $5–25 → $0 mandatory | $0 mandatory; paid lanes approval-gated | Unchanged; **generation cadence corrected from "4–8 sessions" to the canonical campaign budget: 120-credit video envelope + measured stills, 2–3 generation days (§3)** |
| *(v2.0)* "commercial-safe" label | Used loosely while rights were E3 | **Replaced** with four explicit rights statuses and seven separated layers (§0) |
| *(v2.0)* Flow budget "six clips + stills + retries in 4–8 sessions" | — | **Replaced** with the E1-verified per-model credit table and computed campaign budget (§3) |
| *(v2.0)* Kaggle "2× T4" reading | Implied pooled capacity | **Corrected**: two separate 16 GB devices (§3.1) |
| *(v2.0)* YouTube AI disclosure as a blanket Flow requirement | — | **Corrected**: disclosure is content-conditional (§6) |
| *(v2.0)* Media stack: FFmpeg + MoviePy + ffmpeg-python + auto-editor | All listed as toolchain | **Reduced**: FFmpeg CLI + ffprobe + Python required; MoviePy optional; wrappers deferred (§1) |
| *(v2.0)* Orchestration left as owner decision D-ADD-6 | — | **Resolved with recommendation**: LangGraph default for M1, n8n as the documented alternative (§7) |

Nothing in v1's architecture (registries, state machine, provider ports, QA, approval integrity) changes — only default provider/route selection, cost gates, and now *accuracy* of the underlying facts. That is what the adapter architecture absorbs.

---

## 5. Rights status register (consolidated)

| Output / asset | Software/code | Model weights | Service terms | Output rights | Third-party assets | Voice/likeness | YouTube obligations | **Effective status** |
|---|---|---|---|---|---|---|---|---|
| Flow video/images | n/a | n/a (Google-hosted) | Google generative-AI terms — E3 pending T7 | Assumed usable, unverified | n/a | n/a (synthetic character) | Disclosure per content (§6); SynthID separate | **`UNVERIFIED` → T7** |
| Gemini API free-tier text/TTS/transcribe | n/a | n/a | Google API terms — E3; **free-tier data may be used to improve Google products (E1)** | E3 | n/a | n/a | — | **`UNVERIFIED` → T7; confidential IP warning stands** |
| Cloudflare Workers AI images | n/a | n/a | Cloudflare terms — E3 | E3 | n/a | n/a | — | **`UNVERIFIED` → T7 (only if adopted)** |
| Kokoro 82M | Apache-2.0 `CLEARED` | Apache-2.0 `CLEARED` | n/a (local) | `CLEARED` | n/a | n/a — preset voices, no cloning | — | **`CLEARED`** |
| GPT-SoVITS (deferred) | MIT `CLEARED` | MIT `CLEARED` | n/a (local) | `CLEARED` | n/a | **Consent required for any cloned voice** | — | **`CONDITIONALLY_CLEARED` (consent-gated); deferred** |
| Wan2.1 / LTX-Video 2B | MIT/Apache `CLEARED` | Apache-2.0 / LTXV community (<$10M rev) `CONDITIONALLY_CLEARED` | n/a (Kaggle compute) | `CLEARED`/`CONDITIONALLY_CLEARED` | n/a | n/a | — | `CLEARED` / `CONDITIONALLY_CLEARED` |
| YouTube Audio Library tracks | n/a | n/a | Platform terms `CLEARED` | `CLEARED` (YPP-monetizable) | **Per-track license + attribution flag recorded** | n/a | — | `CLEARED` / `CONDITIONALLY_CLEARED` per track |
| Pixabay / Freesound assets | n/a | n/a | Platform terms | Per-asset license captured | Per-asset; NC variants `PROHIBITED` | n/a | — | Per-asset |

**Design rule (unchanged in substance):** any asset whose effective status is `UNVERIFIED` or `PROHIBITED` is quarantined — usable for development, never for a published production. The asset registry enforces this via the license-metadata validation gate, now keyed on the four statuses.

---

## 6. YouTube AI disclosure — content-conditional, not provider-conditional

The v2.0 table implied every Flow-generated upload requires YouTube's altered/synthetic-content disclosure. Corrected:

- YouTube's disclosure requirement targets **realistic content that is meaningfully AI-generated or altered** — realistic fabricated scenes, real-person likenesses, altered footage of real events/places (owner-verified against YouTube Help, support.google.com/youtube/answer/14329267, 2026-11-29; corroborated E2).
- **Clearly unrealistic animation, fantasy and stylised content generally does not require the disclosure.** A stylised action short built from obviously synthetic cinematic shots falls on the non-disclosure side of the line *unless* any scene becomes realistic enough to trigger it.
- **AI-generated music that is a main focus has its own disclosure consideration** — recorded separately from video scenes.
- **SynthID provenance and YouTube's disclosure setting are separate matters**: SynthID is invisible watermarking applied by Google; the YouTube setting is a publisher decision about viewer-facing disclosure.

**Implementation consequence (QA design, unchanged in architecture):** disclosure becomes a **content-level publishing QA decision** recorded per production in the publish checklist, determined by reviewing the actual scenes — not by which provider generated them. The QA form gains a per-scene disclosure assessment field (M5 addition, IMPLEMENTATION_ROADMAP).

---

## 7. Orchestration — resolved recommendation for M1

The v2.0 documents left n8n vs LangGraph as owner decision D-ADD-7. Per the owner's direction this revision presents **one recommended default with a reasoned alternative**. Owner retains final approval.

**Evaluation against our actual architecture** (FastAPI application service + SQLite production DB + state machine + allowance ledger + checkpoint-based jobs + Notion human gate):

| Dimension | LangGraph (MIT) | n8n (Sustainable Use License) |
|---|---|---|
| Fit to our orchestration shape | Orchestration here is **embedded, stateful Python application logic** — job lifecycle, pre-flight allowance checks, retries, QA gates. LangGraph runs inside the FastAPI process | n8n is an external workflow service; our logic would live partly in visual workflow JSON outside the codebase |
| State & checkpointing | Native checkpointing (SQLite checkpointer), interrupt/resume designed for human-in-the-loop | Persistence via its own DB; state lives outside the production DB |
| Human approval gates | Native interrupts | Possible via wait nodes/webhooks |
| Operational cost | A library — no second service to run, update, back up | A second self-hosted Node service to operate for the life of the system |
| License | MIT | Internal self-hosted use is permitted (E2); embedding/redistribution restricted — irrelevant for our internal use but a standing constraint to record |
| Visual workflow editing | None (code-first) | Yes — the main genuine advantage |
| Integration ecosystem | Python-native | Large node catalog; we need exactly two integrations (Notion, YouTube) which the service already has |

**Recommendation: LangGraph as the M1 orchestration default.** Reasons: (1) our orchestration is primarily embedded stateful Python application logic, which is LangGraph's exact shape; (2) the delta directive's dependency-reduction principle applies — a second always-on service is infrastructure the first film does not need; (3) checkpoint/interrupt semantics map directly onto our `PAUSED_*` states and checksum-bound approvals; (4) MIT licensing is friction-free.

**When n8n would be preferable** (recorded, not adopted): if the owner wants visual workflow editing as a primary interface, if non-developer operators must modify workflows, or if broad third-party node integrations become valuable. n8n's Sustainable Use License does **not** prevent internal self-hosted use.

Both fit behind the FastAPI service boundary; switching later is a refactor of the workflow layer, not the architecture. **Do not adopt both without a concrete requirement.**

---

## 8. Open items (owner tests still required — none are claimed passed)

| Item | Class | Test |
|---|---|---|
| Flow per-model credit costs as displayed in the owner's account + the **per-image credit cost for stills (exact T1 measurement procedure: balance before/after image generations)** | E4 (official table verified, in-app confirmation pending; image cost E4 with a defined measurement and scenario ladder) | T1 |
| Flow free-tier video generation + export works from Ghana outside peak hours | E4 | T1/T2 |
| Failed-generation refund behaviour | E3 (one secondary claim) | T1 observation |
| Visible watermark presence on free-tier exports | E4 | T2 |
| Flow/Gemini/Cloudflare output rights in monetized use | E3 | T7 (ToS audit) |
| Kokoro RTF/memory/quality on Machine A (Ryzen 5 5625U, 8 GB) and Machine B (16 GB, CPU/GPU uncharacterized — **no dedicated GPU assumed**) | E4 | **T-V (new benchmark test)** |
| GPT-SoVITS viability on owner hardware | Deferred; E1 CPU RTF 0.526 on M4 suggests it is not a dependable CPU production tool | Deferred experiment |
| Exact Gemini free-tier RPD per model | E3 | T3 / adapter go-live |
| FFmpeg binary build configuration on the chosen host | E4 | Recorded at M4 (`ffmpeg -version`) |

---

*This document defines the $0 default toolchain only. It authorizes no spending, no account creation, and no implementation. M1 remains unauthorized until the owner explicitly approves the corrected M0 package.*
