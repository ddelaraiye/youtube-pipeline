# ZERO COST IMPLEMENTATION PLAN

**AI Video Production System — $0 mandatory expenditure plan (v2.2, final closure pass)**
| | |
|---|---|
| Date | 2026-11-29 (v2.1 delta revision; v2.2 final closure pass the same day — corrections listed in M0_FINAL_CLOSURE_CHANGELOG.md) |
| Status | Submitted for owner review — policy and controls; no implementation |
| v2.1 deltas | VS-1 cost envelope aligned to the computed Flow credit budget; voice lane simplified (GPT-SoVITS deferred); Cloudflare removed from the default plan; ledger records observed allowance values and per-generation billing |
| v2.2 deltas | Visual budget completed: still-image budget lines (character references + keyframes) added as measured-at-T1 quantities; Generation Yield metric replaces ambiguous acceptance-rate phrasing (§7); ledger gains FLOW_IMAGE_CREDITS config |
| Binding basis | Owner instruction: "$0 mandatory implementation expenditure", "Do not add payment cards or activate paid resources on the owner's behalf", "A free allowance being exhausted must result in a paused job or alternative approved route, never automatic paid execution" |

---

## 1. Cost policy (binding)

1. **Default state of the system: zero paid operations.** The environment configuration ships with `paid_ops_enabled: false`. Every paid API call in code is behind that flag; with the flag off, paid calls are impossible by construction (extends PROVIDER_CONTRACTS §6 mock/CI guarantee to a runtime guarantee).
2. **Enablement of any paid resource is a three-step ceremony:** (a) owner instruction naming the provider and budget, (b) recorded approval event (`APPROVAL_PAID_OPS_ENABLED` in `events`), (c) re-verification of prices/regions/ToS per PROVIDER_CONTRACTS §9 checklist. Partial enablement per provider is supported (e.g., Fish Audio yes, Gemini API video no).
3. **No payment cards, no subscriptions, no trials, no paid tiers are created or activated by the agent. Ever.** Offers that require a card (Google AI trials, student offers, Google Cloud trial, RunPod top-ups) are recorded as **owner-decision routes** with their auto-conversion risks spelled out, and executed only by the owner.
4. **Allowance exhaustion ≠ spending.** `QUOTA`/`BUDGET` errors move the job to `PAUSED_ALLOWANCE_EXHAUSTED` and wait for the allowance window or an owner decision. No code path automatically switches to a paid provider.
5. **Free ≠ licensed.** An asset may only enter a published production when its effective rights status is `CLEARED` or `CONDITIONALLY_CLEARED` with conditions met (FREE_TOOL_ASSESSMENT §0/§5). `UNVERIFIED`/`PROHIBITED` assets are quarantined to development.
6. **Distinguish allowance classes** in the ledger: `PERMANENT_FREE` (e.g., local OSS), `RECURRING_ALLOWANCE` (Flow 50/day, Kaggle 30 h/week, Modal $30/mo, Workers AI neurons/day, Gemini free tier), `INTRODUCTORY_CREDITS` (Lightning 30, Google Cloud $300 — owner-decision), `TRIAL` (card-required; owner-decision), `PAID` (approval-gated).

---

## 2. The first film's cost envelope (v2.1)

