# M0 REVIEW PACKAGE — v2.2 ALIGNMENT CORRECTION CHANGELOG

**Targeted consistency correction of M0_REVIEW_PACKAGE.md against the owner-directed v2.2 architecture (brief)**
| | |
|---|---|
| Date | 2026-11-29 |
| Authority | Owner's "M0 REVIEW PACKAGE — v2.2 ALIGNMENT CORRECTION" directive. Not a new architecture exercise: the review package is brought into line with the already owner-directed v2.2 package (IMPLEMENTATION_ROADMAP v2.2, REMOTE_COMPUTE_ARCHITECTURE v2.2, M0_V2.2_CORRECTIONS_CHANGELOG, M0_FINAL_CLOSURE_CHANGELOG) |
| Discipline | Only M0_REVIEW_PACKAGE.md plus this changelog and header pointers were updated. Nothing implemented; no accounts, API calls, paid resources, deployments or publishing; M1 remains unauthorized unless separately approved; **no live API call is authorized by this correction** |
| Package archive | `ai-video-production-M0-package-v2.2.zip` refreshed in place with the corrected package and this changelog |

---

## 1. Orchestration inconsistency resolved

- **§4 Group A2** replaces the former D5 "n8n scope for MVP" (six consolidated workflows): **LangGraph embedded (MIT) is the M1 orchestration default**; **SQLite is the sole authoritative production-state store**; **LangGraph checkpoints manage workflow execution progress only** (resume/interrupt of in-flight runs, never a second source of truth); **n8n remains an alternative only if the owner explicitly selects it**. The blueprint's 16 logical boundaries are documented and implemented as one LangGraph graph, not separate n8n workflows.
- **§2 production-first mapping** row "No overengineering for hypothetical scale": stale "minimal n8n set" replaced with the LangGraph default + SQLite authority + n8n-as-owner-selected-alternative.
- **§4 Group A3** (was D7): the stale "n8n self-hosted on the same host initially" element removed; local-first host and storage retained as the settled blueprint §3 decision.
- **§6** out-of-scope list: "the full 16-workflow n8n suite" replaced with "any n8n workflow implementation (LangGraph is the M1 orchestration default; n8n is an alternative only if the owner explicitly selects it)".

## 2. Visual-provider inconsistencies resolved

- **§4 Group B1** (was D2): paid `gemini-omni-1.1-flash` reclassified as an **optional alternative/future provider** behind the adapter — not the VS-1 default, not an M1-blocking decision; **no paid visual provider is authorized**. **Google Flow Route A (free tier) remains the VS-1 default, subject to T1–T3 plus explicit owner authorization.**
- **§4 Group B2** (was D3): the stale "manual Flow route for reference images + automated API for remaining shots" split replaced by the **six-shot Flow production plan** (IMPLEMENTATION_ROADMAP §3; REMOTE_COMPUTE_ARCHITECTURE §6.1–§6.4): 2 environment shots text-to-video + 4 identity shots image-to-video from approved keyframes, 2 chained transitions; stills curated first (8–12 approved stills as separate budget lines, per-image cost measured at T1); canonical video envelope 6 + 4 + 2 = 12 generations = 120 credits; Generation Yield floor 50%.
- **§3 findings 1–2** reworded to match: no Flow API → Route A import is the production path; the paid Gemini API video model is evidence of adapter value and an optional alternative only.

## 3. Subtitle-timing inconsistency resolved

- **§4 Group B3** (was D4): the "Fish Audio native word timestamps primary; whisper.cpp forced alignment only as fallback" framing reversed per the owner directive and ROADMAP v2.2 M3: **faster-whisper local alignment is the current primary**; **Gemini transcription (`gemini-3.5-transcribe`) is the documented free-tier fallback**, subject to validation plus explicit authorization for live calls; **provider-native timestamps remain an optional adapter capability**; **Fish Audio is not a mandatory dependency** (owner-approved paid alternative only).
- **§3 finding 3** conclusion aligned accordingly.

## 4. Decision register reorganized

