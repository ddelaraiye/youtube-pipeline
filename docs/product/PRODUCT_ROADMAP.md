# Product Roadmap — From M1–M4 Engine to Personal Studio

**Product direction:** personal production studio first; reusable multi-channel/platform architecture; future SaaS preserved without premature SaaS infrastructure.

## 1. Current reality

The canonical backend engine has M1–M4 implemented in `src/avp/`:

- M1: durable jobs, state machine, SQLite, storage, events, allowance ledger, FastAPI and LangGraph.
- M2: ideas, scripts, scene breakdown and manifest validation.
- M3: characters, voice profiles, references, provider contracts, generation requests, rights and provenance.
- M4: media inspection, subtitles, timelines, FFmpeg renders, render identity, invalidation and previews.

**The product GUI was absent at the M1–M4 baseline.** The P1 Studio shell is now implemented and verified on `product/personal-studio-v1`: a thin static frontend served by the canonical FastAPI process at `/studio/`, covering overview, productions, creation, detail/activity and system status. P2 then connected the M1–M4 production capabilities through the same interface (see §2). The backend is an API and engine; the Studio is its operator surface.

M5 source has been recovered as a capability/reference implementation and integrated into M4 (P3). P4 distribution (YouTube first) is implemented on this branch under the owner-authorized P4 assignment.

## 2. Delivery status

| Product phase | Status | Evidence |
|---|---|---|
| P0 — Product direction contract | **Implemented on this branch** | Five product documents in `docs/product/`; root `AGENTS.md` links and enforces the work order |
| P1 — Studio shell | **Implemented and verified on this branch (2026-12-16)** | `src/avp/web/static/`; FastAPI `/studio/` mount; root redirect; package-data declaration; `tests/test_studio_ui.py`; clean-environment suite 207 passed, VS1 reproduced with byte-identical previews, interactive browser smoke test passed; defects A-07/A-08/A-09 fixed |
| P2 — M1–M4 connected workspace | **Implemented on this branch (2026-12-16); awaiting owner review on PR #3** | `tests/test_studio_workspace.py` (7 journey tests: idea intake, checkpoint/resume pipeline, mock generation + import lanes, timeline/subtitle/FFmpeg render/preview/review loop, paused-resume, rights gate) + `tests/test_studio_ui.py::test_studio_p2_workspace_markers`; full suite 216 passed with FFmpeg renders |
| P3 — M5 QA/editorial integration | **Implemented on this branch (2026-12-17) under explicit owner authorization; awaiting owner review on PR #3** | `migrations/0007_qa_editorial.sql`; `src/avp/qa/` (checks, engine, reviews, revisions, approvals); `src/avp/service/routes_m5.py` + `schemas_m5.py`; Studio Review workspace rewrite; `tests/test_qa_editorial_m5.py` (12 tests over real FFmpeg renders); full suite 228 passed |
| P4 — M6 distribution (YouTube first) | **Implemented on this branch (2026-12-17) under the owner-authorized P4 assignment; awaiting owner review on PR #3; live publishing NOT yet verified (operator OAuth setup pending)** | `migrations/0008_distribution.sql`; `src/avp/distribution/` (base adapter boundary, credentials store, YouTube adapter, lifecycle service); `src/avp/service/routes_m6.py` + `schemas_m6.py`; Studio Distribution workspace; `tests/test_distribution_m6.py` (23 tests over real FFmpeg renders, mocked platform adapter); full suite 247 passed |
| P5 — Second format and expansion | Not started | — |

P1 runtime verification completed on 2026-12-16 in a clean Python 3.12.16 environment: the full suite (207 tests at that point) passed, the VS1 demonstration reproduced with byte-identical preview checksums, and an interactive browser smoke test covered production creation, filtering, detail navigation and error handling. Three defects found by that verification (A-07, A-08, A-09 — see `docs/TECHNICAL_AUDIT.md`) are fixed on the branch.

P2 was then implemented on the same branch (2026-12-16): the production detail view became a tabbed workspace (Overview · Content · Creative assets · Assembly · Review) driving the real M1–M4 endpoints; a Creative library view manages characters, voice profiles, references, rights and provider lanes; the new-production dialog performs full M2 idea intake; and lifecycle actions (pipeline run/resume, generation request validate/execute/retry/import, timeline + subtitle assembly, FFmpeg render + previews, review approve/revision, paused-production resume) are wired to the canonical API with one new backend endpoint (`GET /assets/{id}/file`, read-only storage view). The journey is covered at the service boundary by `tests/test_studio_workspace.py`.