| Category | v1 estimate (2026-11-29 morning) | v2.1 plan |
|---|---|---|
| Visual generation | $5–20 (Gemini API) | **$0** — Flow free daily credits; **canonical campaign budget (v2.2, REMOTE_COMPUTE_ARCHITECTURE §6.4): 12-generation video envelope = 120 credits max (6 initial + 4 retry + 2 contingency) + still-image budget lines (8–12 approved stills; per-image cost E4, measured at T1, scenario ladder defined) → 2–3 generation days at the 50/day allowance, 3–6 calendar days typical**; fallback Kaggle (free, variable quota) |
| Voice/TTS | minor paid (Fish Audio) | **$0** — Kokoro local narration (benchmark T-V); optional second preset voice or Gemini TTS free tier for dialogue; **GPT-SoVITS deferred** |
| Subtitles | $0 | **$0** (unchanged — local whisper) |
| Music/SFX | licensed/free-library imports | **$0** — YouTube Audio Library/CC0 (unchanged; per-asset license capture) |
| Script/research | $0 (mock/free tier) | **$0** — Gemini API free text tier; local LLM for sensitive drafts (free-tier data-use caveat, E1) |
| Compute/hosting | local host | **$0** — local host; remote GPU only as free experimental fallback (Kaggle); Cloudflare Workers AI removed from the default plan (optional, verification-gated) |
| Publishing | $0 (YouTube API quota) | **$0** (unchanged) |
| **Mandatory total** | **~$5–25** | **$0** |

Non-mandatory, approval-gated lanes that remain documented (not activated): Gemini API video (~$0.07/s; whole film ≈ $3.40 + retries), Fish Audio Plus (commercial TTS, from $5.50/mo first-year pricing, E1), ElevenLabs paid tiers, Flow AI Plus/Pro monthly credits ($4.99/$19.99 US list, market pricing unverified for Ghana), RunPod paid GPUs, Google Cloud trial (card required).

---

## 3. Owner-decision routes that involve cards (recorded, not executed)

| Offer | Value | Card requirement | Auto-conversion risk | Verdict |
|---|---|---|---|---|
| Google AI Pro/Ultra **free trial** | Flow monthly credits + higher limits | Yes (card validated at signup) | Yes — converts to paid unless cancelled ahead of cycle | Owner decision; if taken, calendar the cancellation date |
| **Google One student offer** (Ghana is on the official country list) | 1 year Google AI **Plus** free (27 Sub-Saharan African countries; deadline 31 Dec 2026 reported) | Yes — "Complete the subscription flow, including adding a form of payment" (official help page) | Yes — converts to regular paid plan at offer end | Owner decision; only if the owner qualifies and accepts card-on-file + conversion risk |
| Google Cloud $300 trial | Vertex AI Veo 3.1 access | Yes | Billed after credit exhaustion unless closed | Owner decision; unnecessary for film 1 |

**Note:** these offers would *raise* quality/limits but are **not required** for the $0 first film. The default plan never assumes them.

---

## 4. Free-allowance ledger (design extension to DATA_MODEL §9)

New table `allowance_ledger` (SQLite, alongside `usage_records`):

```text
allowance_ledger(
  id, provider_id, allowance_class,      -- PERMANENT_FREE|RECURRING_ALLOWANCE|INTRODUCTORY|TRIAL|PAID
  window_type,                           -- DAY|WEEK|MONTH|ONE_TIME
  window_start, window_end,
  units_granted, units_type,             -- flow_credits | gpu_hours | neurons | api_requests | usd_cents
  units_used, source_usage_ids,          -- FKs to usage_records rows consumed
  balance_snapshot, recorded_at
)
```

Rules:

- Every adapter `UsageReport` with `is_paid = false` still writes a `usage_records` row **and** consumes ledger units (flow credits per **generation** — Google bills per generation, not per request, and one request may produce two videos (E1) — GPU-seconds on Kaggle, neurons on Workers AI, requests on Gemini).
- The ledger's `units_granted` per provider is configuration (FLOW_DAILY_CREDITS=50, **FLOW_IMAGE_CREDITS=<observed at T1 — the measured per-image cost, or 0 if images are confirmed free; drives the still-image budget lines of the campaign budget>**, KAGGLE_WEEKLY_GPU_H=**observed** (quota floats with demand; never hardcode 30), WORKERS_AI_NEURONS_DAY=10000 (only if the optional route is adopted), GEMINI_FREE_RPD=<observed>), corrected after owner tests T1/T3/T4.
- **Alerts at 80% of a window's budget** surface on the Notion job page; at 100%, dependent generation operations refuse with `QUOTA` before any provider call is attempted (pre-flight check against the ledger — same pattern as the v1 budget gate ADR-008).
- A weekly `allowance_report` event summarizes consumption; it is the owner's visibility instrument (a number on the job page, not a dashboard — consistent with ARCHITECTURE §11).

