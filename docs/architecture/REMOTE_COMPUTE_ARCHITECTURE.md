# REMOTE COMPUTE ARCHITECTURE

**M0 Addendum — Cloud Compute, Hosted Generation and Hardware Independence (v2.2, final closure pass)**
| | |
|---|---|
| Date prepared | 2026-11-29 (v2.1 delta revision; v2.2 final closure pass the same day — corrections listed in M0_FINAL_CLOSURE_CHANGELOG.md) |
| v2.1 deltas | §6.4 credit budget rebuilt from the official per-model Flow cost table; voice critical path simplified (GPT-SoVITS deferred); Kaggle single-T4 fit recorded in the fallback ladder |
| v2.2 deltas | §6.4 completes the visual-generation budget: still images split into separate budget lines (character reference + storyboard/keyframe stills), per-image cost defined as a measured-at-T1 quantity, full-campaign scenarios computed; **Generation Yield** metric defined (§6.4.1) replacing the vague "50% first-pass acceptance"; stills-source fallback ladder added (§6.8); feasibility answer updated to include the stills-cost condition |
| Status | Submitted for owner review — **design and recommendation only. The remote-compute abstraction is specified but explicitly NOT implemented in M0/M1** (decision D-ADD-4). No code, no accounts, no deployment |
| Parent documents | ARCHITECTURE.md (v1), PROVIDER_CONTRACTS.md, DATA_MODEL.md, STATE_MACHINE.md |
| Companion documents | CLOUD_COMPUTE_ASSESSMENT.md, HOSTED_GENERATION_ASSESSMENT.md, ZERO_COST_IMPLEMENTATION_PLAN.md |

Evidence classes E1–E4 per CLOUD_COMPUTE_ASSESSMENT §0.

---

## 1. The four execution routes (binding architecture)

All four routes feed the **same** production manifests, asset registry, character registry and QA process. A route is a property of *how an asset is produced*, recorded as provenance — never a separate pipeline.

| Route | Definition | Primary platform(s) | Authority over production state |
|---|---|---|---|
| **A. Hosted creative generation** | Human-directed creation on a browser platform (Google Flow); manual export/import | Google Flow (Ghana-verified) | Production DB via the **import pipeline** (ADR-004: Flow is an import route with provenance, never a generation adapter) |
| **B. Free hosted programmatic generation** | Official free APIs / hosted inference called directly by our application | Gemini API free tier (text, TTS, transcribe); Cloudflare Workers AI (images, text) | Production DB via `GenerationProvider` adapters (PROVIDER_CONTRACTS §4–6) |
| **C. Remote GPU execution** | A cloud GPU runs our selected open-source model as a worker; our application submits jobs and receives artifacts | Design target: Kaggle (assisted) → Modal (programmatic) | Production DB remains authoritative; workers are stateless executors (§3) |
| **D. Local execution & external imports** | CPU processing on the owner's machine; optional local GPU if hardware ever exists; manual import of externally created assets | FFmpeg, Kokoro, whisper/faster-whisper, asset imports (GPT-SoVITS deferred off the critical path) | Production DB via local adapters + import pipeline |

**Hardware-independence principle (new, P10).** The owner's machine is the **control plane and assembly point** (orchestration, registries, QA, FFmpeg assembly, publishing) — never a *required* AI inference host. Every creative stage must have at least one route that does not require local inference hardware.

### 1.1 Route→stage mapping for the first film

