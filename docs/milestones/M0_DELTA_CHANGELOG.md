# M0 DELTA CHANGELOG

**Owner-directed delta revision — Free Toolchain Accuracy, Production Feasibility and Dependency Reduction (v2.0 → v2.1)**
| | |
|---|---|
| Date | 2026-11-29 |
| Authority | Owner's initial review of FREE_TOOL_ASSESSMENT v2.0 (conditional approval, 10 findings) + the M0 Delta Revision directive. This pass supplements — does not reopen — previously approved strategic decisions |
| Scope | Delta-only corrections. No GitHub discovery restarted, no system redesign, no architecture replaced, no implementation. All evidence re-accessed 2026-11-29 |
| Documents revised | FREE_TOOL_ASSESSMENT, HOSTED_GENERATION_ASSESSMENT, CLOUD_COMPUTE_ASSESSMENT, REMOTE_COMPUTE_ARCHITECTURE (material contradiction in §6.4), ZERO_COST_IMPLEMENTATION_PLAN, M0_ARCHITECTURE_REVISION, IMPLEMENTATION_ROADMAP, M0_VERIFICATION_RECORD; this changelog is new |

---

## A. Corrections supported by official evidence (E1)

| # | v2.0 defect | Correction (v2.1) | Why | Evidence | Documents |
|---|---|---|---|---|---|
| A1 | Flow budget assumed "six 8-s clips + stills + retries across 4–8 sessions" without a defensible calculation | Full per-model credit table recorded: **Veo 3.1 Lite = 10 credits per 4/6/8-s generation @ 720p (non-Ultra)**; **Omni Flash 1.2 = 3 credits/s @ 720p** (24 per 8-s clip); Omni Flash 1.1 (12 per 8-s) **retires 2026-12-05**; Fast 20 / Quality 100 (retiring); 1080p upscale subscriber-only (0 credits); 4K Ultra-only (50). Computed budget: 5 Lite clips/day max; six clips = ≥60 credits = **2-day floor at zero retries**; realistic campaign 60–120 credits ≈ 2–3 production days, 4–5 with re-roll contingency. Note: the owner-cited "12 credits for 8 s Omni Flash @ 720p" figure matches **Omni Flash 1.1 (retiring)**; the current 1.2 model costs 24 | The old estimate understated the floor (six clips cannot be generated in one day at any free-tier rate) and over-planned against a retiring model | E1: https://support.google.com/flow/answer/16526234 (accessed 2026-11-29) | FREE §1/§3, HOSTED §2.2/§2.5, REMOTE §6.4, ROADMAP §3, VERIFICATION §4.1 |
| A2 | Billing granularity unstated | **Billing is per generation, not per request — a single request may generate 2 videos (E1).** Ledger counts generations; operator disables multi-output per request; spend-avoidance practice updated | A request that yields two videos silently doubles credit burn | E1: same page | FREE §3, HOSTED §2.2, REMOTE §6.4, ZCIP §4/§6, VERIFICATION §4.1 |
| A3 | Flow stills cost unknown but budgeted around | Still-credit cost classified **E4** (the official credit page lists video and upscale costs only; no image row). "Images free" demoted to a single secondary claim | Budget lines may not rest on unpublished costs | E1 page (absence) + E2 | FREE §1/§3, REMOTE §6.4, VERIFICATION §4.1 |
| A4 | Kaggle "2× T4" readable as one 32 GB GPU | **Two separate T4 devices, 16 GB each — memory does not pool.** Every Route C model spec records its single-device VRAM requirement and a fits-one-T4 verdict. LTX-Video 2B (~12 GB) and Wan2.1-1.3B (~8 GB) fit one T4; Wan2.2 TI2V-5B (≥24 GB, E1) does not — offload configs are untested theory for us | Model-parallel setup is not written or assumed anywhere in this package | E2 (corroborated, incl. Kaggle-community documentation) + E1 model cards | CLOUD §2/§3.1/§4, VERIFICATION §4.3/T4/T5, ARCH-REV D-ADD-3 |
| A5 | Kaggle 30 GPU-h/week presented near-guaranteed | Officially **"30 hours or sometimes higher depending on demand"** — framed as a variable experimentation allowance, never guaranteed production capacity; the ledger stores observed weekly values | The quota floats with demand | E1: https://www.kaggle.com/docs/efficient-gpu-usage | CLOUD §3.1/§6, ZCIP §4, VERIFICATION §4.3 |
| A6 | Gemini TTS treated loosely as "the Gemini model" | **Exact model IDs recorded: `gemini-3.8-flash-tts` and `gemini-3.8-flash-lite-tts`** — the general flash chat model is not the TTS model | The adapter must target the right models | E1: https://aistudio.google.com/docs/models/gemini-3.8-flash-tts | HOSTED §3/§5.1, FREE §1, VERIFICATION §4.2, ROADMAP M3 |
| A7 | Free-tier data-use warning missing | **Free-tier content is marked "Used to improve our products: Yes" (E1).** Recorded as a separate axis from output rights: confidential/unpublished IP is not submitted to free-tier endpoints unless the owner accepts the risk; local LLM/TTS is the confidentiality route; new risk R-23 | Even commercially-usable outputs do not make free-tier *inputs* private | E1: same model page | HOSTED §3/§5.1, FREE §0/§5, ZCIP §2/§7, VERIFICATION §4.2/R-23 |
| A8 | Gemini TTS free listing read as indefinite | The listing carries a **"through December 31, 2026"** qualifier — added as a monitoring trigger (ZCIP §7) | Free tiers can be time-boxed | E1: same model page | HOSTED §3/§5.1, ZCIP §7, VERIFICATION §4.2 |
| A9 | "Commercial-safe" label used while rights were E3 | **Replaced with four explicit statuses** — `CLEARED` / `CONDITIONALLY_CLEARED` / `UNVERIFIED` / `PROHIBITED` — assessed across **seven separated rights layers** (code license, model weights, service terms, output rights, third-party assets, voice/likeness/consent, YouTube obligations), with binding inference prohibitions. Registry quarantine now keys on status | Access ≠ usability ≠ clearance; composite labels hid unresolved rights | Owner directive §5 | FREE §0/§2/§5, HOSTED §7, ZCIP §1, VERIFICATION §2, ADR-016 |
| A10 | YouTube AI disclosure treated as an automatic Flow consequence | **Disclosure is content-conditional**: required for realistic AI-generated/altered content; **clearly unrealistic animation/fantasy/stylised content generally does not require it**; AI-generated music as a main focus has its own consideration. Implemented as a per-scene publish-QA decision (ADR-017); SynthID provenance kept separate from the YouTube disclosure setting | Disclosure follows the content, not the provider | Owner-verified vs YouTube Help (https://support.google.com/youtube/answer/14329267, 2026-11-29) + E2 corroboration | FREE §6, HOSTED §1, ARCH-REV ADR-017, ROADMAP M5, VERIFICATION §4.9 |
| A11 | Media stack listed four overlapping tools as toolchain | **Reduced: FFmpeg CLI + ffprobe + Python required; MoviePy optional per-operation; ffmpeg-python, auto-editor, WhisperX, stable-ts, ffsubsync deferred** until demonstrated need (ADR-019) | Redundant dependencies for the first film | Owner directive §7 | FREE §1, ARCH-REV ADR-019, ROADMAP M4 |
| A12 | FFmpeg license written generically "LGPL/GPL build" | **License is build-dependent**: LGPL v2.1+ base; enabling GPL components (e.g., libx264 via `--enable-gpl`) makes the binary GPL (E1). M4 records the exact binary + `ffmpeg -version` flags | Compliance and provenance require the actual build record | E1: https://www.ffmpeg.org/legal.html | FREE §1, VERIFICATION §4.8, ADR-019 |
| A13 | YouTube API quota figures | **Confirmed as E1**: 100 `videos.insert`/day (dedicated bucket) + 100 `search.list`/day + 10,000 units/day combined for all other methods; reset midnight PT; captions.insert 400; thumbnails.set 50. Publishing approval gate preserved (production approval ≠ publish permission) | Was already substantially correct; now cited with the official source and reset detail | E1: https://developers.google.com/youtube/data/determine_quota_cost | VERIFICATION §4.7, FREE §1 |
| A14 | Orchestration left unresolved | **Recommendation delivered: LangGraph (MIT, embedded) as the M1 default** — our orchestration is embedded stateful Python logic; a second always-on service is unneeded infrastructure for film 1; native checkpoint/interrupt fit. **n8n preferable** only if visual workflow editing/integration ecosystem becomes a requirement; its Sustainable Use License permits internal self-hosted use (embedding/redistribution restriction ≠ internal-use ban). Owner retains final approval (ADR-018, D-ADD-7) | M1 needs one selected approach, not two | Owner directive §9 + E2 (n8n license guidance) | FREE §7, ARCH-REV ADR-018/§9, ROADMAP M1, VERIFICATION §2 |
| A15 | GPT-SoVITS on the critical path as a CPU production tool | **Deferred.** Official README: CPU inference RTF ≈ 0.526 on an M4-class CPU (slower than real time), GPU inference from ~6 GB VRAM (E1); neither owner machine is known to have a dedicated GPU. VS-1 voice = Kokoro narration (benchmark-gated) + optional second preset voice; **no cloned voice in VS-1**; any future cloning requires documented speaker consent — a software license grants no voice/likeness rights | Not dependable on the available hardware without a successful test; consent obligations are separate from code licensing | E1: GPT-SoVITS GitHub README | FREE §1, HOSTED §5.4, REMOTE §6.5, ARCH-REV §4/§7/ADR-015, ROADMAP M3/§3, VERIFICATION §4.6 |
| A16 | Kokoro RTF ≈ 0.32 stated as fact | Re-framed: secondary benchmarks report RTF ≈ 0.45–0.5 on 4-core CPUs, <1 GB RAM (E2); the project promises no universal RTF — **no claim accepted for our hardware until benchmark T-V measures it** on Machine A (Ryzen 5 5625U, 6C/12T, 8 GB) and Machine B (16 GB, CPU/GPU uncharacterized — **no dedicated GPU assumed**) | Benchmarks vary by runtime configuration; owner hardware is the only relevant measure | E2 benchmarks | FREE §1/§8, HOSTED §5.4/§5.5, VERIFICATION §4.6/T-V |
| A17 | Cloudflare Workers AI on the first-film critical path; "~10–40 images/day" derived from 10k Neurons/day | **Reclassified: OPTIONAL — PROGRAMMATIC IMAGE FALLBACK.** Neuron consumption is model-specific; no image-count claim without a selected, measured model. Adoption preconditions enumerated (model, eligibility, measured neuron cost, quality, commercial terms, data-use, rate limits) | Another provider merely because it has a free allowance adds a data-use surface and an unresolved rights question | E1: https://developers.cloudflare.com/workers-ai/platform/pricing + owner directive §8 | FREE §1, CLOUD §2/§3.8/§6, ZCIP §2, VERIFICATION §4.3 |

## B. Secondary-source findings (E2 — cross-checked, re-verify before reliance)

| Finding | Where used | Note |
|---|---|---|
| Failed Flow generations receive credit refunds | Recorded as E2-only; **no budget line relies on refunds**; T1 observes actual behaviour | One secondary source; not on the official credit page |
| Free-tier Flow feature set (ingredients-to-video, frames-to-video, Scenebuilder on free; >10-s clips, extension, upscaling need a plan) | HOSTED §2.3 | Corroborated across sources; T1/T2 confirm on the free tier |
| Reference/ingredients count (~10 per prompt) and last-frame chaining behaviour | REMOTE §6.3 (E2/E3) | Unchanged from v2.0; validated at T1/T2 with the real Kade reference set |
| Visible "Veo" watermark on some exports | VERIFICATION §4.1 (E2/E4) | Unchanged; checked at first export (T2) |
| n8n Sustainable Use License permits internal self-hosted use | FREE §2/§7 | Confirms the owner's point: the restriction targets embedding/redistribution, not internal use |
| Kokoro CPU benchmarks (RTF 0.45–0.5, <1 GB RAM) | HOSTED §5.4, VERIFICATION §4.6 | Bounds the expectation; T-V is the authority |

## C. Remaining assumptions (E3 — tracked, not treated as fact)

- Exact Gemini API free-tier RPD/RPM per model (visible in AI Studio; recorded at T3/adapter go-live).
- Flow reference/ingredients pricing deltas and reference-count limits (not published; T1/T2).
- Flow output commercial-rights clause set under Google's live generative-AI ToS (T7).
- Gemini/Cloudflare output commercial rights (T7).
- Udio free-tier terms (treated as unsuitable until verified).
- Kaggle/Colab availability not degraded for African regions (T4/T5).
- Any model needing >16 GB on one T4 is out of free-lane reach (multi-GPU configs untested — CC-9).

## D. Owner tests still required (none claimed passed)

T1–T7 refined (T1 now captures stills cost, refund behaviour, multi-output setting; T4 records the observed weekly quota; T5 is explicitly single-T4; T7 assigns rights statuses), plus **new T-V: the Kokoro benchmark on Machine A and Machine B**, recording machine specs, runtime config, duration, RTF, memory, quality, and concurrency practicality. Full cards: M0_VERIFICATION_RECORD §5.

## E. Decisions recommended for owner approval

| Decision | Recommendation |
|---|---|
| ① Best free hosted creative route for film 1 (D-ADD-2) | **Google Flow, Route A** — Ghana-verified (E1), 50 credits/day (E1), reference/ingredients + image-to-video fit; validated by T1–T3 before production |
| ② Best remote GPU option for experimentation (D-ADD-3) | **Kaggle** (two separate T4s, variable ~30 h/wk, no card, phone verification); Modal Starter is the future programmatic platform |
| ③ Does film 1 need remote GPU infrastructure? (D-ADD-4) | **No** — Flow covers generation if validation passes; Kaggle stays free fallback insurance; build nothing |
| ④ Include the deferred remote-compute abstraction? (D-ADD-5) | **Yes as a written contract, no as code** — REMOTE_COMPUTE_ARCHITECTURE §3–§5 with §7 triggers |
| ⑤ Exact $0 first-film production route (D-ADD-6) | REMOTE_COMPUTE_ARCHITECTURE §6.0 stage-by-stage route + §6.4 computed budget — **subject to T1–T7 + T-V** |
| Orchestration for M1 (D-ADD-7, now resolved) | **LangGraph default**; n8n as the documented alternative; owner retains final approval |
| 720p-class master (D-ADD-1) | Unchanged recommendation — yes |
| Card-required offers (D-ADD-8) | Decline by default; owner-executed if ever taken |

## F. Decisions already approved and preserved (not reopened)

$0-first strategy; Google Flow hybrid strategy with Route A as the human-directed creative lane; the four execution routes feeding one production data model; provider abstraction behind existing ports; hardware-independence principle P10; character registry/version freeze and reference-image continuity; asset provenance and dependency-scoped regeneration; pause-not-pay cost controls and the allowance ledger; the specified-but-deferred `RemoteComputeProvider`; human review and checksum-bound approval; private-first, approval-gated publishing; reuse-before-building conclusions in github-reuse-assessment.md; the ten foundational system capabilities listed in delta directive §12 (minimal implementation, not removal).

## G. Consistency and contradiction check — result

Pass, after fixing the following intra-package contradictions introduced by the corrections (all resolved in this pass):

1. REMOTE_COMPUTE_ARCHITECTURE §6.4 still carried the old 60–130-credit estimate → rebuilt from the E1 table (A1).
2. Route D descriptions and roadmap milestones still listed GPT-SoVITS as a critical-path adapter → deferred everywhere (A15).
3. Workers AI appeared as a default storyboard-stills dependency in FREE/CLOUD/ZCIP → optional, verification-gated everywhere (A17).
4. The old "4–8 sessions" cadence appeared in ROADMAP §3 and ARCH-REV §7 → replaced with the computed budget (A1).
5. The "commercial-safe" phrase survived in ZCIP §1.5 and VERIFICATION T7 → replaced with the four-status scheme (A9).
6. VERIFICATION §4.6 claimed "Kokoro RTF ≈ 0.32" as evidence → reframed as E2 benchmark range pending T-V (A16).
7. Cross-document evidence levels, provider classifications and rights statuses were re-aligned; terminology now matches across all eight documents.

**Deliverable set:** the seven revised documents above + this changelog + refreshed package archive (`ai-video-production-M0-package-v2.1.zip`).

**Completion condition met:** the corrected M0 package is submitted for owner review. No implementation, no accounts, no payment methods, no paid resources, no deployments, no publishing. M0 remains pending owner approval; M1 remains unauthorized until the owner explicitly approves it.

---

**Continued:** the owner's final closure pass (complete Flow visual budget incl. stills, Generation Yield metric, strengthened T-V acceptance, campaign-estimate reconciliation, final readiness assessment) is recorded in [M0_FINAL_CLOSURE_CHANGELOG.md](M0_FINAL_CLOSURE_CHANGELOG.md) — package version v2.2.
