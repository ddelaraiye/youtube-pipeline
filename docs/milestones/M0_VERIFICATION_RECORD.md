# M0 VERIFICATION RECORD

**Milestone:** M0 — Architecture and Environment Foundation (v2.2, final closure pass of the v2.1 delta revision incorporated)
**Date:** 2026-11-29 (v2.1 evidence re-verified and v2.2 closure corrections applied the same day; see M0_DELTA_CHANGELOG.md and M0_FINAL_CLOSURE_CHANGELOG.md)
**Verification principle:** distinguish implemented / tested / verified / partially implemented / blocked / not implemented. Never describe an untested feature as verified. Evidence classes E1–E4 per CLOUD_COMPUTE_ASSESSMENT §0; rights statuses per FREE_TOOL_ASSESSMENT §0.

---

## 1. Status legend

| Label | Meaning |
|---|---|
| VERIFIED (measured) | Directly observed in this environment during M0, with evidence |
| VERIFIED (documented, E1) | Confirmed against primary provider documentation this session, cited with URL and access date 2026-11-29 |
| VERIFIED (indirect, E2) | Confirmed via cross-checked reputable secondary sources |
| PROPOSED | Design decision awaiting owner approval |
| E3 UNVERIFIED-ASSUMPTION | Plausible, not confirmed; must not be relied on |
| E4 OWNER-TEST REQUIRED | Settled only by the owner executing §5 |
| NOT IMPLEMENTED | Correctly absent at M0 |

## 2. Blueprint §27 checklist — updated

| # | Criterion | Status | Evidence |
|---|---|---|---|
| 1 | Environment assessment | VERIFIED (build env) / PROPOSED (host probe) | ENVIRONMENT_ASSESSMENT §1; `scripts/environment_check.py` pending owner run. **v2: host no longer requires inference hardware (P10)** |
| 2 | Feasible architecture | PROPOSED | ARCHITECTURE v1 §3–§13 + M0_ARCHITECTURE_REVISION (P10, routes, fifth port deferred) |
| 3 | Initial repository structure | PROPOSED | M0 package layout + addendum document set |
| 4 | Database recommendation | PROPOSED | ADR-001 unchanged; **§9.1 `allowance_ledger` added** |
| 5 | Storage recommendation | PROPOSED | PROVIDER_CONTRACTS §7; **+ transfer-area handoff design** (REMOTE_COMPUTE_ARCHITECTURE §4.3) |
| 6 | Production state machine | PROPOSED | STATE_MACHINE v1 **+ `PAUSED_ALLOWANCE_EXHAUSTED` extension** |
| 7 | Core entity relationship model | PROPOSED | DATA_MODEL v1 + allowance ledger |
| 8 | Character Registry design | PROPOSED | Unchanged |
| 9 | Provider adapter contracts | PROPOSED | PROVIDER_CONTRACTS v1 **+ `RemoteComputeProvider` specified (deferred)** |
| 10 | Google Flow integration plan | **STRENGTHENED: VERIFIED (E1)** — Ghana in official country list; 50 free credits/day documented; peak-hour rule documented; **per-model credit table now E1-verified** (Lite 10 per 4/6/8-s; Omni Flash 1.2 3 credits/s @ 720p); per-generation billing documented; no official API (E1/E2). **v2.2: image-generation credit cost remains E4 with an exact owner measurement procedure (T1); the campaign budget now includes the still-image budget lines and the Generation Yield metric (REMOTE_COMPUTE_ARCHITECTURE §6.4/§6.4.1)** | HOSTED_GENERATION_ASSESSMENT §2; M0_VERIFICATION_RECORD v1 §4.1; REMOTE_COMPUTE_ARCHITECTURE §6.4 |
| 11 | Fish Audio integration plan | VERIFIED (E1) + PROPOSED; **demoted to dev/testing + paid option** (platform free plan is non-commercial — E1) | HOSTED_GENERATION_ASSESSMENT §5.2 |
| 12 | FFmpeg rendering approach | PROPOSED (720p profile v2); **v2.1: render stack reduced to FFmpeg CLI + ffprobe + Python (ADR-019); FFmpeg license recorded per actual binary build (E1: LGPL base; GPL when enabled)** | IMPLEMENTATION_ROADMAP M4 |
| 13 | n8n workflow boundaries | **v2.1: resolved recommendation — LangGraph (MIT, embedded) as M1 default; n8n self-hosted = documented alternative (D-ADD-7; ADR-018). Owner retains final approval** | M0_ARCHITECTURE_REVISION §8/§9; FREE_TOOL_ASSESSMENT §7 |
| 14 | Notion integration plan | PROPOSED | Unchanged |
| 15 | YouTube publishing plan | VERIFIED (E1, v1 §4.3) + PROPOSED; **v2.1: AI-disclosure is a content-conditional publish-QA decision (realistic synthetic content discloses; clearly unrealistic/stylised content generally does not); SynthID recorded separately** | v1 §4.3; FREE_TOOL_ASSESSMENT §6 |
| 16 | Security and rights plan | PROPOSED **+ four explicit rights statuses (`CLEARED`/`CONDITIONALLY_CLEARED`/`UNVERIFIED`/`PROHIBITED`) across seven separated rights layers + card prohibition + free-tier data-use warning** | ZERO_COST_IMPLEMENTATION_PLAN §1/§3; HOSTED_GENERATION_ASSESSMENT §7; FREE_TOOL_ASSESSMENT §0/§5 |
| 17 | Milestone dependency map | PROPOSED | IMPLEMENTATION_ROADMAP v2 §1 (incl. M0.5 owner tests) |
| 18 | Risk register | PROPOSED | RISK_REGISTER v1 + **R-19..R-22 additions below** |
| 19 | M0 verification record | This document | — |
| 20 | *(new)* Cloud compute assessment | PROPOSED + E1/E2 evidence | CLOUD_COMPUTE_ASSESSMENT |
| 21 | *(new)* Hosted generation assessment | PROPOSED + E1/E2 evidence | HOSTED_GENERATION_ASSESSMENT |
| 22 | *(new)* Remote compute abstraction | SPECIFIED, DEFERRED (ADR-012) | REMOTE_COMPUTE_ARCHITECTURE §3–§7 |
| 23 | *(new)* Zero-cost plan and controls | PROPOSED | ZERO_COST_IMPLEMENTATION_PLAN; **v2.2: canonical VS-1 campaign budget (stills + video, §4.10 below and REMOTE_COMPUTE_ARCHITECTURE §6.4) is the single consistent budget across the package** |