- **§4 intro** no longer states that D1–D8 are the only open decisions blocking M1. The register now has two groups:
  - **Group A — M1 architecture decisions (the only decisions blocking M1):** A1 SQLite (was D1); A2 LangGraph orchestration + SQLite authority + checkpoint boundary (was D5); A3 local storage/host (was D7, n8n element removed); A4 FastAPI/service boundaries; A5 allowance ledger + paid-operation safeguards with `paid_ops_enabled: false` default.
  - **Group B — production decisions deferred to their relevant milestones (not prerequisites for M1):** B1 visual provider activation (was D2); B2 visual route selection beyond VS-1 defaults (was D3); B3 voice and timing provider activation (was D4); B4 paid-provider choices and budget authorization (was D6 — machinery in A5, values in B4); B5 publishing visibility (was D8). Former D-numbering is recorded per row for traceability.

## 5. Account/key requirements corrected

- **§5**: the former "Zero-cost actions" bullet "Owner creates the required accounts/keys when needed later … Nothing is needed for M1 except Notion API access" is removed. The **owner-executed environment probe (`scripts/environment_check.py`, read-only) remains the only immediate host-validation action**. Provider credentials are created only when the milestone that consumes them requires them (Gemini key only with the authorized M2/M3 lanes; Notion at M5 — **not an M1 prerequisite** unless an actual M1 requirement demonstrates otherwise; Google Cloud OAuth client at M6). **Account or key creation never authorizes live provider calls.**

## 6. Governance preserved

- **§5** now states explicitly: M0 approval authorizes **M1 infrastructure implementation and the zero-cost owner validation tests (T1–T7, T-V)** and nothing else; M0.5 failures do not inherently block M1; production-provider activation is gated by relevant successful tests plus explicit owner authorization; **every live free-tier call requires relevant validation plus explicit owner authorization**; paid calls, paid subscriptions, deployments and publishing require separate explicit authorization; **`paid_ops_enabled` remains false by default**. The v2.2-corrections-pass M0.5/M1 and M2/M3 boundary text is retained verbatim in substance.

## 7. Header and package-pointer updates

- Header gains a Basis line referencing the v2.2 package and a v2.2-alignment pointer to this changelog; §1a gains rows for M0_V2.2_CORRECTIONS_CHANGELOG.md and this changelog; the §1 closing paragraph links both newer changelogs.

---

## Verification results

Checks run against IMPLEMENTATION_ROADMAP v2.2, REMOTE_COMPUTE_ARCHITECTURE v2.2 and the existing closure changelogs (`grep` on the corrected file):

1. **n8n as the default** — no remaining occurrence; all n8n mentions now read "alternative only if the owner explicitly selects it" (§2 mapping, §4 A2, §6). PASS
2. **Paid Gemini as the VS-1 default** — no remaining occurrence; `gemini-omni-1.1-flash` appears only as an optional alternative/future provider (§3 finding 2, §4 B1); "no paid visual provider is authorized" stated. PASS
3. **Fish Audio as mandatory** — no remaining occurrence; Fish Audio appears only as evidence (§3 finding 3) and an owner-approved paid alternative (§4 B3); faster-whisper primary + Gemini-transcribe fallback stated. PASS
4. **Account creation as an M1 prerequisite** — no remaining occurrence; §5 lists only the environment probe as the immediate action and scopes credential creation to the consuming milestones. PASS
5. **Decision numbering** — no dangling D1–D8 references; former numbers mapped per row (A/B register). PASS
6. **Cross-document consistency** — six-shot plan figures (6 × 8 s; 2 + 4 shots; 8–12 stills; 12 generations = 120 credits; 50% yield floor; T1–T3 gating) match IMPLEMENTATION_ROADMAP §3 and REMOTE_COMPUTE_ARCHITECTURE §6.0–§6.4; live-call governance matches M0_V2.2_CORRECTIONS_CHANGELOG §2–§3. PASS

**Residual flagged (outside this pass's update scope, for a future owner-approved pass):** PROVIDER_CONTRACTS.md (ADR-005 area) still names `FishAudioNativeTiming` as the primary TimingProvider implementation with `WhisperAlignerTiming` as fallback — superseded by the v2.2 timing direction (faster-whisper local primary) but not edited here, because this directive limits updates to M0_REVIEW_PACKAGE.md and changelogs.

**Completion condition:** the corrected review package is submitted for owner review. No implementation, accounts, API calls, paid resources, deployments or publishing occurred. M0 remains pending owner approval; M1 remains unauthorized unless separately approved; no live call of any kind is authorized by this pass.
