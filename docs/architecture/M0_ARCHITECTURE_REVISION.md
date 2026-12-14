# M0 ARCHITECTURE REVISION

**M0 Addendum — Cloud Compute, Hosted Generation and Hardware Independence (v2.1 of the M0 package, delta-corrected)**
| | |
|---|---|
| Date | 2026-11-29 (v2.1 — owner-directed delta revision after conditional approval of v2.0; corrections listed in M0_DELTA_CHANGELOG.md) |
| Status | Submitted for owner review — **architectural assessment only; no implementation authorized** |
| Base | ARCHITECTURE.md v1 (M0 package, 2026-11-29), Implementation Blueprint v1.0 (owner-approved), production-first instruction |
| Addendum basis | Owner's M0 Addendum instruction on cloud compute, hosted generation and hardware independence (2026-11-29) |
| Evidence set | This package: CLOUD_COMPUTE_ASSESSMENT, HOSTED_GENERATION_ASSESSMENT, REMOTE_COMPUTE_ARCHITECTURE, FREE_TOOL_ASSESSMENT, ZERO_COST_IMPLEMENTATION_PLAN; plus github-reuse-assessment.md (separate, submitted for approval) |

---

## 1. What this revision changes (and what it does not)

**Changes (all additive to, or re-defaulting of, v1 architecture):**

1. New binding principle **P10 — hardware independence** (§2).
2. The four execution routes (A/B/C/D) are now first-class architecture: every asset records its route as provenance, and all routes feed the same registries, manifests and QA (§3).
3. **Default provider selection for VS-1 moves from paid APIs to $0 routes** (§4). Paid lanes remain, approval-gated.
4. A fifth provider port — `RemoteComputeProvider` — is **specified but deferred** (§5). Implementation waits for an observed trigger.
5. Cost model gains the **allowance ledger** and a default paid cap of **$0** (§6).
6. VS-1 master resolution revised from 1080p to **720p-class** for the $0 route (§7, D-ADD-1).
7. New ADRs and decisions (§8, §9).

**Does not change:** the nine v1 principles (P1–P9), the state machine, approval integrity, dependency-scoped regeneration, character registry design, QA model, publication safety, SQLite/FastAPI/storage choices, non-goals discipline. The addendum is absorbed by the existing architecture — which is the design goal of the provider-port model.

---

## 2. New binding principle

**P10 — Hardware independence.** The owner's machine is the control plane (orchestration, registries, review, assembly, publishing) and **never a required AI inference host**. Every creative stage must have at least one route that runs without local inference hardware. Local GPU inference is optional acceleration, never a dependency. Consequences:

- Environment assessment's "production host" requirements no longer include GPU capacity for generation (only CPU for assembly at 720p).
- Any plan that says "buy a GPU" or "upgrade the machine" is a defect.
- Cloud/hosted routes are equal citizens behind the same provider contracts.

---

## 3. The four execution routes (architecture-level)

| Route | Name | Meaning | Integration point |
|---|---|---|---|
| **A** | Hosted creative generation | Human-directed creation on browser platforms (Google Flow); manual export/import | Import pipeline with full provenance (ADR-004 unchanged); asset `source_type="flow_manual"` extended with route class `A` |
| **B** | Free hosted programmatic generation | Official free APIs called by our adapters (Gemini free tier: text/TTS/transcribe; Cloudflare Workers AI: images/text) | `TextGenerationProvider` / `VoiceGenerationProvider` / visual import path — new free-tier adapters behind existing ports |
| **C** | Remote GPU execution | Open-source models on cloud GPUs (Kaggle assisted → Modal programmatic) | `RemoteComputeProvider` (deferred; REMOTE_COMPUTE_ARCHITECTURE §3–§4) |
| **D** | Local execution & imports | CPU-local OSS (FFmpeg, Kokoro, GPT-SoVITS, whisper) + external asset imports | Existing local paths + import pipeline |

**Uniform rule:** routes differ only in *where and how an asset is produced*; asset registration, dependency tracking, QA gates, review and publication are identical for all four. The manifest's per-shot `route` field is **data**, so a mid-production route switch re-targets remaining shots without regenerating completed ones (P3).

