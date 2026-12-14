# M0 FINAL CLOSURE CHANGELOG

**Owner-directed final closure pass — Production Budget and Validation Criteria (v2.1 → v2.2)**
| | |
|---|---|
| Date | 2026-11-29 |
| Authority | Owner's "M0 Final Closure Pass" directive (v2.1 package reviewed; architecture substantially accepted in direction). Targeted closure of four issues; no discovery restarted, no redesign, no approved decision replaced, no scope expansion |
| Discipline | Nothing implemented; no accounts created; no payment methods added; no paid resources activated; no paid API calls executed; no services deployed; no content published; M1 not started. LangGraph remains the recommended M1 default with **SQLite authoritative for production state and LangGraph checkpoints managing workflow execution progress only** |
| Evidence | No new external evidence was fetched. All cited sources were accessed 2026-11-29 during the v2.1 delta revision and remain current for this pass; the v2.2 corrections are definitional, arithmetic and consistency corrections applied on top of that evidence base |
| Documents revised | REMOTE_COMPUTE_ARCHITECTURE (canonical budget), M0_VERIFICATION_RECORD, HOSTED_GENERATION_ASSESSMENT, ZERO_COST_IMPLEMENTATION_PLAN, FREE_TOOL_ASSESSMENT, IMPLEMENTATION_ROADMAP; one cadence line in M0_ARCHITECTURE_REVISION and one stale orchestration line + a v2.2 note in M0_REVIEW_PACKAGE (consistency fixes); this changelog is new. Package refreshed as `ai-video-production-M0-package-v2.2.zip`. **Post-review corrections (2026-11-29): scenario day counts recalculated per the owner's ceiling rule and the M2/M3 + M0.5/M1 boundaries resolved — recorded in M0_V2.2_CORRECTIONS_CHANGELOG.md** |

---

## A. Issue 1 — the complete Flow visual-generation budget (stills included)

**Defect closed:** the VS-1 campaign budget excluded the required 8–12 Flow still images while character reference images and storyboard/keyframe stills remain required dependencies of the visual workflow. A budget that omits a required stage is not a production budget.

**Corrections (REMOTE_COMPUTE_ARCHITECTURE §6.0, §6.2, §6.4, §6.8; M0_VERIFICATION_RECORD §4.1/§4.10/T1; HOSTED_GENERATION_ASSESSMENT §2.2; FREE_TOOL_ASSESSMENT §1/§8; ZERO_COST_IMPLEMENTATION_PLAN §2/§4):**

1. **Two separate still-image budget lines** now exist alongside the video envelope:
   - **Line 1 — character reference images:** 3–4 approved stills (front/profile/action [+ optional wardrobe variant]), generated once and frozen with the character-version freeze.
   - **Line 2 — storyboard/keyframe stills:** 5–8 approved stills (one keyframe per identity shot + 1–2 style alternates + 0–2 environment frames), curated before any clip is animated.
   - Total: **8–12 approved stills**, plus a curation margin of ≤ 4 re-roll attempts **if** images turn out to be paid → a planning envelope of 12–16 image generations when paid.
