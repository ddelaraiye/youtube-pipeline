# IMPLEMENTATION ROADMAP

**AI Video Production System — v2.2 (M0 cloud-compute addendum + owner delta revision + final closure pass incorporated)**
| | |
|---|---|
| Date | 2026-11-29 (v2.1 delta revision; v2.2 final closure pass the same day — corrections listed in M0_DELTA_CHANGELOG.md and M0_FINAL_CLOSURE_CHANGELOG.md) |
| Status | Submitted for owner review — **no implementation authorized before M0 approval** |
| Organizing rule | P1 — every milestone moves VS-1 (the first 30–60 s action short) closer to published |
| Changes from v1 | VS-1 defaults moved to $0 routes (Flow / local OSS TTS / 720p master); allowance ledger added to M1; remote-compute adapter explicitly deferred with triggers; owner validation tests T1–T7 + T-V inserted before production milestones |
| Changes in v2.1 | Orchestration recommendation resolved (LangGraph default per D-ADD-7); GPT-SoVITS adapter moved off the M3 critical path; VS-1 generation campaign re-budgeted (≥2-day floor / 3 planned days); media toolchain reduced (FFmpeg CLI + ffprobe + Python required) |
| Changes in v2.2 | VS-1 generation campaign reconciled to the canonical budget incl. still-image lines (12-generation video envelope + measured stills cost); Generation Yield metric adopted; T1/T-V acceptance criteria strengthened; M1 LangGraph boundary made explicit (SQLite authoritative for production state; LangGraph checkpoints for workflow execution progress only) |
| v2.2 corrections (same day) | M2/M3 live-provider boundary resolved (owner-directed): M2 text adapter validates on mocks, first live Gemini text calls only after owner validation + explicit authorization; M3 introduces live creative/voice integrations, validation-gated; M0.5/M1 distinction made explicit (M0 failures do not inherently block M1); scenario day counts recalculated per the ceiling rule — see M0_V2.2_CORRECTIONS_CHANGELOG.md |

---

## 1. Milestone dependency map (v2)

```text
M0 (this package + owner validation tests T1–T7, T-V) — owner gate
  └─ M1 Production infrastructure (jobs, state, storage, logging, service API,
       allowance ledger, orchestration skeleton per D-ADD-7)  ← authorized by M0 approval;
                                                            no live provider calls in M1
       └─ M2 Content intelligence (script → scenes → manifest v1; text-provider adapter
            validated on mocks; optional first live Gemini text calls only after owner
            validation + explicit authorization)
            └─ M3 Characters & creative providers (registry, Route A import route,
                 free voice adapters, cost+allowance metering)  ← live creative-generation and
                    voice-provider integrations, each validation-gated + owner-authorized
                 [Route C adapter — DEFERRED behind trigger, REMOTE_COMPUTE_ARCHITECTURE §7]
                 └─ M4 Media engine (inspect, mix, subtitle, render, checksum)  ← first real video
                      └─ M5 QA & editorial review (automated QA, Notion, approval)
                           └─ M6 YouTube distribution (upload, reconciliation)  ← VS-1 complete
                                └─ M7 Reliability & expansion (evidence-driven only,
                                     incl. Route C build if triggered)
```

No milestone starts before its predecessor's acceptance criteria are demonstrated with evidence (blueprint §26). **Live-call rule (owner-directed, applies package-wide): no milestone — including M0 approval, M1 and M2 mock-validated work — silently authorizes live API calls; every live free-tier call requires the relevant owner validation plus explicit owner authorization.**

---

## 2. Milestones

### M0.5 — Owner validation tests (zero cost, owner-executed)
**Purpose:** convert the addendum's E3/E4 assumptions into evidence before any implementation.
Contents: tests T1–T7 of M0_VERIFICATION_RECORD §5 — **T1 now includes the exact still-image cost measurement (balance before/after image generations) and the requirement that the complete visual workflow fits the 50-credit/day allowance** — plus **T-V, the Kokoro voice benchmark with the seven strengthened acceptance criteria (RTF ≤ 1.0 aggregate, completeness, intelligibility, naturalness, voice consistency, no severe persistent artifacts, resource usability) on a representative 60–90 s multi-segment narration**.
Acceptance: each test recorded PASS/FAIL with screenshots/notes. **Boundary (owner-directed, binding): M0 approval authorizes M1 infrastructure work; M0.5 validation failures do not inherently block M1.** Failures re-route the *production* plan via the fallback ladder — production-provider activation remains gated by the relevant successful tests **plus explicit owner authorization**, and any live free-tier call requires explicit authorization (production milestones M3+ additionally depend on a validated generation route).

