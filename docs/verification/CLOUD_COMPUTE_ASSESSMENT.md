# CLOUD COMPUTE ASSESSMENT

**M0 Addendum — Cloud Compute, Hosted Generation and Hardware Independence (v2.1, delta-corrected)**
| | |
|---|---|
| Date prepared | 2026-11-29 (v2.1 — owner-directed delta revision; corrections listed in M0_DELTA_CHANGELOG.md) |
| Access date for all evidence | 2026-11-29 (all sources fetched or retrieved on this date) |
| v2.1 deltas | Kaggle GPU-memory assumption corrected (two separate T4 devices, no pooled 32 GB); Cloudflare Workers AI reclassified to OPTIONAL; weekly GPU quota explicitly framed as variable experimentation allowance |
| Status | Submitted for owner review — **architectural assessment only; no implementation, no accounts created, no payment methods added, no paid resources activated** |
| Parent package | ARCHITECTURE.md, PROVIDER_CONTRACTS.md, DATA_MODEL.md (M0 package v1, 2026-11-29) |
| Related addendum documents | HOSTED_GENERATION_ASSESSMENT.md, REMOTE_COMPUTE_ARCHITECTURE.md, FREE_TOOL_ASSESSMENT.md, ZERO_COST_IMPLEMENTATION_PLAN.md |

---

## 0. Evidence classification (used throughout this package)

| Class | Meaning |
|---|---|
| **E1 VERIFIED-OFFICIAL** | Confirmed this session against the provider's own documentation/pricing/help page (URL cited) |
| **E2 VERIFIED-INDIRECT** | Confirmed via reputable secondary sources cross-checked against each other; re-verify before reliance |
| **E3 UNVERIFIED-ASSUMPTION** | Plausible but not confirmed; must not be treated as fact |
| **E4 OWNER-TEST REQUIRED** | Can only be settled by the owner executing the validation plan (M0_VERIFICATION_RECORD §5) |