## 3. Implemented / tested status at M0 — unchanged in substance

M0 documentation package (v1 ten docs + this addendum's eight) implemented and self-reviewed; `environment_check.py` implemented, not yet run on the production host (owner action); application code NOT IMPLEMENTED by design; **no provider accounts created, no API keys requested, no payment methods added, no paid resources activated, no generations executed, nothing published**.

## 4. Addendum verification evidence (all accessed 2026-11-29)

### 4.1 Google Flow (Route A) — v2.1 evidence
- **Ghana availability — E1:** official supported-countries list includes Ghana (https://support.google.com/flow/answer/16353544); 30 African countries listed; 18+; Veo/Flow "in more than 140 countries and territories" (E2: Google One plans page).
- **Free credits — E1:** "With or without a subscription, you receive 50 Google Flow credits per day"; no rollover; refresh triggered by first generation (https://support.google.com/flow/answer/16526234). Peak-hour rule — E1, same page: video generation may be blocked ~2–5 PM UTC for non-subscribers; images and Flow Agent remain available.
- **Per-model credit costs — E1 (v2.1 upgrade from E3):** official table on the credit page: Veo 3.1 Lite 4/6/8 s @ 720p = **10 credits** (non-Ultra; Ultra 5); Omni Flash 1.2 = **1 credit/s @ 360p, 3 credits/s @ 720p** (8 s @ 720p = 24); Omni Flash 1.1 720p 4/6/8/10 s = 7/10/**12**/15 — **retiring 2026-12-05**; Veo 3.1 Fast 20 (retiring), Quality 100 (retiring); 1080p upscale subscriber-only at 0 credits; 4K Ultra-only 50 credits. **Billing is per generation, not per request — a single request may generate 2 videos (E1).**
- **Still-open Flow items (v2.2: each now has an exact measurement procedure in T1):** whether image generation consumes credits — the credit page publishes no image row (**E4**; T1 measures the per-image cost by balance observation before/after image generations and computes the stills budget from it, REMOTE_COMPUTE_ARCHITECTURE §6.4); failed-generation refunds (one secondary source claims credits are returned — E2, unconfirmed; no budget relies on it); reference/ingredients pricing deltas (not listed — E3); in-app confirmation of displayed costs (E4, T1). The official page itself lists Veo 3.1 Lite under a "Retiring" heading — model-volatility signal recorded (R-01).
- **Export — E1/E2:** 1080p upscale subscriber-only (0 extra credits); free tier ceiling 720p; 4K Ultra-only 50 credits (E1, official table). Visible "Veo" watermark reported on some exports even for paid users (E2, single support thread) — E4 check at first export. SynthID invisible watermarking — E2 (Google practice).
- **Commercial use — E3** (rights status `UNVERIFIED`; assumed permitted under Google generative-AI terms; YouTube AI-disclosure decided per content) → Owner test T7 ToS audit.

### 4.2 Gemini API free tier (Route B) — E1 (https://aistudio.google.com/docs/pricing; https://aistudio.google.com/docs/models/gemini-3.8-flash-tts)
- Free of charge: text models (`gemini-3.8-flash`, `gemini-3.6-flash`, `gemini-3.5-flash-lite`…), **TTS with exact model IDs `gemini-3.8-flash-tts` and `gemini-3.8-flash-lite-tts`** (the general flash chat model is not the TTS model), transcription (`gemini-3.5-transcribe`).
- **Data-use — E1 (v2.1 addition): the TTS model page marks free-tier content "Used to improve our products: Yes".** Consequence recorded: unpublished/confidential material is not submitted to free-tier endpoints unless the owner accepts the risk; local LLM/TTS is the confidentiality route. The TTS free listing carries a **"through December 31, 2026"** qualifier — monitoring trigger.
- **Not** free: video (`gemini-omni-1.2-flash`, `gemini-omni-1.1-flash`) and image (`gemini-nano-banana-2.1`, `gemini-3.1-flash-image`) — "Not available" on Free Tier.
- Paid reference: omni-1.2 ≈ $0.07/s @720p; omni-1.1 routes to 1.2 from 2026-12-03; nano-banana-2.1 ≈ $0.0336 per 1K image.
- Exact free-tier RPD/RPM per model — E3 (limits shown in AI Studio UI). Google AI Pro/Ultra include claimable monthly Gemini API credits (E1: https://aistudio.google.com/learn/claim-google-ai-plan-credits-in-ai-studio).

### 4.3 Compute platforms — see CLOUD_COMPUTE_ASSESSMENT §3 (E1/E2 per provider: Kaggle 30 h/wk + 12 h sessions + 20 GB working disk E1; **v2.1: two SEPARATE T4 devices, 16 GB each — no pooled 32 GB; single-device fit governs model selection; weekly quota variable with demand**; Colab dynamic/restricted E2; ZeroGPU mechanics E1 + minutes-scale quota E2; Modal $30/mo recurring E1, no-card E2; Lightning 30 credits one-time E1; RunPod paid-only with documented billing traps E1/E2; GitHub Actions 2,000 min/mo private E1; **Workers AI 10,000 Neurons/day E1 — reclassified OPTIONAL, off the VS-1 critical path**).

### 4.4 Audio licensing — E1: ElevenLabs free plan has no commercial license (https://elevenlabs.io/docs/help-center/legal/can-i-publish-the-content-i-generate-on-the-platform); Fish Audio platform free plan non-commercial, API `s2.1-pro-free` callable without credits (https://fish.audio/plan); Suno free plan non-commercial (https://help.suno.com/en/articles/9601601); **YouTube Audio Library copyright-safe and YPP-monetizable** (https://support.google.com/youtube/answer/3376882).

### 4.5 Card-required offers — E1: Google One student offer (Ghana listed) requires "adding a form of payment" and auto-converts at offer end (https://support.google.com/googleone/answer/17422238); 27-country Sub-Saharan student program (1 year Google AI Plus) covered by official Google Africa blog; trials require card validation (E2). Recorded as owner-decision routes only (ZERO_COST_IMPLEMENTATION_PLAN §3).

### 4.6 Open-model hardware figures — v2.1
- **E1 (official GitHub README):** GPT-SoVITS v2ProPlus inference RTF ≈ **0.014 (RTX 4090) / 0.028 (4060 Ti) / 0.526 (M4 CPU)** — CPU inference is slower than real time even on a strong modern CPU; GPU inference from ~6 GB VRAM. This evidence demotes GPT-SoVITS from the VS-1 critical path (ADR-015).
- **E1 (license):** Kokoro 82M code + weights Apache-2.0; preset voices, no cloning. **E2 (benchmarks):** Kokoro CPU RTF ≈ 0.45–0.5 on 4-core machines, <1 GB RAM; no universal RTF promised — **owner benchmark T-V required on Machine A (Ryzen 5 5625U, 6C/12T, 8 GB) and Machine B (16 GB, CPU/GPU uncharacterized; no dedicated GPU assumed) before narration is production-committed**.
- E1: Wan2.2 TI2V-5B ≥24 GB VRAM official (HF model card); 5 s 720p <9 min on consumer GPU (GitHub Wan2.2). E2: LTX-Video 2B ≈12 GB FP16 (768×512/25 frames — **fits one T4**); Wan2.1-1.3B ≈8 GB (**fits one T4**). Licenses for all adopted models verified in github-reuse-assessment.md.

### 4.7 YouTube publishing quota — E1 (https://developers.google.com/youtube/data/determine_quota_cost, accessed 2026-11-29): default allocation = 100 `videos.insert` calls/day in a dedicated Video Uploads bucket + 100 `search.list` calls/day in a Search bucket + **10,000 units/day combined for all other methods**; reset midnight PT; `captions.insert` 400 units; `thumbnails.set` 50 units — our per-upload publish flow ≈ 450 general units, ample.

### 4.8 FFmpeg licensing — E1 (https://www.ffmpeg.org/legal.html): FFmpeg is LGPL v2.1+ in its base configuration; **enabling GPL components (e.g., libx264 via `--enable-gpl`) makes the resulting binary GPL**. The applicable license therefore depends on the actual build. M4 records the selected binary and its `ffmpeg -version` configuration flags (ADR-019); internal use without distribution keeps either configuration compliant for our purpose.

### 4.9 YouTube AI-disclosure policy — owner-verified against YouTube Help (https://support.google.com/youtube/answer/14329267, 2026-11-29) and corroborated by secondary sources (E2): disclosure targets **realistic** AI-generated/altered content; **clearly unrealistic animation/fantasy/stylised content generally does not require disclosure**; AI-generated music as a main focus has its own disclosure consideration. Implemented as a content-level publish-QA decision (ADR-017). SynthID is separate.

### 4.10 Canonical VS-1 campaign budget — v2.2 (single consistent budget for the package)

The complete visual-generation budget, including the previously excluded still images, is defined in REMOTE_COMPUTE_ARCHITECTURE §6.4 and §6.4.1 and is **the only campaign budget quoted anywhere in this package**. Its five separated estimates (all computed, script `scripts/closure_budget_calc.py`):

1. **Total video generation credits:** 60 (zero-retry floor, 6 generations) → **120 max** (12 generations × 10 credits, Veo 3.1 Lite 8-s @ 720p).
2. **Required generation days at the actual daily allowance (50/day):** **2 planned** (100 credits = 50 + 50); **3 with contingency** (120 = 50 + 50 + 20); 2 is the mathematical floor.
3. **Calendar duration including review and waiting:** 3–6 calendar days typical, owner-paced (1 stills/curation day + 2–3 generation days + same/next-day review gaps); paid-stills scenarios may extend.
4. **Still-image costs:** two separate required budget lines — **character reference images (3–4)** and **storyboard/keyframe stills (5–8)**, total 8–12 approved stills (+ ≤4 curation re-rolls if paid = 12–16 image generations). **Per-image cost is E4 until T1 measures it**; scenario table in §6.4 (viable through ~5–10 credits/image with a longer calendar; ≥ ~10 credits/image triggers the stills-source ladder).
5. **Retry and contingency reserves:** 40 credits (4 generations, identity-shot priority) + 20 credits (2 generations, campaign-level); per-asset cap 3 generations; **Generation Yield** floor 50% (6 approved / ≤12 generations), first-attempt acceptance tracked separately — a planning assumption (E3), not experimentally demonstrated.

Until T1 records the image cost, the complete visual pipeline is **conditionally $0-feasible** — the condition list is REMOTE_COMPUTE_ARCHITECTURE §6.0.

## 5. Owner-executable validation plan (M0.5) — test cards

| # | Test | Steps | Pass criteria | Feeds |
|---|---|---|---|---|
| **T1** | Flow works for a Ghana account on the free tier — **v2.2: includes the exact image-cost measurement** | Sign in to flow.google.com; confirm region + 18+; open Settings; **(a) record the displayed per-model credit costs and compare against the E1 table; (b) record whether an image-generation row exists; (c) measure the per-image cost: note the credit balance, generate one image, re-read the balance, repeat with a second image (and once at another size/aspect if selectable) — the balance delta is the per-image cost; (d) attach reference images to a draft and confirm attachment alone changes nothing; (e) disable multi-output per request; (f) generate one 4–8 s clip outside 2–5 PM UTC; (g) note any refund behaviour on failures; (h) compute the stills budget (per-image cost × 12–16) and the full-campaign day count with the measured value (scenario table, REMOTE_COMPUTE_ARCHITECTURE §6.4)** | Video generates; video costs match the E1 table; **per-image credit cost measured (or images confirmed free) with balance evidence and recorded; reference-attachment cost observed; refund behaviour noted; the complete visual workflow (8–12 stills + 12-generation video envelope, incl. reserves) shown arithmetically to fit the 50-credit/day allowance over the planned generation days; the resulting scenario row recorded here** | HG-1 (residual), HG-2; canonical budget REMOTE_COMPUTE_ARCHITECTURE §6.4; ROADMAP §3 |
| **T2** | Export/import round-trip | Download the clip (native res); note watermark presence; import through a staging version of the asset pipeline (or manual folder + checksum) | File downloads; resolution/watermark recorded; checksum + provenance registrable | HG-3 (part), HG-4 |
| **T3** | Allowance reality | Repeat T1 next day; confirm 50-credit refresh and peak-hour block behaviour | Daily refresh observed; peak block observed/absent as documented | Ledger `units_granted` config |
| **T4** | Kaggle GPU access without payment | Create/verify Kaggle account (phone verification); start GPU notebook; **record the observed weekly quota from the UI** | 2× T4 visible **as separate devices**; quota recorded (may differ from 30 h/wk); no card anywhere | CC-1, CC-8 |
| **T5** | Model runs on T4 | Run the LTX-Video 2B distilled (or Wan2.1-1.3B) sample notebook: install diffusers, load model, generate one 3–5 s clip — **single-T4 configuration** | Generation completes within session; VRAM fits **one 16 GB device**; wall-clock recorded | CC-2; Route C feasibility |
| **T6** | Download/storage/output transfer fit | Download weights + outputs; measure sizes/times; confirm `/kaggle/working` limit behaviour | Transfer sizes within free storage; artifacts retrievable | CC-2; §4.3 design |
| **T7** | Licensing audit for monetized use | Read current Google generative-AI ToS (Flow outputs), Gemini API ToS (free-tier outputs **and the free-tier data-use clause**), Cloudflare self-serve terms, YouTube synthetic-content disclosure rules; record clause citations; **assign each planned source a rights status (`CLEARED`/`CONDITIONALLY_CLEARED`/`UNVERIFIED`)** | Each planned source classified with citation | HG-3/5/6; asset-quarantine policy |
| **T-V** | **Kokoro narration benchmark (v2.2: acceptance criteria strengthened)** | On **Machine A** (Ryzen 5 5625U, 6C/12T, 8 GB RAM) and **Machine B** (16 GB RAM, CPU/GPU uncharacterized — no dedicated GPU assumed): install Kokoro 82M; **prepare a representative 60–90 s narration passage for VS-1 divided into 4–6 segments of 15–30 s** (mirrors real production segment length); select the narration preset voice; synthesize all segments on both machines; **record per machine: full specs (CPU model/cores/threads, RAM, OS, Python version, runtime/backend e.g. onnxruntime/PyTorch, quantization), synthesis duration per segment and total, RTF per segment + aggregate, peak memory (measured, not estimated), audio output (format, sample rate, duration, file sizes), and a structured owner quality assessment (intelligibility / naturalness / artifacts / voice consistency)** | **All seven criteria must hold on at least one machine (no arbitrary hardware requirements — the objective is practical usability on an existing machine):** (1) **RTF ≤ 1.0** aggregate over the full narration (per-segment values recorded; an aggregate pass with a single segment above 1.0 is recorded as *marginal* and decided by the owner); (2) **completeness** — every segment synthesizes end-to-end without crashes, truncation or empty/incomplete output; (3) **intelligibility** — every word intelligible at normal playback on ordinary speakers/headphones; (4) **naturalness** — prosody acceptable for a narration track in a stylised action short without per-line re-takes beyond minor prompt tweaks; (5) **voice consistency** — the same preset voice sounds consistent in timbre, level and pace across all segments; (6) **no severe persistent audio artifacts** (no sustained clicks, dropouts, warbling or metallic distortion; isolated infrequent artifacts acceptable if a single re-take removes them); (7) **resources** — peak memory within the machine's capacity without unusable swapping, and the machine remains practically usable during synthesis (browser/editor stay responsive; concurrent operations practical) | Voice critical path (ADR-015); narration route confirmation; record filed per §5.5 of HOSTED_GENERATION_ASSESSMENT |

Rules: tests consume only documented free allowances; nothing is installed on the owner's machine beyond a browser; every result (PASS/FAIL + evidence) is appended to this record; a failure re-routes the plan per the fallback ladder (REMOTE_COMPUTE_ARCHITECTURE §6.8) and does not by itself authorize paid execution.

## 6. Risk register additions

| ID | Risk | L | I | Mitigation |
|---|---|---|---|---|
| R-19 | Flow free-tier terms/limits change mid-production (credits cut, peak window widened, region tightened, model retired) | Medium | High | E1-documented baseline (incl. the Lite "retiring" listing signal); allowance ledger alerts; fallback ladder; manifest route fields make re-routing data |
| R-20 | Free GPU (Kaggle/Colab) throttling or quota reduction breaks the fallback lane | Medium | Medium | Multiple free lanes (Kaggle→Colab→Modal→ZeroGPU); pause-not-pay; owner-approved paid lane as last resort |
| R-21 | Visible watermark or platform branding on generated clips conflicts with owner's creative intent | Low | Medium | Recorded at T2; route choice (Flow vs open models) is data; no watermark-removal tooling is permitted (ToS) |
| R-22 | Card-required offer (e.g., student offer) creates unwanted subscription or auto-conversion | Medium | Medium | Agent never adds cards; owner executes; cancellation date calendared at signup; approval event recorded |
| R-23 | **Free-tier Gemini API data-use ("Used to improve our products: Yes", E1) exposes unpublished scripts/story IP** | Medium | Medium | Sensitive drafts stay on the local LLM; owner records a risk decision before any free-tier submission; monitored at T3/adapter go-live |
| R-24 | **Flow model retirement (Omni 1.1 2026-12-05; Lite listed under "Retiring") invalidates budget assumptions mid-campaign** | Medium | High | T1 re-reads in-app costs before production; budget counts generations; manifest route fields re-target remaining shots; ledger alerts on cost deviations |

## 7. Assumptions register (v2 delta)

All v1 assumptions stand (§6 of v1 record). Additions: HG-1…HG-9, CC-1…CC-9 (recorded in the respective assessment documents), and:

- Exact Gemini API free-tier RPD for the models we use (E3) — recorded at T3/adapter go-live.
- Flow per-image credit cost for stills (E4) — **measured by T1's exact procedure** (balance before/after image generations; v2.2: the campaign budget's still-image lines depend on this measurement, REMOTE_COMPUTE_ARCHITECTURE §6.4 scenario table). *(v2.1: per-model video credit costs upgraded from E3 to E1; the residual is in-app confirmation + image cost + refunds.)*
- Whether failed Flow generations refund credits (E2 single source) — observed at T1; no budget relies on refunds.
- Kokoro RTF/memory/quality on the owner's machines (E4) — measured by T-V against the seven strengthened acceptance criteria; **no narration route is production-committed before T-V passes on at least one machine**.
- **Generation Yield ≥ 50% and First-Attempt Acceptance ≥ 50% (E3 planning assumptions, v2.2)** — defined in REMOTE_COMPUTE_ARCHITECTURE §6.4.1; **not experimentally demonstrated**; they convert to evidence only from VS-1 production data (`usage_records` + review records).
- FFmpeg binary build configuration on the chosen host (E4) — recorded at M4.
- Ghana-local Google AI plan pricing (E3) — irrelevant to the $0 plan; recorded only if the owner considers D-ADD-8.

## 8. Deviations from the blueprint (cumulative, require owner acknowledgment)

| Deviation | Justification |
|---|---|
| v1 deviations (n8n consolidation; gemini-omni re-designation; added entities; checkpoint model) | As recorded in v1 §5 |
| **VS-1 master resolution 1080p → 720p-class** | Direct consequence of the $0 constraint and Flow's free-tier export ceiling (E1); 1080p remains available via paid lane or flagged upscale (ADR-014, decision D-ADD-1) |
| **Automated visual default → manual Flow route for VS-1** | $0 constraint + Ghana-verified free tier; the automated paid API remains the adapter-documented alternative (ADR-011) |
| **New entities: `allowance_ledger`; new state `PAUSED_ALLOWANCE_EXHAUSTED`; route fields on manifest items** | Direct implementation of the addendum's cost-safeguard and four-route requirements |
| **v2.1: voice critical path simplified (GPT-SoVITS deferred; Kokoro benchmark-gated; no cloned voice in VS-1)** | Official CPU RTF evidence (E1) + voice-cloning consent requirements; benchmark T-V added |
| **v2.1: orchestration recommendation resolved to LangGraph default (ADR-018/D-ADD-7)** | Owner directive to present one recommendation; dependency-reduction principle; owner retains final approval |
| **v2.1: rights classification replaced with four statuses; disclosure made content-conditional (ADR-016/017)** | Owner review findings 5 and 6 |

## 9. M0 exit criteria — updated assessment

| Criterion | Assessment |
|---|---|
| Architecture technically feasible | Yes — the $0 route set is supported by E1 evidence for every critical dependency (Flow Ghana + credits + per-model costs; Gemini free text/TTS; Kaggle free GPU; YT Audio Library licensing; YouTube API quota) |
| No critical unsupported integration assumptions | No *blocking* assumptions remain; residual assumptions are enumerated (E3/E4) and each has an owner test or a documented fallback. **v2.2: the last budget-level unknown — the Flow per-image credit cost for the required stills — now has an exact measurement procedure (T1) and a computed scenario ladder (REMOTE_COMPUTE_ARCHITECTURE §6.4); the VS-1 feasibility verdict is therefore "conditionally $0-feasible", not yet demonstrated** |
| Database/storage choices justified | Yes (v1) + allowance ledger extension |
| Provider boundaries clear | Yes — four ports + specified (deferred) fifth port; route model defined |
| Initial infrastructure requirements known | Yes — host no longer requires inference hardware (P10); assembly-grade CPU only |
| Owner approval obtained | **PENDING — this package is the approval request** |
| v2.1 consistency check | Completed — cross-document terminology, provider classifications, evidence levels and tool statuses aligned; contradictions found in the delta pass are listed as resolved in M0_DELTA_CHANGELOG.md |
| v2.2 final closure check | Completed — one canonical campaign budget across the package (§4.10); Generation Yield metric replaces ambiguous acceptance-rate phrasing everywhere; T1 measures the still-image cost with a defined procedure; T-V acceptance criteria strengthened; contradictions found in the closure pass are listed as resolved in M0_FINAL_CLOSURE_CHANGELOG.md |

---

**Submission statement:** the corrected M0 package (v1 ten documents + addendum set at v2.2) is submitted for owner review. No implementation, no accounts, no payment methods, no paid resources, no deployments, no publishing. M0 remains pending owner approval. M1 remains unauthorized until the owner explicitly approves.