P3 was implemented on the same branch (2026-12-17) under explicit owner authorization, following the `M5_RECOVERY_NOTICE.md` capability map without merging the recovered host: additive migration 0007 (qa_policies, trigger-immutable qa_reports, forward-only qa_findings, append-only editorial_reviews, revision_requests, render_approvals with trigger-protected evidence columns); a QA engine (`src/avp/qa/`) running 19 evidence-backed checks on the actual render bytes through the existing M4 primitives, plus the three M0 v2.2 additions the recovered archive lacked (per-scene AI-content disclosure assessment applying the content-conditional rule, provenance/watermark evidence recorded independently of disclosure, and an allowance report from the M1 ledger); editorial reviews bound to the exact render + checksum; a revision workflow that preserves the previous render and links to a DISTINCT resulting render; render-bound approvals carrying identity/checksum/policy/review context with automatic invalidation at the RenderRegistry success boundary and consumption-time checksum verification with tamper rejection; and the Studio Review workspace rewritten as the operator's QA/editorial workspace. The lifecycle Render → QA → Inspect → Identify findings → Request revision → Re-render → Reassess → Approve is covered end-to-end at the service boundary by `tests/test_qa_editorial_m5.py`; the full suite passes at 228 tests including FFmpeg renders. Notion projection remains out of scope; PR #3 stays draft pending owner review.

P4 was implemented on the same branch (2026-12-17) under the owner-authorized P4 assignment, extending the working product rather than rebuilding anything: the Studio gained a Distribution tab driving a lifecycle fully separate from the production workflow. An exact approved render is bound to a distribution job (render id + identity + checksum + approval id, binding columns trigger-immutable), YouTube metadata is validated against the official field limits and stored as append-only revisions, preflight re-verifies the approval through the P3 consumption-time checksum gate and records a PASSED/BLOCKED snapshot, the operator confirms the exact settings, and only then can an upload be explicitly initiated, executed through the official YouTube Data API v3 resumable protocol with progress persisted per attempt, publication tracking that keeps upload status and processing status distinct, duplicate-publication prevention (one live distribution per render/platform, completed metadata hash guard), retry semantics that resume interrupted sessions or reconcile unknown outcomes before any second upload, a local credential store outside the database (keyring with chmod-600 file fallback), and a manual export path that keeps the workflow useful without any Google credentials. Publishing failures and publication history live entirely on the distribution lifecycle; production job state is never touched. The full lifecycle is covered at the service boundary by `tests/test_distribution_m6.py` (23 tests, mocked platform adapter, no live upload has been executed); the full suite passes at 247 tests including FFmpeg renders. PR #3 stays draft pending owner review.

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

Implemented and verified (2026-12-16): a dark, responsive Studio shell with overview, production list/filter/search, create-production form, production detail/activity, system status, and explicit future-stage markers. Static assets are served from `/studio/` by the same FastAPI app.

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

### P4 — M6 distribution (implemented 2026-12-17; see §2 Delivery status)

**Purpose:** safely move an approved render to YouTube.

Implemented scope: exact-render distribution packages bound to the P3 approval system; append-only metadata revisions with platform validation; preflight with blockers; explicit operator confirmation and upload initiation; official-API resumable uploads with progress, retry, resume and reconciliation; publication-state tracking (upload vs processing vs public access kept distinct); thumbnail attachment; duplicate-publication prevention; credential storage outside the database; a credential-free manual export path; and Studio integration in a Distribution tab.

Not implemented (deliberately): second platforms (the adapter factory is the seam), scheduling beyond YouTube publishAt metadata, multi-account selection per upload, analytics, and any SaaS/multi-tenant infrastructure. Live publishing requires the operator's Google OAuth setup and an explicit private/unlisted test upload (`docs/setup/YOUTUBE_CREDENTIALS.md`).

### P5 — Second-format validation and evidence-led expansion

Run a second materially different format through the same engine and Studio. Fix demonstrated gaps. Only then consider additional production profiles, multi-channel UI, batch production, analytics, cloud storage/compute or SaaS infrastructure when evidence and a separate owner decision justify them.

## 4. Work order

```text
P0 Product direction contract
  → P1 Studio shell + dashboard
    → P2 M1–M4 connected production workspace
      → P3 M5 QA + editorial integration
        → P4 M6 distribution (implemented; live verification pending operator OAuth setup)
          → P5 second-format validation + evidence-led expansion
```

M1–M4 backend implementation is the foundation, not a reason to skip P1/P2. M5 is deliberately sequenced after the personal studio's core production journey is usable. P4 was implemented under separate explicit owner authorization; second platforms remain outside current authorization.

## 5. Change control

- Product direction changes require an owner-visible decision; do not quietly replace the agreed product.
- Each phase is delivered as a small, testable vertical increment.
- Keep implementation branches separate from source-recovery and dependency-fix work.
- Do not merge a phase based on documentation or screenshots alone; require executable tests and a demonstrated workflow.