### M1 — Production Infrastructure
**VS contribution:** a durable, recoverable job exists — the spine everything else attaches to.
Implement: SQLite + migrations (DATA_MODEL §8 core subset **+ `allowance_ledger`**); production job lifecycle + state machine (**+ `PAUSED_ALLOWANCE_EXHAUSTED`**); local `StorageBackend` + directory layout; structured logging + `events`; FastAPI service (job/asset/manifest/allowance/health endpoints); `.env` config with `paid_ops_enabled: false`; **orchestration skeleton per the D-ADD-7 recommendation — LangGraph embedded (MIT), with the explicit boundary: SQLite remains the sole authoritative store of production state (jobs, assets, approvals, costs, dependencies); LangGraph checkpoints manage workflow execution progress only (resume/interrupt of in-flight runs) and are never a second source of truth for production data; n8n self-hosted only if the owner selects the alternative**; checkpoint + operation-key mechanics.
Acceptance: as v1, plus — an allowance-consuming operation refuses pre-flight when the ledger window is exhausted (mock-backed test); paid call with `paid_ops_enabled=false` is impossible by construction (structural test).

### M2 — Content Intelligence
**VS contribution:** idea → validated manifest without manual scripting.
Implement: idea intake; text provider adapter (**default: Gemini API free-tier text**; Ollama+Qwen3-8B local fallback; **built and validated against mock providers — mock-backed acceptance is sufficient for M2 sign-off without any live call**); script generation + versioning; scene breakdown; **manifest route fields (A/B/C/D per shot)**; ACTION_CINEMATIC profile **720p v2**; manifest v1 schema + validator + versioning.
Acceptance: as v1, plus — manifest validates route assignments against provider capability declarations; a route re-assignment is a manifest version change that leaves unaffected assets untouched (P3 demonstrated); the text-provider adapter passes its mock test suite (no live call required for M2 acceptance).
**Live-call boundary (owner-directed):** the first live Gemini text-generation calls **may** occur in M2 only after (a) the relevant owner validation — owner-held API key, free-tier limits observed in the owner's account — and (b) **explicit owner authorization** recorded for that lane. No live call is authorized by the M0 package, by M1, or by M2's own milestones; until such authorization, M2 runs entirely on mocks and/or the local fallback.

### M3 — Characters and Creative Providers
**VS contribution:** the actual creative assets, with continuity and cost control.
Implement: Character Registry + version freeze + reference assets; Voice Profile Registry (+authorization records); **Route A import route (Flow)** with full provenance incl. credits consumed per generation; **Kokoro local voice adapter (narration; optional second preset voice profile for dialogue)**; **Gemini `gemini-3.8-flash-tts` free-tier adapter** (exact model ID, capability-declared, quota-aware, data-use caveat recorded); **GPT-SoVITS adapter: DEFERRED — not built in M3** (built only if a concrete dialogue requirement + documented speaker consent + a successful benchmark exist); TimingProvider (whisper local primary; gemini-3.5-transcribe free-tier fallback; provider-native timing kept as contract option); usage metering + budget gate + allowance ledger enforcement; asset registration from all four routes; provider error taxonomy incl. `QUOTA → PAUSED_ALLOWANCE_EXHAUSTED`.
Acceptance: as v1, plus — a Flow-imported asset carries route/credits/license provenance and passes validation only with license metadata; a free-tier voice asset is registrable with commercial-rights classification recorded; **no paid provider adapter is wired in this milestone by default**; over-allowance call is blocked by the ledger (mock-backed).
Gate note: M3 introduces the **live creative-generation and voice-provider integrations** — the first live hosted calls outside M2's owner-authorized text lane (Flow Route A import; hosted Gemini TTS free-tier adapter). Every live free-tier call remains subject to the relevant owner validation (T1–T3 for Flow; T-V for the local Kokoro lane) **plus explicit owner authorization**; Flow and other visual-generation calls additionally carry their own content/rights validation (T2, T7). Paid lanes remain disabled pending the explicit owner ceremony.

