# HOSTED GENERATION ASSESSMENT

**M0 Addendum — Cloud Compute, Hosted Generation and Hardware Independence (v2.2, final closure pass)**
| | |
|---|---|
| Date prepared | 2026-11-29 (v2.1 delta revision; v2.2 final closure pass the same day — corrections listed in M0_FINAL_CLOSURE_CHANGELOG.md) |
| Access date for all evidence | 2026-11-29 |
| Status | Submitted for owner review — assessment only; no accounts created, no generations executed, no subscriptions started |
| Scope | Route A (hosted creative generation, human-directed) and Route B (free hosted programmatic generation). Compute platforms are covered in CLOUD_COMPUTE_ASSESSMENT.md; the execution architecture is in REMOTE_COMPUTE_ARCHITECTURE.md |
| v2.1 deltas | Official Flow credit table recorded (E1); Flow capacity math recomputed; Gemini TTS data-use warning added; voice critical path simplified; rights statuses replace the "commercial-safe" shorthand; YouTube disclosure made content-conditional |
| v2.2 deltas | §2.5 campaign arithmetic reconciled to the one canonical budget (stills included); §5.5 T-V acceptance criteria strengthened; HG-1 stills-cost item now carries the exact T1 measurement procedure |

Evidence classes **E1 VERIFIED-OFFICIAL / E2 VERIFIED-INDIRECT / E3 UNVERIFIED-ASSUMPTION / E4 OWNER-TEST REQUIRED** are defined in CLOUD_COMPUTE_ASSESSMENT §0. Rights statuses (`CLEARED` / `CONDITIONALLY_CLEARED` / `UNVERIFIED` / `PROHIBITED`) are defined in FREE_TOOL_ASSESSMENT §0.

---

## 1. Executive summary

| Service | Classification | Free tier | Commercial use on free tier? | Role in first film |
|---|---|---|---|---|
| **Google Flow** (browser creative studio) | **FREE AND PRACTICALLY USABLE** | 50 credits/day (E1); video blocked at peak hours (~2–5 PM UTC) for non-subscribers; images + Flow Agent remain available in the window | Rights status `UNVERIFIED` (E3) pending T7 — SynthID watermarking; YouTube disclosure decided per content, not per provider | Primary video + keyframe-image route |
| **Gemini API free tier** (programmatic) | FREE AND PRACTICALLY USABLE (text/TTS/transcribe only) | Text models, **TTS (`gemini-3.8-flash-tts`, `gemini-3.8-flash-lite-tts` — exact model IDs, E1)** and transcription free with limits; video and image generation NOT in free tier. **Free-tier content is marked "Used to improve our products: Yes" (E1)** — do not submit confidential or unpublished IP | Rights status `UNVERIFIED` (E3); data-use caveat accepted by owner decision | Script, optional dialogue TTS, subtitle alignment fallback |
| **Cloudflare Workers AI** | **OPTIONAL — PROGRAMMATIC IMAGE FALLBACK** (reclassified; not on the VS-1 critical path) | 10,000 Neurons/day (E1) | Rights status `UNVERIFIED` (E3) | Adopt only after the selected model, its measured neuron cost, output quality and terms are verified (§4.1) |
| **Fish Audio (hosted)** | FREE BUT RESTRICTED | Platform free plan is **non-commercial** (E1); API `s2.1-pro-free` model callable without credits | Platform free = `PROHIBITED` for monetized use (E1). API free-model rights = `UNVERIFIED` (E3) | Development/testing only |
| **ElevenLabs** | **UNSUITABLE** (free plan) | 10,000 credits/month (~6–10 min) | **Free plan carries no commercial license** (E1, official) → `PROHIBITED` | Rejected for monetized content; paid tier = owner-approved option |
| **Suno** | **UNSUITABLE** (free plan) | Daily song credits | **Free-plan songs are non-commercial, cannot be monetized** (E1, official) → `PROHIBITED` | Rejected; use YouTube Audio Library |
| **YouTube Audio Library** | FREE AND PRACTICALLY USABLE | Copyright-safe music + SFX, YPP-monetizable | `CLEARED`/`CONDITIONALLY_CLEARED` **per track** — license + attribution flag recorded per asset (E1) | Primary music/SFX source |

**Rule encoded from the owner's instruction (unchanged):** *a free browser interface does not imply a free API, a free API does not imply commercial rights, and an open-source license does not imply voice/likeness consent.* Every service below separates access, quota, and licensing.