---

## 5. Cost-control behaviours (extends v1 §11/§12)

| Behaviour | v1 | v2 extension |
|---|---|---|
| Pre-flight estimate | Required for paid calls | Required for **all** generation calls; free calls also check the allowance ledger first |
| Budget gate | Per-job cap, default 25 USD | **Default paid cap $0**; allowance gates per provider window; both enforced pre-call |
| Idempotency keys | Prevent duplicate paid calls | Same keys now also prevent duplicate **allowance burn** on retries |
| Fingerprint reuse | Prevent regeneration of unchanged assets | Unchanged — now the main defense of a *daily* credit budget |
| Retry policy | ≤3 TRANSIENT retries | ≤2 automatic retries per asset for allowance-consuming operations (tightened; each retry ledgered) |
| Free-tier/mock in tests | Mock providers in CI | Unchanged; live free-tier calls additionally gated by owner-run validation tests |
| Paid fallback | Budget-gated | **Forbidden automatically**; manual re-route through `PAUSED_*` states only |

---

## 6. Spend-avoidance engineering on the first film (concrete practices)

1. **Stills before clips** (REMOTE_COMPUTE_ARCHITECTURE §6.2): curation happens at the cheapest layer.
2. **Environment shots text-to-video, identity shots image-to-video:** reference anchoring cuts identity-failure retries, the most expensive failure mode.
3. **One generation session/day outside the peak block, sized to the daily allowance; leftovers are not rollable, so the session plans the full 50 credits — counted in generations (Lite = 5 clips/day max), not requests, and with multi-output per request disabled** (a request can generate 2 videos, E1).
4. **Manifest route fields are data:** a mid-production provider change re-targets remaining shots without regenerating completed ones (P3 dependency scoping).
5. **Chaining for continuity** reduces re-roll demand (last-frame chaining for the two action transitions).

---

## 7. What would change the "$0" answer (monitoring triggers)

| Trigger | Monitoring | Response |
|---|---|---|
| Flow free tier degrades (credits cut, peak window widened, region restricted, model retirement) | Owner test T1 + weekly allowance report | Re-route to Kaggle (free) or owner-approved paid; never automatic |
| Gemini free-tier TTS/transcribe listing changes after its "through December 31, 2026" qualifier (E1) | Re-check model pages at adapter go-live and before each production | Fall back to local Kokoro (no quota); no paid switch without approval |
| **Generation Yield below the 50% planning floor** (approved clips < half of generations consumed, pace check per REMOTE_COMPUTE_ARCHITECTURE §6.4.1) — or First-Attempt Acceptance < 50% on identity shots | QA/review records + yield accounting (GENERATED / FAILED_BILLED / FAILED_REFUNDED ledger outcomes) | Pause the campaign for re-planning: improve stills curation and prompts before spending further reserve credits; the 12-generation cap is enforced pre-flight regardless of remaining daily credits |
| Kaggle quota reduced or GPU access revoked | Allowance ledger (observed weekly values) | Colab/Modal lanes; assess at that moment |
| Any provider adds a card wall to a previously cardless free tier | Verification checklist at each adapter go-live | Stop using the provider for new work; owner decision recorded |

---

## 8. Compliance checklist (the agent's own constraints)

- [x] No accounts created during this assessment (none were).
- [x] No payment methods added; card-required offers documented only.
- [x] No paid resources activated; no API keys requested.
- [x] All recommendations default to permanent-free or recurring-free allowances.
- [x] Allowance classes distinguished throughout.
- [x] Commercial-use rights assessed separately from free access (HOSTED_GENERATION_ASSESSMENT §7).
- [x] Allowance exhaustion design = pause/re-route, never automatic paid execution.

---

*This plan is part of the M0 approval package. M1 authorization and any paid-lane enablement remain owner decisions.*
