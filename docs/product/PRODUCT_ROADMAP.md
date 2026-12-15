# Product Roadmap — From M1–M4 Engine to Personal Studio

**Product direction:** personal production studio first; reusable multi-channel/platform architecture; future SaaS preserved without premature SaaS infrastructure.

## 1. Current reality

The canonical backend engine has M1–M4 implemented in `src/avp/`:

- M1: durable jobs, state machine, SQLite, storage, events, allowance ledger, FastAPI and LangGraph.
- M2: ideas, scripts, scene breakdown and manifest validation.
- M3: characters, voice profiles, references, provider contracts, generation requests, rights and provenance.
- M4: media inspection, subtitles, timelines, FFmpeg renders, render identity, invalidation and previews.

**The product GUI was absent at the M1–M4 baseline.** The first P1 Studio shell is now implemented on `product/personal-studio-v1`; it is a thin static frontend served by the canonical FastAPI process. Its API-backed runtime test is authored but has not yet been executed in a complete dependency environment. The backend is an API and engine, not yet a completed connected studio experience. Engine completion must not be reported as product completion.

M5 source has been recovered as a capability/reference implementation but is not integrated. M6 publishing has not started.

## 2. Delivery status

| Product phase | Status | Evidence |
|---|---|---|
| P0 — Product direction contract | **Implemented on this branch** | Five product documents in `docs/product/`; root `AGENTS.md` links and enforces the work order |
| P1 — Studio shell | **Initial implementation staged; runtime verification pending** | `src/avp/web/static/`; FastAPI `/studio/` mount; root redirect; package-data declaration; `tests/test_studio_ui.py`; JavaScript syntax and HTML selector checks passed |
| P2 — M1–M4 connected workspace | Not started | — |
| P3 — M5 QA/editorial integration | Source recovered; integration deliberately sequenced after P1/P2 | `M5_RECOVERY_NOTICE.md` |
| P4 — M6 distribution | Not started; separate authorization required | — |
| P5 — Second format and expansion | Not started | — |

A local smoke harness exercised the FastAPI static mount and root redirect with LangGraph import symbols stubbed; this validates the route pattern, not the complete application runtime. The three P1 test cases passed against a local M4 source snapshot with LangGraph import symbols stubbed and minimal fixture static assets: the static-serving/root-redirect path and the real jobs/profile/state/history API contract passed. The actual branch JavaScript syntax and HTML selector consistency were checked separately. The complete dependency environment and LangGraph execution runtime were not available, so this is not a full application or orchestration integration pass.

## 3. Ordered delivery plan

### P0 — Product direction contract

**Purpose:** make the owner-approved product direction explicit and durable for future implementation work.

Deliverables:
- Product vision, architecture, principles and roadmap.
- Agent guide that makes the product direction and work order unambiguous.
- Existing M0 v2.2 and YTP-D01 boundaries retained.

**Acceptance:** future contributors can identify the product, the operator journey, architecture ownership, non-goals and implementation sequence without reconstructing the conversation.

### P1 — Studio shell and production dashboard

**Purpose:** make the existing application usable from one connected interface.

Initial implementation now staged: a dark, responsive Studio shell with overview, production list/filter/search, create-production form, production detail/activity, system status, and explicit future-stage markers. Static assets are served from `/studio/` by the same FastAPI app. This is a first increment, not P1 completion.

Build:
- A coherent Studio shell and navigation.
- Home / Productions view with real jobs, states, stage, blockers and recent activity.
- Create-production flow using the existing job/profile APIs; the brief is stored on the production record. The full M2 idea lifecycle is exposed in P2.
- Production detail workspace with stage progression and a clear next action.
- System status: API health, provider connection mode, allowance state and media-tool availability.
- Useful empty, loading, error, paused and recovery states.

Constraints:
- Use the existing FastAPI API and M1–M4 repositories.
- No browser-side database access or duplicate state.
- No fake production records or invented completion percentages.
- QA/review/approval and publishing may be shown as clearly marked upcoming stages until implemented.
- No live provider calls, paid services, n8n deployment or M6 work.

Acceptance:
- A user can open the Studio, see actual database-backed productions, create a production, open it and inspect its real state.
- UI actions call existing endpoints and display server responses.
- Restarting the service does not lose production state.
- Automated tests cover API-backed UI behaviour or its service boundary.

### P2 — Connected M1–M4 production workspace

**Purpose:** operate the existing production engine through the same studio rather than through API calls and scripts.

Deliver in sequence:
1. Brief and content: idea intake, profile selection, script generation/edit/version, scene breakdown, manifest build and validation.
2. Creative assets: character registry and versions, voice profiles, references, generation requests, manual import, rights/provenance and allowance visibility.
3. Assembly: media inspection, subtitles, timeline editing/configuration, render request/execution, render history and preview playback.
4. Recovery and traceability: events, operation status, safe retries, asset lineage and clear blockers.

Acceptance:
- Complete the M1–M4 portion of the production journey from the Studio UI.
- Every displayed item is sourced from the canonical API/database.
- Failed operations can be diagnosed and safely retried without discarding completed work.
- The VS-1 animatic can be produced and inspected through the Studio UI using the existing mock/manual lanes. This does not claim cinematic footage or cleared rights.

### P3 — M5 QA and editorial gate

**Purpose:** add trustworthy quality assessment and human review to the connected studio.

Prerequisites:
- P1 and P2 provide a real M4 render and its exact identity/checksum.
- Use the recovered M5 implementation as a capability reference only.
- Integrate M5 capabilities into M4's existing registries, state machine and schema; never merge its reconstructed host.

Deliver:
- Technical QA, immutable reports and findings.
- Per-scene AI-content disclosure assessment.
- SynthID/provenance evidence independent of YouTube disclosure.
- Allowance report in QA.
- Human reviews and revision history.
- Revision-to-new-M4-render linkage.
- Render-bound approval, invalidation and consumption-time checksum verification.
- Studio review and approval screens.

Acceptance: the M5 recovery notice's eight integration invariants pass against a real M4 render; M1–M4 regression suite remains green.

### P4 — M6 distribution (separate owner authorization required)

**Purpose:** safely move an approved render to YouTube.

Potential scope: metadata/thumbnail, private-first upload, upload reconciliation, retry safety and publication-state tracking.

No public or scheduled publishing is implemented by this roadmap alone. M6 begins only after separate explicit owner authorization and its own validation gate.

### P5 — Second-format validation and evidence-led expansion

Run a second materially different format through the same engine and Studio. Fix demonstrated gaps. Only then consider additional production profiles, multi-channel UI, batch production, analytics, cloud storage/compute or SaaS infrastructure when evidence and a separate owner decision justify them.

## 3. Work order

```text
P0 Product direction contract
  → P1 Studio shell + dashboard
    → P2 M1–M4 connected production workspace
      → P3 M5 QA + editorial integration
        → P4 M6 distribution (separate authorization)
          → P5 second-format validation + evidence-led expansion
```

M1–M4 backend implementation is the foundation, not a reason to skip P1/P2. M5 is deliberately sequenced after the personal studio's core production journey is usable. M6 remains outside current authorization.

## 4. Change control

- Product direction changes require an owner-visible decision; do not quietly replace the agreed product.
- Each phase is delivered as a small, testable vertical increment.
- Keep implementation branches separate from source-recovery and dependency-fix work.
- Do not merge a phase based on documentation or screenshots alone; require executable tests and a demonstrated workflow.