### M4 — Media Production Engine
As v1 (ffprobe inspection; sequencing; mixing incl. generated-clip native audio handling; subtitles from `TimedSegments`; FFmpeg render; checksums), with: **720p-master encode profile**; flagged `upscaled_from_720p` optional export; render metadata records source resolutions per clip; **render stack = FFmpeg CLI (invoked via Python subprocess) + ffprobe + our Python orchestration — no ffmpeg-python/auto-editor dependency in M4; MoviePy added only for a demonstrated per-operation need; the exact FFmpeg binary and its build configuration recorded at milestone start (license record, ADR-019)**.
Acceptance: as v1, adjusted for 720p profile targets.

### M5 — QA and Editorial Review / M6 — YouTube Distribution
Unchanged from v1 (automated QA categories; Notion sync; checksum-bound approval; upload reconciliation; private-first publish). QA additions: **AI-content disclosure is assessed per scene at publish QA (content-conditional rule — realistic synthetic content discloses; clearly unrealistic/stylised content generally does not; AI-generated music with a main focus assessed separately), with SynthID/provenance recorded independently of the YouTube disclosure setting**; allowance-report check included in the QA report.

### M7 — Reliability and Expansion (evidence-driven only)
Unchanged from v1, plus: **Route C build is a first-class M7 item only when its trigger fires** (REMOTE_COMPUTE_ARCHITECTURE §7): Kaggle-assisted worker template → Modal programmatic adapter, behind the specified `RemoteComputeProvider` contract. Each item requires the observed trigger + owner approval.

---

## 3. VS-1 concrete production plan (v2)

| Element | Plan |
|---|---|
| Format | ACTION_CINEMATIC v2, 45–55 s target, **1280×720 @ 24 fps**, 16:9 |
| Character | 1 registered character ("Kade"), ≥3 approved reference images, frozen version; **no cloned voice — Kokoro cast voice (benchmark T-V)** |
| Shots | 6 × 8 s: 2 environment (Flow text-to-video) + 4 identity (Flow image-to-video from approved keyframes); 2 chained transitions |
| Generation cadence | Stills curated first; **canonical campaign budget (v2.2, REMOTE_COMPUTE_ARCHITECTURE §6.4): 6 + 4 + 2 = max 12 video generations = 120 credits (Veo 3.1 Lite @ 720p, 10 credits/generation; sessions outside 2–5 PM UTC) + still-image budget lines (8–12 approved stills, per-image cost measured at T1)** → 2 generation days planned, 3 with contingency; Generation Yield floor 50% (§6.4.1); ≤2 re-rolls per asset, per-asset cap 3 generations |
| Audio | Kokoro narration + optional preset dialogue voice; Gemini TTS free tier optional (data-use caveat); YouTube Audio Library music + CC0 SFX; FFmpeg mix + loudness pass |
| Subtitles | faster-whisper local alignment; burned-in |
| Gates | Automated QA → Notion review → checksum-bound approval → private/unlisted upload |
| Budget cap | **$0 mandatory** (paid lanes disabled; enablement requires owner ceremony) |

**Calendar estimate:** M1 ≈ 1–2 weeks; M2 ≈ 1 week; M3 ≈ 1–2 weeks; M4 ≈ 1–2 weeks; M5 ≈ 1 week; M6 ≈ 1 week (OAuth verification time owner-controlled); VS-1 visual generation campaign ≈ **3–6 calendar days** (canonical budget: 1 stills/curation day + 2–3 generation days at 50 credits/day + review gaps; paid-stills scenarios may extend per REMOTE_COMPUTE_ARCHITECTURE §6.4) inside M3–M5 overlap. Dates stay owner-driven; the plan is sequenced, not scheduled.

---

## 4. Second validation (format independence) — unchanged
One ANIMATED_EXPLAINER or FACELESS_DOCUMENTARY production through the same engine after VS-1 (blueprint §23).

## 5. Deferral discipline — unchanged, one addition
Route C implementation joins ARCHITECTURE §6.2 with the REMOTE_COMPUTE_ARCHITECTURE §7 triggers. Review rule stands: an implementation PR without a VS contribution or observed trigger is rejected.

## 6. Testing strategy — unchanged in shape, extended
Mock-default CI (zero provider calls, zero allowance burn) extended to: ledger pre-flight blocking; `PAUSED_ALLOWANCE_EXHAUSTED` transitions; route-field re-assignment with asset survival; 720p render profile. Live free-tier runs are explicitly-tagged, owner-authorized integration tests that consume only documented free allowances.