**Provider classification scale (per the owner's instruction):** `FREE AND PRACTICALLY USABLE` / `FREE BUT RESTRICTED` / `INTRODUCTORY CREDITS ONLY` / `PAID FALLBACK` / `UNSUITABLE`.

---

## 1. Purpose and binding constraints

The owner's machine is **not** the AI inference machine. This assessment identifies remote compute that lets the first 30–60-second action short be produced **without any mandatory expenditure and without purchasing or upgrading hardware**.

Binding constraints carried from the owner's instruction:

1. **$0 mandatory implementation expenditure.** Any paid resource requires explicit prior owner approval.
2. **No payment cards added or paid tiers activated on the owner's behalf.** Where a free offer requires a card on file (trials, student offers), it is recorded as an **owner-decision route**, never an agent action.
3. **Free-first, cloud-friendly, hardware-independent.** Local AI inference is optional.
4. **Distinguish** permanent free access, recurring allowances, introductory credits, trials and paid services — the classification scale above encodes this.
5. **Commercial-use rights are assessed separately from free access** (see HOSTED_GENERATION_ASSESSMENT §7).

---

## 2. Executive summary

| Provider | Classification | Free capacity | Card required to sign up? | Usable from Ghana? | Best use in our system | Verdict for first film |
|---|---|---|---|---|---|---|
| **Kaggle Notebooks** | FREE AND PRACTICALLY USABLE | **Two separate T4 devices, 16 GB each (not one 32 GB pool)**, ~30 GPU-h/week (variable), 12 h sessions | No (phone verification for GPU) | Yes (E2) | Open-model video/image generation experiments; Route C worker | Primary remote-GPU **experimental** fallback — experimentation allowance, not guaranteed production capacity |
| **Google Colab** | FREE BUT RESTRICTED | T4 when available; sessions up to ~12 h; dynamic, unreliable quotas | No | Yes (E2) | Secondary notebook experimentation only | Secondary; not production-critical |
| **Hugging Face ZeroGPU** | FREE BUT RESTRICTED | Shared A100 80 GB via Spaces; free daily quota is minutes-scale (guests ~2 min; free accounts ~5 min, variable) | No | Yes | Quick hosted-model trials in browser | Yes — cheap model evaluation, not batch production |
| **Modal** | FREE AND PRACTICALLY USABLE | Starter: **$30 compute credits every month**, GPUs T4→B200, per-second billing, web/scheduled functions | No card for Starter (E2; official page confirms $30 recurring) | Yes | Best future Route C platform (programmatic, cron-able); monthly allowance covers small batches | Adopt when Route C is triggered |
| **Lightning AI** | INTRODUCTORY CREDITS ONLY | ~5 credits on registration, up to 30 free credits total (~$30); T4 ~$0.55/h; 1 credit = $1; free CPU Studio restarts every 4 h | No ("No credit card" — official) | Yes | One-time exploration credit; not a recurring allowance | Optional; not relied upon |
| **RunPod** | PAID FALLBACK | None (no blanket free tier) | Payment required before use | Yes | Cheapest on-demand RTX 4090 Community ($0.34/h) if owner later approves paid | Never automatic; approval-gated |
| **GitHub Actions / Codespaces** | FREE AND PRACTICALLY USABLE (CPU) | Public repos: unlimited standard-runner minutes; private: 2,000 min/month (Free plan); Codespaces 120 core-h/month (E3 exact Codespaces figure) | No | Yes | CPU jobs: QA probes, ffprobe checks, subtitle jobs, orchestration glue | Adopt where useful; zero infra |
| **Cloudflare Workers AI** | **OPTIONAL — PROGRAMMATIC IMAGE FALLBACK** (off the VS-1 critical path) | 10,000 Neurons/day free, shared across models (E1); per-image neuron cost is model-specific — no image-count claim is made | No | Yes | Possible programmatic image/text fallback **only after** the model, measured neuron cost, quality, account access and commercial terms are verified | Optional; Flow already covers the creative route |
| **Google Cloud Free Trial** | INTRODUCTORY CREDITS ONLY | $300 trial credit / 90 days; **requires a payment card** for identity check | **Yes — excluded by binding constraint** | Yes | Vertex AI Veo 3.1 if owner ever approves paid | Excluded as agent action; owner-decision only |
| **vast.ai** | PAID FALLBACK | None | Yes | Yes | Cheapest marketplace GPUs | Not assessed further; RunPod preferred fallback |

**Headline conclusion.** A credible $0 compute stack exists without touching the owner's machine for inference:

- **Video generation without any GPU:** Google Flow free tier (50 credits/day, Ghana-verified — see HOSTED_GENERATION_ASSESSMENT §2). This is the first film's primary route.
- **Remote GPU (only if needed):** Kaggle T4×2 (recurring weekly quota, no card) as the experimentation platform; Modal Starter ($30/month recurring, no card) as the automation-ready platform once Route C is triggered.
- **Free programmatic auxiliaries:** Gemini API free tier (text + TTS + transcription free), Cloudflare Workers AI (10k Neurons/day), GitHub Actions (CPU).

---

## 3. Provider assessments

### 3.1 Kaggle Notebooks — FREE AND PRACTICALLY USABLE

**What it is.** Browser notebooks with free GPU/TPU; the most reliable recurring free GPU for this project.

**Verified facts.**
- GPU quota is **~30 hours per week** — officially "30 hours or sometimes higher depending on demand and resources" (E1: https://www.kaggle.com/docs/efficient-gpu-usage). **This is a variable, demand-dependent allowance: an experimentation budget, not guaranteed production capacity.** Weekly reset.
- **12-hour execution limit** for CPU/GPU sessions (9 h TPU); **20 GB auto-saved** working disk at `/kaggle/working` (E1: https://www.kaggle.com/docs/notebooks).
- Hardware: **two separate NVIDIA T4 devices with 16 GB of memory each** on the GPU option (E2, corroborated; E1-consistent). **They are two distinct cards — their memory does not combine into a single 32 GB allocation for a model.** Code written for one GPU uses one of them; using both requires deliberate multi-GPU/model-parallel configuration, which we have not written and do not assume. Every Route C model spec must therefore record its **single-device VRAM requirement** and a fits-one-T4 verdict (§4).
- GPU access requires **phone-number verification** (E2, corroborated by Kaggle discussion threads; verification failures occasionally reported — E3 risk).
- Sessions are interruptible: platform maintenance can kill a session mid-run and **charge the quota** (E2: user reports; Kaggle staff acknowledge rare events). Checkpointing inside long jobs is mandatory.
- No credit card anywhere in the flow; account signup is email + phone verification (E2).

**Fit for our job classes.**
- Single-T4 fit is the binding constraint. **LTX-Video 2B distilled** (~12 GB VRAM at FP16 for 25 frames at 768×512 — E2) and **Wan2.1-1.3B** (~8 GB — E2) fit **one T4** and are realistic workloads. **Wan2.2 TI2V-5B** officially wants ≥24 GB (E1: HF model card) — **does not fit one T4**; community 8–16 GB runs rely on block-swapping/offload configurations that are **untested theory until an owner test runs them**, and much slower when they work. Treat Wan2.2-5B on Kaggle as single-shot experiments only.
- 30 h/week ≈ at most ~6–10 five-second clips per week with the fast distilled model, *if* the full quota is actually granted that week; the quota floats with demand, so plan the fallback lane around a lower effective figure.
- Not programmatically schedulable from our FastAPI service in a first-class way (no official job API) — Route C on Kaggle is **operator-assisted** (our system prepares a job bundle; the operator pastes/runs it in a notebook; assets come back through the import pipeline). Modal is the programmatic route.

**Safeguards specific to Kaggle.** Session wall-clock cap 12 h; save checkpoints every generation; download artifacts immediately (working disk is not durable storage); never store credentials in the notebook; weekly quota tracked in the allowance ledger (ZERO_COST_IMPLEMENTATION_PLAN §4).

### 3.2 Google Colab — FREE BUT RESTRICTED

**Verified facts.** Free tier provides GPU access with **dynamic availability**; sessions up to ~12 h; idle timeouts; "usage limits" messages after sustained GPU use; GPU model varies and access can be revoked temporarily (E2: Modal's comparative page — Google-described behaviour; plus widely corroborated community reports).

**Why restricted.** Google's own terms frame free Colab as education/experimentation, not production compute; sustained video-model generation is exactly the pattern that triggers throttling (E2). One secondary source reports free-tier blocking of some diffusion workloads (E3 — single low-quality source, unconfirmed).

**Verdict.** Secondary experimentation platform. Never a production dependency; never relied upon for a shot that has a deadline. No card required (E1-grade confidence from Google account requirements).

### 3.3 Hugging Face ZeroGPU — FREE BUT RESTRICTED

**Verified facts.**
- ZeroGPU Spaces share **NVIDIA A100 80 GB** instances; usable free by all logged-in users (E1: https://huggingface.co/docs/hub/en/spaces-zerogpu).
- Free daily quota is **minutes-scale and variable** (~5 min/day commonly reported; guests ~2 min/day); quota resets 24 h after first use (E1 for mechanics; E2 for magnitudes). PRO subscribers get materially higher quota; PRO can also buy GPU time at $1 per 10 minutes (E1).
- Not every Space is ZeroGPU; hosted model choice is bounded by what Space owners deploy.

**Fit.** Excellent for **evaluating candidate models in a browser in minutes** (e.g., try LTX-Video or Wan Spaces before committing Kaggle hours), and for one-off asset touches. Not suitable for batch clip production (quota is minutes of A100 time/day).

### 3.4 Modal — FREE AND PRACTICALLY USABLE (best future Route C platform)

**Verified facts.**
- Starter plan: **$30 of compute credits every month**, no monthly fee (E1: https://modal.com/pricing — "Starter has no monthly fee and includes $30 of compute (GPUs, CPUs, Memory) per month").
- GPU catalogue: T4, L4, A10, L40S, A100 variants, RTX PRO 6000, H100, H200, B200, B300 (E1: Modal's own GPU documentation, quoted in their comparative page).
- Per-second billing; scales to zero; idle billed only during the keep-alive window (~60 s default) (E1/E2).
- Starter limits: 10 GPU concurrency; scheduled (cron) and web functions included but limited; persistent volumes for model weights; Python/TypeScript/Go SDKs (E1/E2 — container-count figure varies between official snippets: "250 containers" vs "100 containers"; treat as E2).
- Indicative rates (E2, Nov 2026): L4 ≈ $0.80/h → **$30 buys ~37 L4-hours/month**; T4 cheaper; H100 ≈ $3.95/h.
- No credit card required for Starter (E2: multiple corroborating sources; signup via email/GitHub).

**Fit.** This is what Route C should graduate to when it is triggered: our FastAPI service submits a Python function; Modal provisions the GPU, runs the generation worker, streams status, scales to zero. Persistent volumes hold model weights so they download once (the dominant cost of small jobs). $30/month is a **recurring free allowance**, not an introductory credit — but using it is still a free-tier action requiring no card.

**Caveat.** First-generation of a job downloads the model (multi-GB) into the container; with persistent volumes this is amortized. Budget a few dollars' worth of the monthly allowance for warm-up.

### 3.5 Lightning AI — INTRODUCTORY CREDITS ONLY

**Verified facts.**
- Official pricing page: "No credit card. No commitments." Free tier: **5 credits on registration**, up to **30 free credits** in total (~$30 equivalent, ≈ 50 GPU-hours on interruptible machines); credits expire after 12 months (E1: https://lightning.ai/pricing).
- 1 Lightning credit = $1 (E1: https://lightning.ai/docs/platform/overview/faq/billing). T4 ≈ $0.55/h (E2). Free CPU Studio restarts every 4 h (E2).
- Storage billed at $0.10/GB/month (E1 billing FAQ) — storage quietly consumes the free credits if left attached.

**Why not a primary.** The free allowance is **one-time, not recurring**. Useful once for a hands-on GPU exploration session; not a sustainable production allowance. If used, treat it as a 30-credit experiment budget and detach storage afterwards.

### 3.6 RunPod — PAID FALLBACK

**Verified facts.**
- No blanket free tier: "You add funds and pay for metered resources" (E2 summarizing the live pricing page; E1: https://www.runpod.io/pricing). Startup-program credits are conditional application-based programs, not a self-serve free tier (E2).
- Rates (E1/E2, Nov 2026): RTX 4090 **$0.89/h Secure, $0.34/h Community**; A100 SXM $2.19/h Secure / $1.39/h Community; H100 PCIe $2.89/h Secure. Serverless Flex ~$1.34/h equivalent for RTX 4090.
- **Billing traps (E2, documented by RunPod's own docs and user reports):** stopped pods keep volume disk at $0.20/GB/month (double the running rate); network volumes $0.07/GB/month survive termination but are locked to one datacenter; **zero balance terminates pods without network volumes — data loss**; container disk wiped on stop/edit; serverless bills cold start + idle.

**Safeguards if ever approved.** Prepaid small top-ups only; auto-pay off; network volume for anything long-lived; terminate (don't stop) pods; job-level wall-clock cap; never enable as automatic fallback (ZERO_COST_IMPLEMENTATION_PLAN §5).

### 3.7 GitHub Actions / Codespaces — FREE AND PRACTICALLY USABLE (CPU only)

**Verified facts.**
- Standard GitHub-hosted runners are **free for public repositories**; private repos on the Free plan include **2,000 Actions minutes/month** (E1: https://docs.github.com/billing/managing-billing-for-github-actions/about-billing-for-github-actions; https://github.com/pricing).
- Standard Linux runner: 4 vCPU / 16 GB RAM (E2). No GPU on free runners.
- Codespaces free allowance: 120 core-hours/month (E3 — widely quoted; verify at use).

**Fit.** CPU jobs only: ffprobe-based QA probes, subtitle extraction/validation, thumbnail generation, checksum/manifest verification, scheduled health checks. The production database and media stay on the owner's host (or, if the host is too weak, this remains a documented future option — DATA_MODEL/ARCHITECTURE unchanged).

### 3.8 Cloudflare Workers AI — OPTIONAL — PROGRAMMATIC IMAGE FALLBACK (reclassified)

**Why reclassified.** The v2.0 assessment put Workers AI on the first-film critical path for storyboard stills and translated the 10,000 Neurons/day allowance into "~10–40 images/day". Both moves are withdrawn: Flow already provides the primary creative image route, and neuron consumption is model-specific, so no image-count claim is valid without a selected model and a measured cost. Introducing a second image provider for a film that does not need one adds a data-use surface and an unresolved rights question.

**Verified facts (unchanged).**
- Free allocation: **10,000 Neurons/day**, shared across all models; Workers Free plan; paid reference $0.011 per 1,000 Neurons (E1: https://developers.cloudflare.com/workers-ai/platform/pricing).
- 50+ models on the free tier including large LLMs and text-to-image models (E2); **no credit card required** (E2).

**Adoption preconditions (all required before any use):** exact selected text-to-image model identified; actual free-tier eligibility for that model confirmed; **measured or officially documented neuron consumption for that model**; practical image output quality assessed; commercial-use terms checked (rights status `UNVERIFIED`); data-use implications recorded; API integration and rate-limit behaviour observed.

**Fit if ever adopted.** Route B backup for programmatic image generation (texture plates, batch variants) when Flow image capacity is genuinely insufficient — a demonstrated-requirement adoption, not a default.

### 3.9 Google Cloud Free Trial — INTRODUCTORY CREDITS ONLY (excluded as agent action)

$300 welcome credit over 90 days on Google Cloud (E1: https://docs.cloud.google.com/free/docs/free-cloud-features). This would unlock **Vertex AI Veo 3.1** — the enterprise video route. However, the trial **requires a payment card** for identity validation. Per the binding constraint (no cards added by the agent), this route is recorded as an **owner-decision option only**, and its use would still be a paid-resource activation requiring explicit approval. It is not part of the $0 plan.

---

## 4. GPU sizing vs. our candidate open models (v2.1: single-device fit is the rule)

**Binding clarification: Kaggle's two T4s are separate 16 GB devices. Their memory does not pool into 32 GB. A model must fit on one T4 unless deliberate multi-GPU configuration is written, configured and tested — which is out of scope for VS-1 and not assumed anywhere in this package.**

| Model | License (verified in github-reuse-assessment.md) | VRAM need (official/community) | Fits ONE T4 (16 GB)? | Multi-GPU status | Kaggle verdict | Modal L4/A10 (24 GB) |
|---|---|---|---|---|---|---|
| **LTX-Video 2B distilled** | LTXV Open RAIL-M / community (free <$10M rev) | ~12 GB FP16 @ 768×512/25f (E2) | **Yes** | Not needed | **Primary workhorse** (owner test T5 confirms end-to-end) | Yes, faster |
| **Wan2.1-1.3B** | Apache-2.0 | ~8 GB (E2) | **Yes** | Not needed | Yes | Yes |
| **Wan2.2 TI2V-5B** | Apache-2.0 | ≥24 GB official (E1); 8–16 GB with block-swapping offload at much slower speeds (E2 — **untested theory for us**) | **No** (single device) | None configured; offload is the only path and is untested | Single-shot experiments only | Comfortable; ~9 min per 5 s 720p clip on 4090-class (E1) |
| **Wan2.2 A14B** | Apache-2.0 | 65–80 GB (E2) | No | Would require multi-GPU beyond free lanes | No | No (needs A100/H100 — beyond free allowances) |

**Conclusion.** The T4 class covers the fast open models needed for a first film if Route C is ever needed. 720p output with a latent/FFmpeg upscale pass is the realistic envelope; 1080p-native open-model generation stays out of free reach.

---

## 5. Interruption, persistence and cleanup behaviour (addendum §3C/§4 requirements)

| Platform | Interruption behaviour | Persistence | Cleanup risk |
|---|---|---|---|
| Kaggle | Session killed at 12 h or by maintenance; quota consumed for partial work | `/kaggle/working` 20 GB, auto-saved but not durable | Low — nothing bills after session ends; artifacts must be downloaded before session loss |
| Colab | Idle timeouts, usage-limit lockouts | Drive mount (15 GB free) | Low |
| ZeroGPU | Quota exhaustion mid-generation | None (browser results) | None |
| Modal | Scales to zero after keep-alive; retries per function config | Persistent volumes (billed against credits) | Medium — volumes consume allowance; deleted when unused volume removed |
| Lightning | Free CPU Studio restarts every 4 h; GPU interruptible machines can be preempted | Studio storage billed $0.10/GB/mo against credits | Medium — detach storage after use |
| RunPod | Community hosts can reclaim machines mid-run | Volume disk bills while stopped | **High** — documented data loss at zero balance; terminate-pods discipline required |

---

## 6. Recommended compute policy for M0/M1

1. **Do not provision anything now.** The first film's primary generation route (Flow, Route A) needs no GPU at all.
2. **Kaggle** is the approved free **experimentation** platform for Route C exploration (model capability tests for LTX-Video 2B / Wan2.1-1.3B, single-T4 configurations only), subject to the owner's validation plan T4–T6 (M0_VERIFICATION_RECORD §5). Its weekly quota is variable and must be tracked in the allowance ledger as an observed value, never assumed at 30 h.
3. **Modal Starter** is pre-approved *as a design target* for the future Route C adapter — but no account, function or volume is created until the Route C trigger fires (REMOTE_COMPUTE_ARCHITECTURE §7) and the owner approves it.
4. **RunPod/vast.ai/Google Cloud trial** are recorded as PAID FALLBACK / INTRODUCTORY options requiring explicit owner approval and manual owner execution.
5. **GitHub Actions** may be adopted at M1 for CPU-only CI/QA jobs at zero cost; public-repo visibility decision belongs to the owner (code is private-by-default; 2,000 min/month is ample).
6. **Cloudflare Workers AI** is not adopted by default. It stays an optional, verification-gated fallback (§3.8) — Flow covers the first film's image needs.

---

## 7. Unresolved assumptions register (compute)

| # | Assumption | Class | Resolution path |
|---|---|---|---|
| CC-1 | Kaggle GPU access works from a Ghana-based account after phone verification | E4 | Owner test T4 |
| CC-2 | Kaggle T4 can run LTX-Video 2B distilled end-to-end within a 12 h session, with model download + output transfer fitting free quotas | E4 | Owner test T5 |
| CC-3 | Modal Starter signup truly requires no card and the $30 credit recurs monthly | E2 | Confirm at account creation (owner-initiated, when triggered) |
| CC-4 | GitHub Codespaces free allowance is 120 core-h/month | E3 | Check GitHub docs before adoption |
| CC-5 | *(if the optional route is pursued)* Cloudflare Workers AI free tier covers a specific text-to-image model at a measured neuron cost with acceptable output quality | E3/E4 | Measure per-model consumption before any adoption — no image-count estimates without it |
| CC-6 | Lightning AI's 30-credit signup offer is still active at signup time | E2 | Check at signup; non-critical |
| CC-7 | Kaggle/Colab availability is not degraded for African regions relative to global | E3 | Owner test T4/T5 |
| CC-8 | Weekly Kaggle quota actually granted in a given week (floats with demand; may be below 30 h) | E4 | Recorded from the notebook UI at T4; ledger stores observed values |
| CC-9 | Any model needing >16 GB on one T4 is out of free-lane reach (multi-GPU configs untested) | E3 (per §4) | Only revisit if Route C is triggered and a tested config exists |

---

*End of assessment. Decisions requested from the owner are consolidated in M0_ARCHITECTURE_REVISION.md §9.*