| Pipeline stage | Default ($0) route | Fallback route | Requires GPU? |
|---|---|---|---|
| Script / scene planning | B (Gemini API free text) | D (operator-written) | No |
| Storyboard / keyframe images | A (Flow images) | B (Workers AI — **optional, verification-gated**), C (SD/LTX keyframes on Kaggle) | Only for C |
| Video clips | A (Flow, image-to-video with references) | C (LTX-Video 2B / Wan2.1-1.3B on Kaggle) | Only for C |
| Character identity anchors | A (Flow images from reference set) | B/C (PhotoMaker/IP-Adapter on Kaggle) | Only for C |
| Voice / narration / dialogue | D (Kokoro local — primary candidate pending benchmark T-V; second preset voice for optional dialogue) or B (Gemini TTS free tier, data-use caveat) | Owner-approved paid (Fish Audio, ElevenLabs) | No |
| Subtitles / alignment | D (faster-whisper on CPU) or B (gemini-3.5-transcribe free) | — | No |
| Music / SFX | External import (YouTube Audio Library, CC0) → Route D import pipeline | — | No |
| Assembly / render | D (FFmpeg on owner's machine, 720p-class) | GitHub Actions (CPU) if host is inadequate | No |
| QA / review / publish | D (local service + Notion + YouTube API) | — | No |

---

## 2. Authority model: the worker is never the owner of production state

Binding rules (extend ARCHITECTURE §4):

1. The **production database** (SQLite, owner's host) is the only authoritative store of job state, asset registry, dependency graph, approvals and costs.
2. Route C workers receive a **self-contained job envelope** (§4.1): prompts, reference asset bytes or URIs, model/config, seeds, output specs. They return **artifacts + execution metadata**. They never read or write the production DB, never hold manifests, never decide asset validity.
3. Worker-side state exists only to survive the job (checkpoints, partial outputs). It is **ephemeral by design** and reconciled into the registry on return.
4. All costs, even free-allowance consumption, are recorded by the application layer into `usage_records` + the **allowance ledger** (DATA_MODEL §9 extension, ZERO_COST_IMPLEMENTATION_PLAN §4) — never computed or remembered by the worker.
5. Consequence: losing a worker (session killed, pod terminated) loses compute time and temp artifacts — never production truth. Recovery = resubmit from checkpoint.

---

## 3. Route C in the existing architecture

Route C is a **new adapter family behind the existing provider port**, not new architecture:

- A `RemoteComputeProvider` adapter implements the *same* `VisualGenerationProvider` contract (PROVIDER_CONTRACTS §4): `capabilities()`, `estimate_cost()`, `generate_video() → GenerationTicket`, `get_job_status()`, `retrieve_asset()`, `cancel_job()`. Domain logic sees no difference between Flow import, a paid API and a Kaggle worker.
- The execution backend (Kaggle notebook / Modal function) sits **behind** that adapter as its transport. Two transports are anticipated:
  - **Kaggle (operator-assisted):** the application renders a job bundle (notebook + envelope JSON + model spec) that the operator pastes into a Kaggle notebook; outputs are uploaded to a transfer area and registered through the normal import pipeline. Honest, zero-infra, no automation Pretence.
  - **Modal (programmatic, when triggered):** the adapter calls a Modal function directly; status via Modal's SDK; outputs via storage handoff (§4.3).
- **Explicitly deferred:** the abstraction is *specified* here and *implemented only* when the Route C trigger fires (§7). Until then Route C exists as documented design + validated model capability (owner tests T4–T6).

---

## 4. Minimal remote-compute abstraction (recommendation only — not implemented)

### 4.1 Job envelope (what a worker receives)

```text
ComputeJobEnvelope {
  job_ref            # application-side generation job ID (idempotency key)
  operation          # generate_video | generate_image
  model_spec         # family, weights repo, quantization, pipeline config
  prompt_payload     # prompt text, negative prompt, style block
  reference_assets   # checksums + transfer URIs (already-registered assets)
  output_spec        # resolution, fps, duration, format, naming
  seed_policy        # seed or registry-derived seed
  limits             # max_wall_clock_s, max_output_mb, cleanup_policy
  callback_hint      # where the operator/service expects artifacts (transfer URI prefix)
}
```

### 4.2 Interface responsibilities (per addendum §4)

```python
class RemoteComputeProvider(Protocol):
    def submit(self, envelope: ComputeJobEnvelope) -> ComputeTicket: ...
    def status(self, ticket: ComputeTicket) -> ComputeStatus: ...      # QUEUED|RUNNING|SUCCEEDED|FAILED|TIMEOUT|CANCELLED
    def retrieve(self, ticket: ComputeTicket) -> RetrievedArtifacts: ...  # files + execution metadata
    def cancel(self, ticket: ComputeTicket) -> None: ...              # where supported
```

Cross-cutting responsibilities (implemented in the adapter + application layer, not by workers):

| Responsibility | Design |
|---|---|
| Execution metadata | Worker emits `execution_metadata` JSON: platform, GPU type, start/end, model+weights hash, package versions, seed, retry count, error class. Stored on `generation_jobs.provider_payload` |
| Resource usage & cost | Adapter converts platform metering into `UsageReport` (PROVIDER_CONTRACTS §3): units = GPU-seconds; `estimated_cost_minor = 0` while on free allowances; allowance-ledger entry written alongside |
| Interruption & recovery | Envelope carries `job_ref`; resubmission with the same `job_ref` is a no-op if artifacts already exist in the transfer area (idempotency). Checkpoints inside long jobs (per-clip intermediate files) |
| Cleanup | Worker template deletes temp dirs and (on Modal) the function scales to zero; persistent volumes are the only durable worker-side state and are tracked in the ledger |
| GPU release | Timeouts + `max_wall_clock_s` in the envelope; adapter marks `TIMEOUT` and records the partial state; platform-level: Kaggle session ends, Modal scales to zero, RunPod (if ever approved) terminated-not-stopped |

### 4.3 Storage handoff (the weak point to design carefully)

Free-tier-friendly transfer options, in preference order: (1) the platform's own persisted storage (Kaggle `/kaggle/working` download; Modal volume) pulled by the operator/service; (2) Google Drive via the owner's account (free 15 GB; matches Colab/Kaggle ecosystems); (3) Hugging Face private repo/dataset. Large model weights are downloaded *by the worker* directly from Hugging Face (never shipped by us). The transfer area is registered in the envelope as `callback_hint`; nothing in the registry references the transfer area after registration (artifacts live in our `StorageBackend` with checksums).

### 4.4 What we deliberately do NOT build

- No distributed task queue, no scheduler service, no autoscaling logic, no multi-tenant anything. One job in flight, one operator, one platform.
- No worker-side database. No RPC beyond the four interface calls.
- No attempt to make Kaggle/Colab "realtime". They are batch lanes with human-in-the-loop handoff at MVP.

---

## 5. Safeguards (addendum §7 — binding controls)

| Control | Rule |
|---|---|
| Max compute time per job | Default `max_wall_clock_s = 7200` (2 h) per generation job; hard platform caps lower (Kaggle 12 h session; Modal function timeout configured at submission) |
| Max GPU allocation | **One concurrent GPU job** at MVP; concurrency > 1 requires owner approval + evidence of need |
| Free-credit consumption tracking | `allowance_ledger` (new table, DATA_MODEL §9.1): per provider, per window (day/week/month), units used vs units granted; surfaced on the Notion job page; alert at 80% of window budget |
| **Hard prohibition on automatic paid fallback** | Error class `QUOTA`/`BUDGET` → job enters `PAUSED_ALLOWANCE_EXHAUSTED` (new state, STATE_MACHINE §2 extension); **no code path may switch providers to a paid tier without an explicit, owner-recorded approval flag**. The only automated cross-provider switches are between free routes |
| Explicit approval before paid resources | Environment config carries `paid_ops_enabled: false` by default; enabling requires (1) owner instruction, (2) recorded approval event, (3) re-verification of pricing (PROVIDER_CONTRACTS §9 checklist) |
| Automatic worker shutdown | Modal: scale-to-zero + keep-alive 0–60 s; Kaggle: session ends with notebook; templates include final `cleanup` cell; adapter refuses envelopes without cleanup policy |
| Storage retention & deletion | Raw generation outputs retained until render approval, then moved to the profile's retention tier; temp/transfer areas emptied after registration; weights cached on volumes deleted after 30 days idle; DB rows never deleted (audit trail) |
| Retry limits & idempotency | ≤ 2 automatic retries per asset (TRANSIENT only), each retry consumes allowance and is ledgered; `job_ref` idempotency prevents duplicate generation on resubmission |
| Provider outage / job recovery | Platform unreachable → `TRANSIENT`, exponential backoff, then `PAUSED_PROVIDER_UNAVAILABLE`; on platform outage, the job's route is manually re-targeted (A↔C) by the operator — the manifest's route field is data, not code |
| Asset provenance & licensing metadata | Every imported/generated asset stores: source platform, model + version, prompts, reference asset IDs, seed, license class, SynthID/AI-disclosure flags, operator, timestamps (extends blueprint §21 + DATA_MODEL §9) |

**Pausing, not paying.** "A free allowance being exhausted must result in a paused job or an alternative approved route, never automatic paid execution" — implemented as the `PAUSED_ALLOWANCE_EXHAUSTED` state + the approval-flag gate above.

---

## 6. First-film feasibility assessment (addendum §5)

Target: **30–60 s AI-stylised cinematic action short** (VS-1). Plan below assumes the $0 route; paid options listed only as owner-approved alternatives.

### 6.0 The decisive VS-1 execution route (stage-by-stage, v2.1)

One concrete route, consolidated from the corrected assessments. Per stage: tool, locality, allowance, hardware, rights, fallback, required/optional.

| # | Stage | Default tool | Locality | Free allowance / cost | Hardware | Rights status | Fallback | Required? |
|---|---|---|---|---|---|---|---|---|
| 1 | Script & story development | Gemini API free-tier text (`gemini-3.8-flash`); **local Ollama + Qwen3-8B for sensitive drafts** | B (hosted) / D (local) | Free RPD-limited (exact E3); **free-tier inputs may be used for product improvement (E1) — keep confidential IP local** | Any CPU | Code/output rights E3 (T7); data-use = owner risk decision | Local LLM; operator-written script | **Required** |
| 2 | Character identity & reference prep | Flow images (Nano Banana) + Character Registry version freeze | A (hosted creative) | **Budget line 1 — character reference images (§6.4): 3–4 approved stills; per-image credit cost E4, measured at T1** | Browser only | Rights E3 (T7); synthetic character — no likeness rights | Workers AI (optional, verification-gated); PhotoMaker on Kaggle (Route C); **source choice retained by the owner (§6.8 stills ladder)** | **Required** |
| 3 | Storyboard / keyframe production | Flow images per shot; **human curation gate before any clip is animated** | A | **Budget line 2 — storyboard/keyframe stills (§6.4): 5–8 approved stills; per-image credit cost E4, measured at T1** | Browser | E3 (T7) | Workers AI (optional) | **Required** — the retry-economy anchor |
| 4 | Video generation | **Flow: Veo 3.1 Lite @ 720p** — image-to-video for 4 identity shots, text-to-video for 2 environment shots; reference/ingredients mode; sessions outside 2–5 PM UTC; multi-output per request disabled | A (hosted creative) | 50 credits/day (E1); **video envelope: 6 + 4 + 2 = max 12 generations = 120 credits (§6.4) → 2 generation days planned, 3 with contingency** | Browser only | `UNVERIFIED` (T7); SynthID recorded; disclosure decided per content | Omni Flash 1.2 (more credits); Kaggle LTX-2B (Route C, free, slower); paid API (approval-gated) | **Required** |
| 5 | Narration | **Kokoro 82M local** | D (local CPU) | Free, no quota | Machine A/B CPU — **gated on benchmark T-V** | `CLEARED` (Apache-2.0, preset voices) | Gemini `gemini-3.8-flash-tts` free tier (data-use caveat) | **Required** (conditional on T-V) |
| 6 | Character dialogue | Second Kokoro preset voice; or Gemini TTS free tier | D / B | Free (hosted RPD-limited) | CPU | Kokoro `CLEARED`; Gemini `UNVERIFIED` + data-use caveat | Omit dialogue; paid TTS later (approval-gated) | Optional |
| 7 | Music & SFX | YouTube Audio Library + CC0 (Pixabay/Freesound filtered) | Manual import (Route D pipeline) | Free | None | Per-track/per-asset `CLEARED`/`CONDITIONALLY_CLEARED` — license + attribution text registered | Alternative CC0 source | **Required** |
| 8 | Assembly & rendering | **FFmpeg CLI + ffprobe + Python orchestration**; MoviePy optional per-operation | D (local) | Free | 720p x264 encode on a 6-core CPU is comfortable | Build record (LGPL base; GPL when components enabled — E1); outputs unrestricted | GitHub Actions CPU lane if host inadequate | **Required** |
| 9 | Technical QA | ffprobe validation, loudness pass, checksums, subtitle-timing validation, allowance report | D (local) | Free | CPU | n/a | Manual checklist | **Required** |
| 10 | Human review & revision | Notion free tier + checksum-bound approval | Hosted desk + local service | Free tier | None | n/a | File-based review | **Required** |
| 11 | Owner approval & publication readiness | **Content-conditional AI-disclosure assessment per scene** (ADR-017); SynthID provenance recorded separately; private/unlisted upload first | Local + YouTube Data API | Free quota (≈ 450 general units/upload; 100 uploads/day bucket — E1) | None | Disclosure decision per content, not per provider | Keep private indefinitely | **Required** (approval-gated) |

**Explicit answer to the feasibility question — *Can we produce the first 30–60-second stylised action short at $0 mandatory expenditure using the existing hardware and available free hosted services, without relying on a dedicated local GPU?***

**Yes — conditionally.** The route above is operationally coherent: every stage has a default tool with a verified free allowance or a no-quota local path, and no stage requires a dedicated GPU on the owner's machines. The conditions, stated plainly:

1. **Flow validation (T1–T3) must pass**: a Ghana free account can actually generate and export 720p video outside the peak block, at the E1-documented costs. Until then the campaign budget is evidence-based design, not a guarantee.
2. **Kokoro benchmark (T-V) must pass on at least one machine**; otherwise narration re-routes to quota-bound hosted TTS and the plan is re-confirmed before production.
3. **Rights audit (T7) must clear** Flow and Gemini free-tier output terms for monetized use; until then those assets are `UNVERIFIED` and quarantined from any monetized publish. The film itself can be *assembled* while the audit runs; it cannot be *monetized* on unverified assets.
4. **The multi-day generation cadence is accepted**: six 8-s clips cost ≥ 60 credits even at zero retries — a one-evening film is not on offer at the free tier.
5. **The Generation Yield planning floor is accepted**: the campaign is planned on a minimum yield of 50% (six approved clips within at most twelve video generations — §6.4.1); below that pace the campaign pauses for re-planning instead of continuing to spend.
6. **The still-image budget is completed before production commits (v2.2)**: the eight character-reference and keyframe stills are *required* dependencies, and their per-image credit cost is currently **E4 (unknown)** — Flow's official credit page publishes no image row. Owner test T1 measures it; §6.4 computes the full campaign under each outcome. Until T1 records the image cost, the complete visual pipeline is **conditionally** $0-feasible: the conditional status cannot be upgraded to a demonstrated fact while a required stage has an unmeasured cost. If stills prove unviable within the allowance, the stills-source ladder (§6.8) engages and the **owner retains the final choice of reference-image source**.

**Not claimed:** that free credits make production effortless; that refunds exist; that outputs are commercially cleared before T7; that a free browser interface implies a free API; that images are free or that the yield floor has been experimentally demonstrated. Each is either E2-only or E3/E4 and tracked in the assumptions registers.

### 6.1 Scene plan and route allocation

Six shots, 8 s each = 48 s of generated material → ~45–55 s film after trims:

| # | Shot | Route | Why |
|---|---|---|---|
| 1 | Establishing — city at night, chase energy | A: Flow text-to-video | Environment shot; character-free; cheapest |
| 2 | Approach — Kade moving through crowd | A: Flow **image-to-video** from approved Kade keyframe | Identity-critical → start from a still |
| 3 | Confrontation — face-off with antagonist | A: Flow image-to-video (Kade + antagonist refs) | Identity-critical |
| 4 | Climax — strike/break | A: Flow image-to-video (Kade ref) | Identity-critical; action |
| 5 | Aftermath — close-up reaction | A: Flow image-to-video (Kade ref) | Identity-critical |
| 6 | Resolution — skyline/title beat | A: Flow text-to-video | Environment shot |

### 6.2 Images vs video (the retry-economy decision)

Generate **keyframe stills first** (Flow images by default; alternatives only via the stills-source ladder, §6.8), review them for character consistency, then animate **image-to-video**. Rationale: a rejected still costs zero-to-few credits; a rejected video costs a full generation. This also anchors identity (§6.3). The stills are **budget lines 1–2 in §6.4** — character reference images and storyboard/keyframe stills are planned and ledgered separately from the video envelope.

### 6.3 Character identity and visual continuity

- Character Registry v1: "Kade" with ≥ 3 approved reference images (front/profile/action) + style guidelines, generated once and frozen (character-version freeze, ARCHITECTURE §8).
- Flow reference mode: reference images attached per prompt (up to ~10 supported per prompt — E3), fixed style block appended to every scene prompt (same wardrobe/lighting/film-stock phrasing), image-to-video from the approved stills.
- Cross-clip chaining where a shot continues from the previous one (Flow's last-frame chaining — E2/E3) for the two action transitions.
- Continuity enforcement is human review at MVP (v1 architecture, R-03), now with cheaper iteration: reject a *still*, not a clip.

### 6.4 Credit budget and retry economics (v2.1: rebuilt from official costs; v2.2: completed with the still-image budget lines and the Generation Yield metric)

The v2.0 estimate ("six 8-s clips + stills + retries across 4–8 sessions") is withdrawn. The budget below uses the **official per-model credit table** (E1: https://support.google.com/flow/answer/16526234, accessed 2026-11-29): Veo 3.1 Lite = **10 credits** per 4/6/8-s generation at 720p for non-Ultra users; Omni Flash 1.2 = **3 credits/s at 720p** (24 per 8-s generation); Omni Flash 1.1 (12 credits per 8-s) **retires 2026-12-05** and is excluded from planning; billing is **per generation, not per request** — a single request may produce two videos, so the operator plans in generations.

**VS-1 campaign budget (v2.2: the complete visual workflow — still images AND video):**

**Budget lines 1–2 — still images (required dependencies, previously excluded from the budget):**

| Budget line | Plan | Cost |
|---|---|---|
| **1. Character reference images** | 3–4 approved stills (front / profile / action [+ optional wardrobe variant]), generated once and frozen with the character-version freeze (§6.3) | **E4 per image** — the official credit page publishes no image row; measured at owner test T1 before production |
| **2. Storyboard / keyframe stills** | 5–8 approved stills (one keyframe per identity shot + 1–2 style alternates + 0–2 environment frames), curated before any clip is animated | **E4 per image**, measured at T1 |
| Stills curation margin (applies only if images are paid) | + up to 4 re-roll attempts for rejected stills — curation at the still layer stays cheaper than clip re-rolls | E4 per image |
| **Stills total** | **8–12 approved stills** (12–16 image generations if paid, incl. margin) | Recorded in the allowance ledger once measured (FLOW_IMAGE_CREDITS config, ZERO_COST_IMPLEMENTATION_PLAN §4) |

**Budget line 3 — video generation envelope (six 8-s 720p shots):**

| Budget line | Plan | Notes |
|---|---|---|
| Planned shots | 6 clips × 8 s @ 720p | 48 s of generated material → ~45–55 s film after trims |
| Selected model / mode | **Veo 3.1 Lite — image-to-video for the 4 identity shots, text-to-video for the 2 environment shots** | Cheapest 720p video on the free tier (10 credits flat for 4/6/8 s); Omni Flash 1.2 reserved for shots needing its strengths (24 credits per 8 s — 2.4× Lite) |
| Initial generation allocation | 6 clip generations = **60 credits** | One first attempt per shot |
| Retry reserve | +4 clip generations = **40 credits** | One redo per identity shot (the expensive failure mode) |
| Contingency | +2 generations = **20 credits** | Quality re-rolls after review; campaign-level, not per-shot |
| **Video envelope (max)** | **12 generations = 120 credits** | Enforced pre-flight by the allowance ledger regardless of remaining daily credits |

**Canonical campaign summary — the one budget used throughout the package:**

| # | Estimate | Value |
|---|---|---|
| 1 | Total video generation credits | **60 (zero-retry floor) → 120 max** (12 × 10) |
| 2 | Required generation days at the actual daily allowance (50/day, E1) | **2 days planned** (100 credits = 50 + 50); **3 with contingency** (120 = 50 + 50 + 20); 2 is the mathematical floor even at zero retries (60 credits) |
| 3 | Calendar duration, including review and waiting | **3–6 calendar days typical, owner-paced**: 1 stills/curation day + 2–3 generation days + same/next-day review gaps between sessions; paid-stills outcomes may extend per the scenario table |
| 4 | Still-image costs | **E4 until T1 measures the per-image cost.** Scenarios below; at ≥ ~10 credits/image the stills alone would consume the video reserve — the stills-source ladder (§6.8) engages instead of spending |
| 5 | Retry and contingency reserves | **40 credits** (4 generations, identity-shot priority) + **20 credits** (2 generations, campaign-level); per-asset cap 3 generations; yield accounting §6.4.1 |

**Full-campaign scenarios (video envelope 120 credits + measured stills cost; 12–16 image generations incl. margin):**

*Calculated days use ⌈total credits ÷ 50⌉ across each scenario's credit range (owner-corrected). The verdict states the chosen schedule: planned at the low end of the range, with an extra day held only as conservative contingency where the extreme full-margin case would spill past the next 50-credit boundary.*

| Per-image cost (T1 outcome) | Stills credits (12–16 image generations) | Campaign total | Calculated days ⌈total ÷ 50⌉ | Verdict (chosen schedule) |
|---|---|---|---|---|
| 0 (images free — one E2 claim, valid only once observed at T1) | 0 | **120** | **3** | Complete workflow fits the allowance |
| 1 credit/image | 12–16 | 132–136 | **3** | Fits; campaign lengthens |
| 2 credits/image | 24–32 | 144–152 | **3 minimum** (3–4 across the range: 3 at 144 credits; a 4th only above 150) | Fits — **chosen schedule: 3 planned days**; a 4th day is conservative contingency only if the full re-roll margin drives spend past 150 credits |
| 5 credits/image | 60–80 | 180–200 | **4** | Fits; planning shifts toward fewer takes |
| 10 credits/image | 120–160 | 240–280 | **5–6** | Stretches the allowance to 5–6 days; owner reviews before committing (chosen schedule planned at 5, 6th day as contingency) |
| ≥24 credits/image | 288–384 | 408–504 | **9–11** | **Stills not viable on Flow credits — stills-source ladder (§6.8)** |

**Operating rules:**

| Rule | Value | Notes |
|---|---|---|
| Daily credit ceiling | 50 credits/day, no rollover (E1) | Sessions sized to the allowance; refresh triggers on first generation; stills and clips share the same daily pool |
| Fallback if allowance/model unavailable | 1) Pause, resume at next daily reset; 2) re-target remaining shots to Route C (Kaggle, LTX-2B) via manifest route fields; 3) owner-approved paid API — only via the approval ceremony | Never automatic paid execution |

### 6.4.1 Generation Yield — the acceptance metric (v2.2, replaces "50% first-pass acceptance")

**Metric: Generation Yield = Approved usable video clips ÷ Total video generations × 100.**

- **VS-1 planning floor: 50%** — six approved clips achievable within a maximum of **twelve** video generations (6/12). Yield scenarios: 6/6 = 100% (60 credits), 6/8 = 75% (80), 6/10 = 60% (100), 6/12 = 50% (120).
- **First-Attempt Acceptance is tracked separately**: First-Attempt Acceptance = shots approved on their first generation ÷ shots attempted × 100. Planning assumption: **≥ 50% (≥ 3 of 6)** after stills curation. If first-attempt acceptance falls below 50%, the stills/prompt pipeline is improved *before* further reserve credits are spent (trigger table, ZERO_COST_IMPLEMENTATION_PLAN §7).
- **Approved usable clip** — all four must hold: (a) matches the storyboard intent (action, framing; duration usable at 8 s with trims); (b) for identity shots, the character matches the approved reference set under review; (c) passes technical QA (delivered free-tier resolution, correct format/duration, no severe visual artifacts); (d) approved in human review with the decision checksum-recorded. A clip needing only a trim counts as approved; a clip needing regeneration does not.
- **Generation attempt** = one billable video generation operation against a shot. Billing is per generation (E1); a single request producing two videos counts as two attempts (multi-output is disabled in practice). Failed generations that consume credits count as attempts.
- **Failed / refunded generations**: the ledger records each outcome — `GENERATED`, `FAILED_BILLED` (counts in the yield denominator), `FAILED_REFUNDED` (credits observed returned; excluded from the denominator). **Refund behaviour is unknown (E2, single secondary source) and defaults to "no refunds" until observed at T1.**
- **Retry limit per asset**: each shot may consume at most **3 generations** (1 initial + 2 re-rolls; automatic TRANSIENT retries ≤ 2 per asset per §5). The 4-generation retry reserve prioritizes identity shots; the 2-generation contingency is campaign-level. A shot that exhausts its allowance pauses the campaign for re-planning — it cannot draw on another shot's budget.
- **Below planned yield**: after each generation session the pace check runs — approved clips must be ≥ half of generations consumed so far (rounded up). Below pace, the campaign pauses for re-planning (stills curation, prompt rework, model reselect, fallback ladder §6.8) before further generations; the 12-generation cap is enforced pre-flight regardless of remaining daily credits.
- **Status: planning assumption (E3) — not experimentally demonstrated.** No claim is made that the 50% yield floor has been measured; it converts to evidence only from VS-1 production data in `usage_records` + review records.

**Assumptions and limitations (explicit):**

1. Credit costs are E1-verified against the official page as of 2026-11-29; Google states costs are "subject to change at any time" — T1 re-reads the in-app Settings before production.
2. Peak-hour video block (~2–5 PM UTC; the owner is UTC+0) constrains session timing (E1).
3. Free tier exports at 720p; the master is 720p-class (D-ADD-1; 1080p needs a paid plan or FFmpeg upscale — §6.7).
4. Failed-generation refunds are claimed by one secondary source only (E2) — **no budget line relies on refunds**; T1 records observed behaviour.
5. Flow model volatility is high (the official page lists Lite under a "Retiring" section; Omni 1.1 retires 2026-12-05) — the manifest's route fields make re-planning data, not surgery (R-01).
6. **The claim "an entire 30–60 s film can be generated for free because credits are free" is NOT made.** What is claimed: the complete visual workflow (8–12 stills + a 12-generation video envelope) fits the free daily allowance across a 2–3-generation-day campaign *if* the Generation Yield floor (§6.4.1) holds and the T1-measured stills cost lands in the viable scenario rows above. If Flow's allowance, availability or image costs disappoint, the stills-source ladder (§6.8) and Route C (Kaggle) are the fallbacks at the cost of slower generation.

### 6.5 Audio without mandatory expenditure (v2.1)

| Element | Source | License / rights |
|---|---|---|
| Narration | **Kokoro 82M local** — primary candidate, conditional on benchmark T-V on the actual machines (Machine A: Ryzen 5 5625U, 8 GB; Machine B: 16 GB, CPU/GPU uncharacterized, no dedicated GPU assumed) | Apache-2.0 (`CLEARED`); preset voices, no cloning |
| Character dialogue (optional) | Second Kokoro preset voice; or Gemini `gemini-3.8-flash-tts` free tier (exact model ID; data-use caveat — free-tier content marked for product improvement, E1) | `CLEARED` / `UNVERIFIED` resp. |
| Voice cloning | **GPT-SoVITS deferred** — official README CPU RTF ≈ 0.526 on an M4-class CPU (E1) is not dependable production throughput on CPU-only machines; any future cloning requires documented speaker consent | MIT (`CLEARED`); consent-gated |
| Subtitles | faster-whisper local alignment (MIT); `gemini-3.5-transcribe` free tier as hosted fallback | Clean |
| Music | YouTube Audio Library (copyright-safe, YPP-monetizable; **per-track attribution flag**) | Clean per track |
| SFX | YouTube Audio Library + CC0 (Pixabay/Freesound CC0 filter, per-asset license capture) | Clean per asset |
| Mix/loudness | FFmpeg on the owner's machine | n/a |

### 6.6 Laptop vs remote GPU split

- **Owner's laptop (CPU-only assumed, pending host probe):** script via free Gemini API text; registries/manifests; still review; subtitle alignment; FFmpeg assembly at 720p; QA; Notion review sync; YouTube upload. All light CPU work — 2 vCPU/8 GB is sufficient at 720p (v1 environment assessment).
- **Remote GPU (only if Route C is needed):** open-model clip generation on Kaggle T4 (LTX-Video 2B distilled / Wan2.1-1.3B); model evaluation on ZeroGPU. **For the default plan, no remote GPU is required at all** — Flow covers generation.
- Remote-GPU necessity answer (decision input for D-ADD-3): **not necessary for the first film if Route A performs as documented; necessary only as insurance if Flow's free tier fails the owner's validation tests.**

### 6.7 Assembly

FFmpeg on the laptop: 6 clips → sequence → dialogue/narration/music/SFX mix → burned-in subtitles from `TimedSegments` → loudness pass → **720p master, 16:9, 24 fps** (D-ADD-1). Optional 1080p container export via FFmpeg upscale is a cosmetic transform recorded in render metadata as `upscaled_from_720p` — QA reports it; YouTube publish metadata carries the disclosure. Publish path unchanged from v1 (M5/M6).

### 6.8 Fallback ladder (no automatic paid execution)

| Trigger | Response |
|---|---|
| Flow daily credits exhausted mid-film | Pause; resume next daily reset; reorder manifest to keep credit-heavy shots early |
| **Flow still images unviable** (T1-measured per-image cost lands in a non-viable scenario row of §6.4, or still quality inadequate for identity anchoring) | **Stills-source ladder — the owner retains the final choice of reference-image source:** 1) reduce the still set to the identity-critical minimum (3–4 character refs + 1 keyframe per identity shot); 2) Cloudflare Workers AI text-to-image — **only if every adoption precondition (HOSTED_GENERATION_ASSESSMENT §4.1) is met first; it is not assumed viable**; 3) Route C on Kaggle (PhotoMaker V2 / IP-Adapter for the character set, SD-class text-to-image for keyframes) — free and license-verified in the reuse assessment, but single-T4 fit must pass a T5-class validation before adoption — no VRAM claim is made without evidence; 4) external import of owner-created or CC0/stock stills through the Route D import pipeline with per-asset rights capture |
| Flow peak-hour block | Schedule sessions outside 2–5 PM UTC; use the window for stills/Agent work |
| Flow video generation unavailable/degraded (outage, policy change, model retirement) | Switch affected shots to Route C (Kaggle, LTX-Video 2B distilled — **fits one T4**, 16 GB) — free; slower; subject to the variable weekly quota |
| Kaggle quota exhausted too | Wait for weekly reset (quota floats); or ZeroGPU micro-tests; or **owner-approved** paid API (≈ $0.07/s; 48 s ≈ $3.40 + retries) — explicit approval event required |
| Voice TTS free quota exhausted | Switch to local Kokoro (no quota) |
| Everything free exhausted | `PAUSED_ALLOWANCE_EXHAUSTED`; owner decides: wait, re-route, or approve paid |

---

## 7. When Route C infrastructure gets built (the trigger, not before)

Route C implementation is triggered by **any** of:

1. Flow free tier fails owner tests T1–T3 (unusable allowance/availability) **and** the owner chooses to proceed at $0 — then Kaggle-assisted Route C is built at M3'.
2. Production demand exceeds ~2 films/month, making daily-credit pacing the bottleneck — then Modal programmatic Route C is built.
3. A shot's quality requirement demonstrably exceeds hosted-model capability (evidence from review rejections), justifying open-model control.

Before any trigger: the abstraction stays a written contract (this document), and validation stays at the owner-test level. This is the practical meaning of "avoid building a distributed-computing platform before the first production workflow needs one."

---

## 8. Decisions this document feeds

Consolidated in M0_ARCHITECTURE_REVISION §9: D-ADD-1 (720p master), D-ADD-2 (Flow as Route A primary — effectively confirmed by evidence), **D-ADD-3 (is remote GPU necessary for film 1? recommendation: no — defer)**, **D-ADD-4 (include the deferred remote-compute abstraction? recommendation: yes as written contract, no as code)**, D-ADD-5 (the exact $0 first-film route: §6.1–§6.5 above).

---

*No implementation is authorized by this document. M1 remains gated on owner approval.*