---

## 2. Google Flow — deep assessment (Route A anchor)

### 2.1 Regional availability — VERIFIED for Ghana (unchanged)

- Google's official supported-countries list for Flow **includes Ghana** (E1: https://support.google.com/flow/answer/16353544). Users must be 18+ (E1).
- Flow/Veo availability "in more than 140 countries and territories" (E2). Practical registration: personal Google account; no payment method in the free-tier flow (E2).

### 2.2 Free credits and limits — VERIFIED-OFFICIAL (v2.1: per-model cost table now recorded)

From the official credit-management page (E1: https://support.google.com/flow/answer/16526234, accessed 2026-11-29):

- **50 Google Flow credits per day with or without a subscription.** Daily credits do not roll over; refresh is triggered by the first generation.
- **Peak-hour restriction for non-subscribers:** "During peak hours, roughly 2 PM to 5 PM UTC, you may not be able to generate videos without a subscription. You can still generate images and use the Flow Agent."
- **Per-model credit costs (E1, official table):**

| Model / feature | Eligibility | Cost per generation |
|---|---|---|
| **Veo 3.1 Lite** — 4 s, 6 s, or 8 s video @ 720p | All users | **10 credits** (Ultra subscribers: 5) |
| **Omni Flash 1.2** — videos up to 10 s | All users | **1 credit/s @ 360p; 3 credits/s @ 720p** → an 8-s 720p generation = **24 credits** |
| Omni Flash 1.2 — 11–15 s videos, extension | Plus/Pro/Ultra only | Base rate to 10 s, then 2 (360p) / 6 (720p) credits per extra second |
| Upscale to 720p/1080p | Plus/Pro/Ultra only | 0 credits for 1–10 s |
| Upscale to 4K | Ultra only | 50 credits (1–10 s) |
| Veo 3.1 Fast (4/6/8 s) | Retiring 2026-12-05 | 20 credits (non-Ultra) |
| Veo 3.1 Quality (8 s) | Retiring 2026-12-05 | 100 credits |
| **Omni Flash 1.1** @ 720p — 4/6/8/10 s | **Retiring 2026-12-05** | 7 / 10 / **12 (8 s)** / 15 credits |
| Omni Flash 1.1 @ 360p | Retiring | 4 / 5 / 6 / 7 credits |
| Omni Flash 1.1 — edit of uploaded/generated video | Retiring | 40 credits |
| Veo 3.1 Lite — Lower Priority mode | Ultra 20x / family managers only | 0 credits |

- **Billing unit (E1):** costs are **per generation, not per request** — "a single request may generate 2 videos." Our ledger must count generations, and the operator must disable multi-output per request when planning the daily budget.
- **What the page does not publish (E4, owner test T1):** any credit cost for **image generation** (the credit page lists video and upscale costs only; one secondary source claims images are free on Flow — E2, unconfirmed). **v2.2: this is no longer left open — T1 measures the per-image cost exactly** (credit balance before/after image generations; procedure in M0_VERIFICATION_RECORD §5 T1) **and the campaign budget's still-image lines (character references + keyframes, 8–12 approved stills, 12–16 image generations if paid) are computed from the measured value** (REMOTE_COMPUTE_ARCHITECTURE §6.4 scenario table). Also unpublished: **failed-generation refunds** (one secondary source claims Google returns credits for failures — E2, unconfirmed; no budget relies on it); reference-image/ingredients pricing deltas (none listed).
- **Model volatility (feeds R-01):** the same official page lists Veo 3.1 Lite under the current section **and** under a "Retiring Google Flow Model Credit Costs" section; Veo Extend was retired 2026-11-05; Omni Flash 1.1 retires 2026-12-05. Costs are "subject to change at any time" (E1) — the authoritative surface remains the in-app Settings panel (T1 reads it before production).
- Subscription uplift (E1 same page): Plus +200/mo, Pro +1,000/mo, Ultra +10,000/+25,000/mo; monthly credits do not roll over. Prices "may vary by market" — Ghana-local pricing E4.

### 2.3 Capabilities relevant to the first film (v2.1 refined)

- **Free-tier feature set (E2, corroborated):** Omni Flash 1.2 up to 10 s, Veo 3.1 Lite, Nano Banana images, Flow Agent, text-to-video, **frames-to-video, ingredients-to-video (reference images), video-to-video editing, Scenebuilder**. Requiring a plan: clips > 10 s, video extension, upscaling, custom Flow tools.
- Modes: text-to-video, **image-to-video (start frame; start+end frames)**, **ingredients/reference mode** for character/scene anchoring (count of supported references per prompt — E3), last-frame chaining (E2/E3). These are the modes our continuity strategy depends on; T1/T2 must confirm reference-mode behaviour on the free tier.
- Export: free tier native ceiling **720p** (E1: 1080p upscale is a subscriber feature at 0 extra credits; 4K Ultra-only at 50 credits). Visible "Veo" watermark presence on free exports — E3/E4, check at first export (T2). SynthID invisible watermarking — E2 (Google practice).

### 2.4 Commercial-use terms — unchanged, explicitly unresolved

- Flow outputs are governed by Google's generative-AI terms; the precise current clause set (training-on-inputs, output licensing, attribution) was not fetched verbatim this session — **E3; rights status `UNVERIFIED`**. Owner test T7 (licensing audit) must confirm against Google's live ToS before monetization. Free access is not commercial clearance.
- Independently true regardless: YouTube Audio Library music/SFX is monetization-safe per track (E1), and our scripts/voices/assembly add original work.

### 2.5 Classification and role (v2.1: corrected capacity math)

**FREE AND PRACTICALLY USABLE.** Route A anchor for the first film, with the honest arithmetic:

- **Veo 3.1 Lite @ 720p is the budget-primary model**: 10 credits per 4/6/8-s clip → **5 clips/day maximum** on the 50-credit allowance.
- **Omni Flash 1.2 @ 720p costs 24 credits per 8-s clip → 2 clips/day maximum.** (The 12-credit 8-s figure belongs to **Omni Flash 1.1, which retires 2026-12-05** and must not be planned against.)
- Six 8-s clips therefore cost ≥ 60 credits (Lite, zero retries) → **a hard 2-day floor even with perfect generations**. The reconciled campaign envelope (v2.2, identical across the package — REMOTE_COMPUTE_ARCHITECTURE §6.4): **6 initial + 4 retry + 2 contingency = max 12 generations = 120 credits**, plus the still-image budget lines (8–12 approved stills; per-image cost E4, measured at T1) → **2 generation days planned, 3 with contingency, 3–6 calendar days typical including review and waiting**. The v2.0 phrasing "six 8-s clips + stills + retries across 4–8 sessions" is withdrawn as an underestimate of the floor and an overestimate of daily throughput; the v2.1 "100–140 credits ≈ 3 production days" figure is replaced by the canonical envelope above.
- Sessions are scheduled **outside the 2–5 PM UTC peak block** (the owner's timezone, Africa/Accra, is UTC+0, so the block is 2–5 PM local); stills/Agent work can fill the window.
- 720p ceiling shapes the VS-1 master-resolution decision (D-ADD-1, unchanged).

---

## 3. Gemini API free tier — Route B assessment (programmatic)

All from the official pricing page (E1: https://aistudio.google.com/docs/pricing) and model page (E1: https://aistudio.google.com/docs/models/gemini-3.8-flash-tts), accessed 2026-11-29:

| Capability | Free tier? | Detail |
|---|---|---|
| Text (script drafting, scene planning, metadata) | **Yes** | `gemini-3.8-flash`, `gemini-3.6-flash`, `gemini-3.5-flash-lite` and others marked "Free of charge"; exact RPD/RPM per model not printed on the rate-limits page this session (visible in AI Studio) — E3 for exact numbers |
| **TTS** | **Yes** | **Exact model IDs: `gemini-3.8-flash-tts` and `gemini-3.8-flash-lite-tts`** — the general `gemini-3.8-flash` chat model is not the TTS model (E1). The TTS model page states free of charge with a **"through December 31, 2026"** qualifier on the listing — record as a monitoring trigger; re-verify at adapter go-live. **Data-use warning (E1): the model page marks free-tier content "Used to improve our products: Yes"** — unpublished scripts, original story concepts and other confidential material should not be submitted to free-tier endpoints unless the owner accepts that risk; the local LLM fallback (Ollama + Qwen3-8B) is the confidentiality route |
| Transcription/alignment (ASR) | **Yes** | `gemini-3.5-transcribe` free of charge (E1) — hosted alignment fallback; same data-use caution applies to free-tier audio |
| **Video generation** | **No** | `gemini-omni-1.2-flash` / `gemini-omni-1.1-flash`: "Not available" on Free Tier (E1) |
| **Image generation** | **No** | `gemini-nano-banana-2.1`, `gemini-3.1-flash-image`: "Not available" on Free Tier (E1) |

**Paid reference prices (owner-approved options only; E1):** omni-1.2 ≈ $0.07/s @ 720p; omni-1.1 routes to 1.2 from 2026-12-03; nano-banana-2.1 ≈ $0.0336 per 1K image. An all-API automated 48 s film ≈ $3.40 + retries — cheap but still paid, behind the approval gate.

**Rights:** outputs under Google API terms — `UNVERIFIED` (E3) pending T7. **Data-use is verified (E1) and is a separate axis from output rights:** even if outputs are commercially usable, *inputs* (our scripts) may be used for product improvement on the free tier. This is recorded as an owner risk-acceptance decision, defaulting to "keep sensitive material local".

**Subscription-credit bridge (E1 pointer, unchanged):** Google AI Pro/Ultra memberships include claimable monthly Gemini API credits in AI Studio. Owner-decision bridge, not an agent action.

---

## 4. Other hosted image/text generation (Route B alternatives)

### 4.1 Cloudflare Workers AI — RECLASSIFIED: OPTIONAL — PROGRAMMATIC IMAGE FALLBACK

The v2.0 assessment placed Workers AI on the first-film critical path for storyboard stills and derived "~10–40 images/day" from the 10,000 Neurons/day allowance. Both are withdrawn:

- 10,000 Neurons/day free, $0.011 per 1,000 Neurons paid reference (E1: https://developers.cloudflare.com/workers-ai/platform/pricing); no card required (E2).
- **Neuron consumption is model-specific.** No image-count estimate is valid without selecting a specific text-to-image model and measuring its documented/measured neuron cost. The 10k/day allowance therefore does not imply a guaranteed image count.
- **Adoption preconditions (all required before use):** exact selected model identified; free-tier eligibility for that model confirmed; neuron consumption per image measured; output quality assessed against storyboard needs; commercial-use terms checked (rights status currently `UNVERIFIED`); data-use implications recorded; rate-limit behaviour observed.
- Flow already provides the primary creative image route. Workers AI stays documented as a *possible* programmatic fallback, not a dependency. Removing it from the critical path removes a provider, a data-use surface, and a rights question from the first film.

### 4.2 Hugging Face Spaces (ZeroGPU-hosted community models) — unchanged

Minutes-scale daily A100 quota free; use for evaluating candidate models in the browser before committing Kaggle hours. Per-Space model license must be checked per model. Not a production source.

---

## 5. Hosted and local voice generation (v2.1: critical path simplified)

### 5.1 Gemini 3.8 Flash TTS (free tier) — exact model IDs recorded

- **`gemini-3.8-flash-tts` / `gemini-3.8-flash-lite-tts`** are the free-tier TTS models (E1). Multi-speaker/style-capable; matches our `SpeechRequest` contract (PROVIDER_CONTRACTS §5) via a new adapter.
- **Free-of-charge listing carries a "through December 31, 2026" qualifier (E1)** — re-verify before M3 adapter go-live.
- **Data-use (E1): free-tier content marked "Used to improve our products: Yes."** Consequence: character dialogue lines derived from the (original) script go to a provider that may retain them for product improvement. For VS-1 dialogue this is likely acceptable, but it is an owner risk decision, recorded; local TTS is the zero-exposure route.
- Word-level timestamps: not verified for this model (E3). TimingProvider split stands — primary timing from synthesis path if timestamps are provided, else local whisper alignment.

### 5.2 Fish Audio — FREE BUT RESTRICTED (unchanged)

Platform free plan non-commercial (E1); API `s2.1-pro-free` callable without credits but its commercial rights are `UNVERIFIED` (E3). Dev/testing only. fish-speech weights CC-BY-NC-SA — not for the film.

### 5.3 ElevenLabs — UNSUITABLE (free plan, unchanged)

Official: free plan carries no commercial license (E1). Excluded from the $0 commercial route.

### 5.4 Local open-source voice (Route D) — v2.1 critical path

| Role | Tool | Status | Evidence |
|---|---|---|---|
| **Narration (primary candidate)** | **Kokoro 82M** (Apache-2.0 code + weights; preset voices, no cloning) | Required, **conditional on benchmark T-V** on the actual machines. Secondary benchmarks report RTF ≈ 0.45–0.5 on 4-core CPUs and <1 GB RAM footprint (E2); the project does not promise a universal RTF (E2) — so no claim is accepted for our hardware until measured | E2 + E1 license |
| **Character dialogue (optional)** | A second Kokoro preset voice if the story needs it; or Gemini 3.8 Flash TTS free tier under the data-use caveat | Optional | — |
| **Voice cloning** | **GPT-SoVITS — DEFERRED (was: required character-voice dependency)** | Deferred experimentation. Official README reports CPU inference RTF ≈ 0.526 on an M4-class CPU (E1) — i.e., slower than real time even on a strong modern CPU — and recommends ≥6 GB VRAM GPUs for inference; neither owner machine is known to have a dedicated GPU. It is not presented as a dependable CPU production tool | E1 GitHub README |

**Voice-cloning rights rule (binding):** an MIT software/weights license grants no permission to clone a person's voice. Any future cloning requires documented speaker consent, rights and provenance records in the Voice Profile Registry before use. VS-1 uses no cloned voice.

### 5.5 Required benchmark record (T-V — v2.2: strengthened acceptance criteria)

The benchmark runs on Machine A (8 GB RAM, Ryzen 5 5625U, 6C/12T) and Machine B (16 GB RAM, CPU/GPU uncharacterized; **no dedicated GPU assumed**). Material: a representative **60–90 s narration divided into 4–6 segments of 15–30 s**, using the narration preset voice. Per machine, the record must capture: full machine specifications (CPU model/cores/threads, RAM, OS, Python version, runtime/backend, quantization); synthesis duration per segment and total; RTF per segment and aggregate; **measured** peak memory; audio output (format, sample rate, duration, file sizes); and a structured owner quality assessment (intelligibility / naturalness / artifacts / voice consistency).

**Pass requires all seven criteria on at least one machine — no arbitrary hardware requirements; the objective is practical usability on an existing machine:**

1. **RTF ≤ 1.0** aggregate (per-segment values recorded; a single segment above 1.0 with an aggregate pass is recorded as *marginal* and decided by the owner).
2. **Completeness** — every segment synthesizes end-to-end: no crashes, no truncation, no empty/incomplete output.
3. **Intelligibility** — every word intelligible at normal playback on ordinary speakers/headphones.
4. **Naturalness** — prosody acceptable for a narration track in a stylised action short without per-line re-takes beyond minor prompt tweaks.
5. **Voice consistency** — the same preset voice is consistent in timbre, level and pace across all segments.
6. **No severe persistent audio artifacts** — no sustained clicks, dropouts, warbling or metallic distortion; isolated, infrequent artifacts acceptable if one re-take removes them.
7. **Resources** — peak memory within the machine's capacity without unusable swapping; the machine remains practically usable during synthesis (browser/editor responsive; concurrent operations practical).

If T-V fails on both machines, narration falls back to hosted Gemini TTS (quota-bound, data-use caveat) or a lower-footprint runtime configuration — re-planned before production, not during.

---

## 6. Music and sound effects (unchanged, per-asset discipline restated)

| Source | Rights | Evidence | Verdict |
|---|---|---|---|
| **YouTube Audio Library** | Copyright-safe, YPP-monetizable; **some tracks require attribution — per-track flag** | E1: https://support.google.com/youtube/answer/3376882 | **Primary.** Each track registered with its own license + attribution text; platform-level terms never assumed uniform |
| Suno (free plan) | Non-commercial; cannot be monetized | E1 | `PROHIBITED` |
| Udio (free tier) | Same pattern assumed | E3 | `PROHIBITED` until verified otherwise |
| Pixabay / CC0 libraries | CC0-like license | E2 | Secondary SFX/music source; per-asset license captured |
| Freesound | Mixed CC0/CC-BY/NC — CC0/CC-BY only | E2 | Per-asset license capture; NC variants `PROHIBITED` |

---

## 7. Commercial-rights matrix (v2.1: explicit statuses)

| Output | Free-tier commercial use? | Conditions | Rights status |
|---|---|---|---|
| Flow video/images | **Unverified** | SynthID watermark; YouTube AI-disclosure decided per content; ToS audit at T7 | **`UNVERIFIED`** |
| Gemini API free-tier text/TTS/transcribe | **Unverified**; free-tier inputs may be used to improve Google products (E1) | T7 ToS audit; owner risk-acceptance for sensitive inputs | **`UNVERIFIED`** |
| Cloudflare Workers AI images | **Unverified** | Check terms only if adopted | **`UNVERIFIED`** |
| Fish Audio free (platform/API) | **No** for platform free plan (E1); API free model unverified | Dev/testing only | `PROHIBITED` / `UNVERIFIED` |
| ElevenLabs free | **No** (E1) | Excluded | `PROHIBITED` |
| Suno free | **No** (E1) | Excluded | `PROHIBITED` |
| YouTube Audio Library | **Yes** | Per-track attribution flag respected | `CLEARED` / `CONDITIONALLY_CLEARED` per track |
| Kokoro outputs | **Yes** | Apache-2.0; preset voices, no cloning | **`CLEARED`** |
| GPT-SoVITS outputs (deferred) | Yes under licenses | **Voice/likeness consent required** for cloned voices | `CONDITIONALLY_CLEARED` (consent-gated) |
| Wan / LTX-Video / PhotoMaker outputs | **Yes** | Model-weight licenses verified in reuse assessment; LTXV community license revenue condition | `CLEARED` / `CONDITIONALLY_CLEARED` |

**Design rule (v2.1 wording):** assets with effective rights status `UNVERIFIED` or `PROHIBITED` are quarantined to development; only `CLEARED` or `CONDITIONALLY_CLEARED`-with-conditions-met assets enter published productions. Enforced by the registry's license-metadata validation gate.

---

## 8. Route-B integrity rule (browser-free ≠ API-free) — unchanged

1. Flow is free in the browser; the equivalent Gemini API video models are paid-only (E1). Automating Flow is forbidden (ADR-004); Route B for video is inherently a paid-API route.
2. Gemini TTS is free in the API while Fish Audio platform free tier and ElevenLabs free are non-commercial — the free *programmatic* voice is Google's (with a data-use caveat), and the free *license-certain* voice is local open-source.
3. Cloudflare gives free programmatic images while Gemini's image API is paid — but capability is not adoption; Workers AI is optional pending verification.

---

## 9. Unresolved assumptions register (hosted generation, v2.1)

| # | Assumption | Class | Resolution |
|---|---|---|---|
| HG-1 | **Resolved in part:** per-model credit costs now E1-verified (Lite 10; Omni 1.2 3/s @ 720p; Omni 1.1 retiring). **Remaining:** in-app confirmation, stills per-image cost, refund behaviour. **v2.2: the stills-cost item has an exact measurement procedure (T1 steps a–d) and a computed scenario ladder; the campaign budget is complete once T1 records the value** | E4 / E3 | Owner test T1 measures the per-image cost by balance observation; record the resulting scenario row (REMOTE_COMPUTE_ARCHITECTURE §6.4) |
| HG-2 | A free (non-subscriber) Ghana account can generate video outside peak hours and export it at 720p | E4 | T1/T2 |
| HG-3 | Flow outputs may be used in monetized YouTube content under current Google ToS | E3 | T7 (ToS audit) |
| HG-4 | Visible "Veo" watermark presence/absence on free-tier exports | E4 | T2 |
| HG-5 | Gemini free-tier TTS/transcribe RPD sufficient for a film's lines (~15–25 calls); **free listing time-boxed "through 2026-12-31" (E1)** | E3 | T3; Kokoro is the no-quota fallback |
| HG-6 | Cloudflare Workers AI neuron cost per image for a selected model | E3/E4 | Only if the optional route is pursued; probe with measured consumption |
| HG-7 | Ghana-local Google AI plan pricing (only if owner considers Plus/Pro) | E3 | Check one.google.com from owner's account |
| HG-8 | Flow reference/ingredients mode supports the character-continuity workflow on the free tier (reference count limits, quality) | E4 | T1/T2 with the actual Kade reference set |
| HG-9 | Free-tier Gemini API input data-use is acceptable for VS-1's original script material | Owner decision | Recorded at T3/adapter go-live; local LLM is the confidentiality fallback |

---

*Decisions requested from the owner are consolidated in M0_ARCHITECTURE_REVISION.md §9. M1 remains unauthorized until the owner explicitly approves the corrected M0 package (v2.2).*