---

## 4. Revised default provider selection (VS-1)

| Capability | v1 default | **v2 default** | v1 default becomes |
|---|---|---|---|
| Video clips | `gemini-omni-1.1-flash` (paid API) | **Route A — Google Flow** (free 50 credits/day, Ghana-verified; image-to-video with references) | Owner-approved paid option (ADR-003 unchanged; re-priced: omni-1.2 ≈ $0.07/s) |
| Character keyframes | automated API images | **Route A — Flow images** (Workers AI free is an optional, verification-gated fallback only) | Owner-approved paid (nano-banana-2.1 ≈ $0.0336/1K image) |
| Voice | Fish Audio `s2.1-pro` (paid) + timestamps | **Route D — Kokoro narration (benchmark T-V gated); second Kokoro preset voice for optional dialogue; GPT-SoVITS deferred (CPU RTF evidence E1 + consent requirements). Route B — Gemini `gemini-3.8-flash-tts` free tier** as hosted convenience with the recorded data-use caveat | Owner-approved paid option (timestamp-native path stays as designed) |
| Subtitle timing | Fish Audio native timestamps; whisper fallback | **whisper/faster-whisper local primary**; `gemini-3.5-transcribe` free tier as hosted fallback; provider-native timing kept as contract option | — |
| Script/research | text provider (owner choice at M2) | **Gemini API free-tier text** (with Ollama+Qwen3-8B local as off-quota fallback per reuse assessment) | Paid LLM APIs behind same port |
| Music/SFX | licensed/free-library imports | **YouTube Audio Library / CC0** (unchanged) | — |
| Assembly/render | FFmpeg local 1080p | **FFmpeg CLI + ffprobe + Python on the owner's host; 720p master** (D-ADD-1); MoviePy optional per-operation; ffmpeg-python/auto-editor deferred | 1080p = paid-route or upscale option |
| Orchestration | n8n (6 workflows) | **LangGraph (MIT, embedded) recommended as the M1 default; n8n self-hosted retained as the documented alternative** — resolved this revision, owner approves at M0/M1 (decision D-ADD-7, M0_ARCHITECTURE_REVISION §9) | — |

Fish Audio model-volatility note: `s1` retirement 2026-12-31 (v1 record) does not affect the v2 default (local TTS), only the paid lane.

---

## 5. The fifth port: `RemoteComputeProvider` (specified, deferred)

- Contract, envelope, transports (Kaggle-assisted, Modal-programmatic), authority model (production DB is authoritative; workers stateless), safeguards and triggers: **REMOTE_COMPUTE_ARCHITECTURE §3–§7**.
- Status at M0: **written contract + owner validation tests only.** No adapter code, no accounts, no worker templates are built in M0/M1.
- Build trigger (any one): Flow free tier fails validation T1–T3 while the owner holds the $0 constraint; monthly throughput demand exceeds daily-credit pacing; a shot's quality demonstrably requires open-model control (evidence from review rejections).

This satisfies the owner's requirement to "define a minimal remote-compute abstraction" and "recommend a provider-neutral interface, but not implement it yet," and the standing rule against building distributed-computing platforms before need.

---

## 6. Cost model revision

1. **Default paid cap: $0 per job** (was 25 USD). Any paid operation requires the enablement ceremony (owner instruction → recorded approval event → re-verification checklist). Per-provider partial enablement supported.
2. **Allowance ledger** (`allowance_ledger`, DATA_MODEL §9.1): every free call consumes metered units (Flow credits, GPU-hours, neurons, requests); pre-flight checks the ledger *before* every generation call; 80% alerts; 100% blocks with `QUOTA` before hitting the provider.
3. **Retry tightening:** ≤2 automatic retries per asset for allowance-consuming operations (was ≤3 for paid TRANSIENT); every retry ledgered.
4. **Pause-not-pay:** new job state `PAUSED_ALLOWANCE_EXHAUSTED` (STATE_MACHINE §2 extension) — automatic paid fallback is architecturally impossible: no code path may enable paid providers without an approval event.
5. Fish Audio `s2.1-pro-free` remains the development-time free voice for adapter tests (its commercial status for published assets stays unresolved — dev only).