2. **The exact owner validation for the unknown image cost** is now written into test T1 (M0_VERIFICATION_RECORD §5): record the displayed credit balance → generate one image → re-read the balance → repeat with a second image (and once at another size/aspect if selectable); the balance delta is the per-image cost; confirm attaching reference images alone consumes nothing; record whether the in-app Settings shows an image row at all (the official credit page publishes none — E1 absence; one secondary source claims images are free — E2, valid only once observed).
3. **T1 pass criteria updated:** the test passes only when the per-image cost is recorded (or images are confirmed free) **and** the complete visual workflow — 8–12 stills + the 12-generation video envelope, including reserves — is shown arithmetically to fit the 50-credit/day allowance over the planned generation days, with the resulting scenario row recorded.
4. **Full-campaign scenarios computed** (video envelope 120 credits + 12–16 paid image generations; day counts = ⌈total credits ÷ 50⌉, recalculated per the owner's ceiling rule — *corrected 2026-11-29, see M0_V2.2_CORRECTIONS_CHANGELOG.md*): 0 credits/image → 120 total, **3 days**; 1 → 132–136, **3 days**; 2 → 144–152, **3 days minimum** (3–4 across the range — a 4th day only if spend passes 150 credits, i.e. the full re-roll margin case; chosen schedule plans 3); 5 → 180–200, **4 days**; 10 → 240–280, **5–6 days** (chosen schedule planned at 5, 6th day contingency; owner review before committing); ≥24 → 408–504 credits, **9–11 days** — **stills not viable on Flow credits; the stills-source ladder engages**. All arithmetic computed in `scripts/closure_budget_calc.py`; the calculated range and the chosen schedule are stated separately in the scenario table.
5. **Fallback if Flow images are not viable — the stills-source ladder** (REMOTE_COMPUTE_ARCHITECTURE §6.8), with feasibility and rights assessed per rung and **the owner retaining the final choice of reference-image source**: (1) reduce the still set to the identity-critical minimum; (2) Cloudflare Workers AI — **only after every adoption precondition (HOSTED_GENERATION_ASSESSMENT §4.1) is met; it is not assumed viable** (rights `UNVERIFIED`, E3); (3) Route C on Kaggle — PhotoMaker V2 / IP-Adapter for the character set, SD-class text-to-image for keyframes; licenses verified in the reuse assessment (`CLEARED`/`CONDITIONALLY_CLEARED`), but single-T4 fit must pass a T5-class validation before adoption — no VRAM claim is made without evidence; (4) external import of owner-created or CC0/stock stills through the Route D pipeline with per-asset rights capture.
6. **Feasibility wording corrected:** the VS-1 answer in REMOTE_COMPUTE_ARCHITECTURE §6.0 now states explicitly that until T1 records the image cost, the complete visual pipeline is **conditionally** $0-feasible — the status cannot be upgraded while a required stage has an unmeasured cost.

## B. Issue 2 — the Generation Yield metric (replaces ambiguous acceptance-rate phrasing)

**Defect closed:** "50% first-pass acceptance" and "retry acceptance rate" were ambiguous and appeared without accounting rules.

**Definition (REMOTE_COMPUTE_ARCHITECTURE §6.4.1 — canonical; referenced from ZERO_COST_IMPLEMENTATION_PLAN §7, IMPLEMENTATION_ROADMAP §3, M0_VERIFICATION_RECORD §4.10/§7):**

- **Generation Yield = Approved usable video clips ÷ Total video generations × 100.** VS-1 planning floor: **six approved clips within at most twelve video generations = 50%**.
- **First-Attempt Acceptance tracked separately** (shots approved on their first generation ÷ shots attempted); planning assumption ≥ 50% (≥ 3 of 6) after stills curation; below that, the stills/prompt pipeline improves before further reserve credits are spent.
- **Approved usable clip** = matches storyboard intent + identity matches the approved reference set (identity shots) + passes technical QA + approved in checksum-recorded human review. A trim counts; a regeneration does not.
- **Generation attempt** = one billable video generation operation against a shot (per-generation billing, E1; a two-video request = two attempts; multi-output disabled).
- **Failed/refunded recording:** ledger outcomes `GENERATED` / `FAILED_BILLED` (counts in the denominator) / `FAILED_REFUNDED` (observed credit return; excluded from the denominator). **Default is "no refunds" until T1 observes otherwise** (E2, single source; no budget relies on refunds).
- **Retry limits:** per-asset cap 3 generations (1 initial + 2 re-rolls; automatic TRANSIENT retries ≤ 2 per asset); the 4-generation retry reserve prioritizes identity shots; the 2-generation contingency is campaign-level; a shot cannot draw on another shot's budget.
- **Below planned yield:** after each session, approved clips must be ≥ half of generations consumed (rounded up); below pace the campaign pauses for re-planning (stills curation, prompts, model reselect, fallback ladder) before further generations; the 12-generation cap is enforced pre-flight by the allowance ledger regardless of remaining daily credits.
- **Reconciliation of the allocations:** 6 initial + 4 retry + 2 contingency = **12 generations = 120 credits**; yield scenarios 6/6 = 100% (60 cr), 6/8 = 75% (80), 6/10 = 60% (100), 6/12 = 50% (120).
- **Status: planning assumption (E3) — not experimentally demonstrated.** No claim of measurement; it converts to evidence only from VS-1 production data in `usage_records` + review records. The ZERO_COST_IMPLEMENTATION_PLAN §7 monitoring trigger now reads on the metric, not on the old phrase.

## C. Issue 3 — T-V Kokoro benchmark acceptance strengthened

**Defect closed:** the T-V pass criterion ("RTF ≤ 1.0 with acceptable quality") was too loose to arbitrate a production commitment. The test and the both-machine plan are unchanged; the acceptance criteria are now seven explicit conditions (M0_VERIFICATION_RECORD §5 T-V; HOSTED_GENERATION_ASSESSMENT §5.5), all required on **at least one** existing machine — no arbitrary hardware requirements:

1. **RTF ≤ 1.0** aggregate over the full narration (per-segment values recorded; one segment above 1.0 with an aggregate pass = *marginal*, decided by the owner).
2. **Completeness** — every segment synthesizes end-to-end; no crashes, truncation, empty or incomplete output.
3. **Intelligibility** — every word intelligible at normal playback on ordinary speakers/headphones.
4. **Naturalness** — prosody acceptable for a narration track in a stylised action short without per-line re-takes beyond minor prompt tweaks.
5. **Voice consistency** — the same preset voice consistent in timbre, level and pace across all segments.
6. **No severe persistent audio artifacts** — no sustained clicks, dropouts, warbling or metallic distortion; isolated, infrequent artifacts acceptable if one re-take removes them.
7. **Resources** — measured peak memory within the machine's capacity without unusable swapping; the machine remains practically usable during synthesis (browser/editor responsive; concurrent operations practical).

Material: a representative **60–90 s narration divided into 4–6 segments of 15–30 s**. Record per machine: full specs (CPU/RAM/OS/Python/runtime/backend/quantization), synthesis duration per segment and total, RTF per segment + aggregate, measured peak memory, audio output (format/sample rate/duration/sizes), structured owner quality assessment (intelligibility / naturalness / artifacts / consistency). Failure on both machines re-routes narration before production, not during.

## D. Issue 4 — campaign estimates reconciled into one canonical budget

**Defect closed:** the package quoted inconsistent figures — REMOTE_COMPUTE_ARCHITECTURE §6.4 said "60–120 credits ≈ 2–3 production days… 4–5 with contingency", HOSTED_GENERATION_ASSESSMENT §2.5 and FREE_TOOL_ASSESSMENT §3 said "100–140 credits ≈ 3 production days", IMPLEMENTATION_ROADMAP §3 said "2–5 days", and none separated stills cost from the video envelope. All are now replaced by the single canonical budget (REMOTE_COMPUTE_ARCHITECTURE §6.4, summary table; restated in M0_VERIFICATION_RECORD §4.10):

| # | Estimate | Canonical value |
|---|---|---|
| 1 | Total video generation credits | **60 floor → 120 max** (12 generations × 10, Veo 3.1 Lite 8-s @ 720p) |
| 2 | Required generation days at the actual daily allowance (50/day) | **2 planned** (100 cr = 50 + 50); **3 with contingency** (120 cr); 2 is the mathematical floor |
| 3 | Calendar duration, including review and waiting | **3–6 calendar days typical, owner-paced** (1 stills/curation day + 2–3 generation days + same/next-day review gaps); paid-stills scenarios may extend |
| 4 | Still-image costs | **E4 until T1 measures the per-image cost**; two budget lines (3–4 character references + 5–8 keyframes = 8–12 approved; 12–16 image generations if paid); scenario ladder 0 → 120 cr total up to ≥ 24 cr/image → not viable |
| 5 | Retry and contingency reserves | **40 credits** (4 generations, identity-shot priority) + **20 credits** (2 generations, campaign-level); per-asset cap 3 generations; Generation Yield floor 50% |

Reconciled in: REMOTE_COMPUTE_ARCHITECTURE §6.0/§6.4, HOSTED_GENERATION_ASSESSMENT §2.5, FREE_TOOL_ASSESSMENT §3, ZERO_COST_IMPLEMENTATION_PLAN §2, IMPLEMENTATION_ROADMAP §3 + M0.5, M0_VERIFICATION_RECORD §2/§4.1/§4.10/T1, and the §7 cadence line of M0_ARCHITECTURE_REVISION. IMPLEMENTATION_ROADMAP §3's calendar estimate now reads "3–6 calendar days" on the same basis.

## E. Issue 5 — implementation boundaries preserved (unchanged, restated for the record)

No implementation of any kind occurred in this pass. No accounts, payment methods, paid resources, paid API calls, deployments, or publications. Nothing in the package activates Cloudflare Workers AI (optional, verification-gated), changes the four-status rights scheme, or reopens approved decisions. **M1 boundary made explicit in IMPLEMENTATION_ROADMAP M1:** LangGraph (MIT, embedded) is the recommended orchestration default; **SQLite remains the sole authoritative store of production state** (jobs, assets, approvals, costs, dependencies); **LangGraph checkpoints manage workflow execution progress only** (resume/interrupt of in-flight runs) and are never a second source of truth for production data. No multi-agent complexity, no additional orchestration infrastructure.

## F. Final assessment (requested by the owner)

1. **Uncertainties now resolved (defined and made consistent — not converted into verified facts):** the campaign budget is complete — the required still images are budget lines with a defined owner measurement procedure and a computed scenario ladder; the acceptance assumption is a computable metric with full accounting rules (attempts, failures, refunds, retry caps, below-yield response) and its allocations reconcile (6 + 4 + 2 = 12 = 120 credits = 50% floor); the T-V benchmark has measurable acceptance criteria; one canonical budget now appears identically across the package; the previously inconsistent figures (100–140 credits, "4–8 sessions" residue, "2–5 days") are withdrawn.
2. **Still requiring owner-executed validation (none may be marked passed without owner evidence):** **T1** — Flow in-app costs incl. the **per-image cost of stills** (this single measurement selects the campaign's scenario row), peak-block behaviour, refund observation, export viability; **T2** — 720p export/watermark round-trip; **T3** — daily allowance reality; **T4–T6** — Kaggle lane (free GPU access, single-T4 model fit, transfer); **T7** — rights audit for monetized use (Flow/Gemini/Cloudflare outputs; assigns the four statuses with citations); **T-V** — Kokoro benchmark against the seven criteria on Machine A and Machine B; plus the `environment_check.py` host probe. The Generation Yield ≥ 50% and First-Attempt Acceptance ≥ 50% figures remain **planning assumptions (E3)** until VS-1 production data exists.
3. **Is the complete VS-1 workflow $0-feasible?** **Conditionally feasible — not yet demonstrated.** Every stage has a free default route with E1-verified allowances or a no-quota local path, and the arithmetic shows the complete visual workflow fits the free allowance in the plausible cost scenarios. But the demonstration requires: T1–T3 passing with the measured stills cost landing in a viable scenario row (viable through ~5–10 credits/image with a longer calendar; ≥ ~10 credits/image → owner review; stills not viable → stills-source ladder, owner's choice), T-V passing on at least one machine, T7 clearing monetized use, and the yield floor holding in production. **The claim "genuinely $0-feasible" is NOT made while T1's image-cost measurement is outstanding.**
4. **Is M0 ready for owner approval?** **Yes — ready for owner review and approval.** The package is internally consistent (closure contradiction check in §G), every material claim carries an evidence class with source and access date, every open item has an owner test or a documented fallback, the budget is complete, and the approval boundaries are explicit. M0 approval authorizes M1 plus the owner's zero-cost validation tests only — production milestones, paid lanes and publishing stay gated.
5. **What M1 would be authorized to implement if separately approved:** production infrastructure only — SQLite schema + migrations (DATA_MODEL core subset + `allowance_ledger`); production job lifecycle and state machine (incl. `PAUSED_ALLOWANCE_EXHAUSTED`); local `StorageBackend` + directory layout; structured logging + `events`; FastAPI service (job/asset/manifest/allowance/health endpoints); `.env` config with `paid_ops_enabled: false`; **LangGraph embedded orchestration skeleton** (SQLite authoritative for production state; LangGraph checkpoints for workflow execution progress only); checkpoint + operation-key mechanics; acceptance demonstrated with mock-backed tests (allowance pre-flight refusal; structural impossibility of paid calls with the flag off). **Not** included: provider accounts or API keys, any live provider call (M1 runs entirely without live calls; the M2 text lane validates on mocks with its optional first live Gemini text calls requiring owner validation + explicit authorization; live creative-generation and voice-provider integrations arrive at M3, validation-gated — see M0_V2.2_CORRECTIONS_CHANGELOG.md §2), any paid adapter, any deployment beyond the local host, any publishing. M2+ remain gated by M1's acceptance as before.

## G. Correction classification (per the established six-category convention)

- **Corrections supported by verified evidence (E1) — definitional/arithmetic on top of it:** still-image budget lines built from the E1 credit-page structure (no image row published); video envelope from the E1 per-model cost table (Lite 10; per-generation billing); generation-day counts (60/100/120 credits vs 50/day); campaign-summary separation into the five owner-required estimate classes; T1/T-V acceptance criteria; the LangGraph/SQLite authority boundary (decision D-ADD-7 consequence, previously approved direction).
- **Secondary-source findings relied on (E2), re-verify before reliance:** "images are free on Flow" (single source — valid only once observed at T1); refund behaviour (single source — default remains "no refunds").
- **Remaining assumptions (E3):** Generation Yield ≥ 50% and First-Attempt Acceptance ≥ 50% (planning assumptions, not demonstrated); Flow reference/ingredients pricing deltas and reference-count limits; Gemini free-tier exact RPD; Flow/Gemini/Cloudflare output commercial rights pending T7; Ghana-local paid-plan pricing (irrelevant to the $0 plan).
- **Owner tests still required (E4 — none claimed passed):** T1 (incl. the new per-image cost measurement), T2, T3, T4–T6, T7, T-V, host probe.
- **Decisions recommended for owner approval (unchanged from v2.1, restated):** D-ADD-2 Flow Route A; D-ADD-3 Kaggle as experiment fallback; D-ADD-4 no remote-GPU build for film 1; D-ADD-5 abstraction as written contract only; D-ADD-6 the §6.0 route subject to tests; D-ADD-7 LangGraph default; D-ADD-1 720p master; D-ADD-8 decline card offers by default. **New owner choice to record before production:** the reference-image source if Flow stills prove unviable (stills-source ladder, §A.5).
- **Decisions already approved and preserved (not reopened):** $0-first strategy; Flow as Route A; four routes → one data model; provider abstraction; P10 hardware independence; character registry/version freeze; provenance + dependency-scoped regeneration; pause-not-pay + allowance ledger; specified-but-deferred `RemoteComputeProvider`; checksum-bound human approval; private-first gated publishing; reuse-before-building conclusions; the ten foundational system capabilities.

## H. Consistency and contradiction check — result

Pass, after fixing the following (all resolved in this pass):

1. HOSTED_GENERATION_ASSESSMENT §2.5 and FREE_TOOL_ASSESSMENT §3 carried "100–140 credits ≈ 3 production days", inconsistent with REMOTE_COMPUTE_ARCHITECTURE §6.4's "60–120 credits" — replaced everywhere with the canonical envelope (120 max + stills scenarios).
2. M0_ARCHITECTURE_REVISION §7 cadence line still read "3 planned production days, 4–5 with re-roll contingency" — replaced with the canonical budget.
3. ZERO_COST_IMPLEMENTATION_PLAN §7 still keyed a trigger on "retry acceptance rate" — re-keyed to the Generation Yield metric.
4. IMPLEMENTATION_ROADMAP §3 calendar "2–5 days" — aligned to "3–6 calendar days" on the canonical basis.
5. M0_REVIEW_PACKAGE §5 still authorized "minimal n8n integration" for M1, contradicting the resolved LangGraph recommendation — corrected, with the SQLite-authority boundary stated.
6. Cross-document yield phrasing ("first-pass acceptance", "retry acceptance rate") — replaced with the §6.4.1 metric everywhere it appeared.

**Deliverable set:** six revised documents + two one-line consistency fixes (ARCH-REV, REVIEW_PACKAGE) + this changelog + refreshed archive `ai-video-production-M0-package-v2.2.zip`.

**Completion condition met:** the closed M0 package (v2.2) is submitted for owner review. No implementation, no accounts, no payment methods, no paid resources, no deployments, no publishing. M0 remains pending owner approval; M1 remains unauthorized until the owner explicitly approves it.