---

## 7. VS-1 revised scope (the first film under the $0 constraint)

| Element | v2 plan |
|---|---|
| Format | ACTION_CINEMATIC, **720p-class master**, 16:9, 24 fps, ~45–55 s (six 8-s shots) — D-ADD-1 |
| Character | 1 registered character ("Kade"), ≥3 approved reference images, frozen version; reference-mode generation from stills |
| Shot routes | 2 environment shots: Flow text-to-video; 4 identity shots: Flow image-to-video from approved keyframes; chaining on 2 action transitions |
| Voice | Kokoro narration (benchmark T-V gated) + optional second preset voice for dialogue; **no cloned voice in VS-1**; Gemini TTS free tier optional (data-use caveat) |
| Music/SFX | YouTube Audio Library + CC0, per-asset license metadata mandatory |
| Assembly | FFmpeg CLI + ffprobe + Python on owner's host; 720p mix + subtitles + loudness pass; optional flagged 1080p upscale |
| Generation cadence | **Canonical campaign budget (v2.2, REMOTE_COMPUTE_ARCHITECTURE §6.4): 6 + 4 + 2 = max 12 video generations = 120 credits → 2 generation days planned, 3 with contingency** across the 50-credit/day allowance, plus the still-image budget lines (8–12 approved stills, per-image cost measured at T1); stills curated before clips; ≤2 re-rolls per asset (per-asset cap 3 generations); Generation Yield floor 50% (§6.4.1); sessions outside the 2–5 PM UTC peak block |
| Gates | Automated QA → Notion review → checksum-bound approval → private/unlisted upload (D8 unchanged) |
| Cost | **$0 mandatory**; allowance ledger reports consumption; paid lanes only via approval ceremony |

Fallback ladder and honest limitations (including the explicit non-claim that free credits guarantee effortless free film production): REMOTE_COMPUTE_ARCHITECTURE §6.4/§6.8.

---

## 8. New architectural decision log (extends v1 §14)

| ADR | Decision | Alternatives | Consequence / trigger |
|---|---|---|---|
| ADR-010 | Hardware independence is binding (P10); owner machine = control plane | Owner machine as inference host (rejected by addendum) | All generation routes are remote or hosted by design |
| ADR-011 | VS-1 default visual route = Flow (Route A) with import-pipeline provenance; automated API = paid option | Paid Gemini API now; Kaggle open models now | Route A validated for Ghana (E1); adapter unchanged; volatility absorbed by manifest route fields |
| ADR-012 | `RemoteComputeProvider` specified but deferred behind build triggers | Implement now (rejected — anti-speculative rule) | Contract fixed in REMOTE_COMPUTE_ARCHITECTURE §4; triggers §7 |
| ADR-013 | Allowance ledger + $0 default paid cap + pause-not-pay states | Keep 25 USD cap (rejected by addendum constraint) | DATA_MODEL §9.1 + STATE_MACHINE extension |
| ADR-014 | VS-1 master resolution = 720p-class for the $0 route | 1080p via paid 1080p upscale; 1080p container via FFmpeg upscale | Publish metadata discloses `upscaled_from_720p` if used; revisit if owner enables paid lane |
| ADR-015 | Free default voices = local OSS: **Kokoro narration (benchmark T-V), optional second preset voice; GPT-SoVITS deferred** with voice-cloning consent rule | Hosted-only TTS; GPT-SoVITS on critical path (rejected — CPU RTF 0.526 on M4-class CPU per official README, E1, and consent overhead) | Zero quota risk; hosted free TTS = convenience adapter with data-use caveat; provider-native timing stays contract-compatible |
| ADR-016 | Asset-rights classification = four explicit statuses (`CLEARED`/`CONDITIONALLY_CLEARED`/`UNVERIFIED`/`PROHIBITED`) across seven separated rights layers; replaces the v2.0 "commercial-safe" shorthand | Single composite label (rejected — compressed access, usability and clearance) | FREE_TOOL_ASSESSMENT §0/§5; registry validation gate keyed on status |
| ADR-017 | YouTube AI disclosure is a **content-level publish-QA decision**, not a provider-derived rule; SynthID provenance recorded separately | Blanket disclosure for all Flow uploads (rejected — conditional per YouTube policy) | M5 QA form gains per-scene disclosure assessment |
| ADR-018 | M1 orchestration default = **LangGraph (MIT, embedded, checkpoint-native)**; n8n self-hosted = documented alternative (visual editing / integration-ecosystem needs) | n8n baseline (v1); both adopted (rejected without concrete requirement) | FREE_TOOL_ASSESSMENT §7; owner retains final approval |
| ADR-019 | VS-1 media toolchain = **FFmpeg CLI + ffprobe + Python (required)**; MoviePy optional per-operation; ffmpeg-python/auto-editor/WhisperX/stable-ts/ffsubsync deferred | Four overlapping media tools as dependencies (rejected — redundant for the first film) | FFmpeg license recorded per actual binary build (E1: LGPL base; GPL components when enabled) |

---

## 9. Decisions required from the owner

Per the addendum's §9, and consolidating all open decisions in one place:

| # | Decision question | Recommendation |
|---|---|---|
| **D-ADD-1** | Accept **720p-class master** for VS-1 (revising the blueprint's 1080p target)? | **Yes** — the $0 route's native ceiling is 720p; 1080p remains available via paid lane or flagged FFmpeg upscale |
| **D-ADD-2** | Best free hosted creative route for the first film | **Google Flow (Route A)** — Ghana-verified availability, 50 free credits/day documented, reference-mode + image-to-video fit the continuity strategy. Validation tests T1–T3 confirm before production |
| **D-ADD-3** | Best remote GPU option for experimentation | **Kaggle Notebooks** (two separate T4 devices, 16 GB each — single-device fit governs model choice; variable ~30 h/week quota; no card, phone verification). Modal Starter is the best *future* programmatic platform once Route C is triggered |
| **D-ADD-4** | Is remote GPU infrastructure actually necessary for the first film? | **No** — Flow covers generation if validation passes. Build nothing; keep the Kaggle lane as free fallback insurance |
| **D-ADD-5** | Include the deferred remote-compute abstraction in the architecture? | **Yes as a written contract, no as code** — adopt REMOTE_COMPUTE_ARCHITECTURE §3–§5 with the §7 triggers |
| **D-ADD-6** | Exact first-film production route requiring no mandatory expenditure | The §7 table of this document (Route A visual with the computed credit budget of REMOTE_COMPUTE_ARCHITECTURE §6.4 + local free audio + YT Audio Library music + FFmpeg assembly + gated publish), **subject to owner tests T1–T7 and the T-V voice benchmark** |
| **D-ADD-7** | Orchestration engine for M1: n8n (blueprint baseline) vs LangGraph (reuse assessment) | **LangGraph as the recommended M1 default** — orchestration here is embedded stateful Python logic; a second always-on service is infrastructure the first film does not need; MIT licensing; native checkpoint/interrupt fit. **n8n becomes preferable** if visual workflow editing or its integration ecosystem becomes a requirement; its Sustainable Use License permits internal self-hosted use (embedding/redistribution restriction is not an internal-use ban). Owner retains final approval |
| **D-ADD-8** | Card-required opportunities (student offer, trials): take or decline? | **Decline by default**; they are unnecessary for film 1 and carry card-on-file + auto-conversion risk. If taken, owner executes and calendars cancellation |

---

## 10. Non-goals reaffirmed

No distributed-computing platform; no multi-provider failover pools; no cloud storage; no autonomous publishing; no browser automation of Flow; no paid enablement without recorded owner approval; no speculative infrastructure in M1. The v1 deferral table (ARCHITECTURE §6.2) stands, with one addition: *Route C implementation* joins the deferral list with the triggers of REMOTE_COMPUTE_ARCHITECTURE §7.

---

## 11. Approval semantics

Approval of this revision (with the M0 package) authorizes **M1 only** (production infrastructure, now including the allowance-ledger skeleton) plus the owner's zero-cost validation tests T1–T7 (M0_VERIFICATION_RECORD §5). It authorizes **no** provider accounts, **no** paid enablement, **no** deployments beyond the local host, and **no** publishing. M1 completion gates M2 as before.
