# PROJECT_HANDOFF.md

Written during repository establishment (2026-12-14) so a new engineer or
agent can become productive without the original conversation history.
Provenance note: the establishment directive references a previously
prepared handoff package containing a `PROJECT_HANDOFF.md`; that package
was not in the accessible archive (see `VERIFICATION_REPORT.md` V-07), so
this document is written fresh from primary evidence — every claim below is
either (a) verified by re-execution on 2026-12-14, (b) quoted from a
committed report, or (c) explicitly labelled as a directive-recorded claim.

## 1. Project in one screen

A connected AI-assisted video production Studio: brief → script/plan →
creative assets → assembly/render → QA/revision → render-specific approval
→ distribution eligibility. The first delivery is a personal studio for one
operator and one active channel, architected for reusable multi-channel and
platform capability. Future SaaS is preserved as an option, not built now.

The canonical backend is FFmpeg-centred and production-first: SQLite (WAL)
is the sole authoritative store, embedded LangGraph manages execution
checkpoints, provider lanes are mock/manual by default, paid operations are
structurally blocked, and the operator retains editorial and publishing
authority. The connected Studio UI is being built over the existing FastAPI
application; it does not introduce a second backend or state store.

The owner-approved product contract and required work order are in
`docs/product/PRODUCT_VISION.md`, `PRODUCT_ARCHITECTURE.md`,
`PRODUCT_PRINCIPLES.md`, `PRODUCT_ROADMAP.md` and `AGENT_GUIDE.md`.

Controlling specification: M0 v2.2 (`docs/architecture/`,
`docs/milestones/M0_REVIEW_PACKAGE.md`, `IMPLEMENTATION_ROADMAP.md`).

## 2. Implementation state (as verified 2026-12-14; P1 branch re-verified 2026-12-16)

- **M1–M4 implemented in `src/avp/`** (cumulative, migrations 0001–0006).
  The baseline suite is **202 tests (59 M1 + 43 M2 + 49 M3 + 51 M4), all
  passing** — reproduced in the establishment sandbox (Python 3.12.16,
  ffmpeg 7.1.5, SQLite 3.53.1). A-01 (`pillow` missing from the declared
  dependencies) is corrected on the product branch and clean-install
  verified on 2026-12-16 (see `docs/TECHNICAL_AUDIT.md`).
- **M4 VS1 demonstration reproduces.** `scripts/demo_vs1_render.py` runs
  end-to-end and produces the 60 s, 1280×720@12fps H.264/AAC animatic plus
  byte-identical preview assets. It is an animatic (stills + real audio mix
  + burned-in subtitles), not cinematic footage; all inputs are locally
  generated fixtures; rights are UNVERIFIED.
- **M5 source is recovered but NOT integrated.** The recovered archive's
  VS-1 demo was independently reproduced at 20/20 steps; its 71 tests passed
  module-wise. A single-process full-suite run did not complete in the
  inspection environment. M5's reconstructed host is schema-incompatible
  with canonical M4; adapt capabilities only. See `M5_RECOVERY_NOTICE.md`.
- **P0 product direction contract is recorded. P1 initial Studio shell is
  staged on `product/personal-studio-v1` (PR #3, draft). On 2026-12-16 a
  clean Python 3.12.16 environment installed the documented dependencies
  and the full branch suite passed: 207 tests (202 baseline + 4 Studio + 1
  cross-thread regression),
  the VS1 demonstration reproduced with byte-identical preview checksums,
  and an interactive browser smoke test covered production creation,
  filtering, detail navigation and error handling. Three defects found by
  that verification (A-07 archived caption, A-08 test import path, A-09
  cross-thread SQLite connections) are fixed on the branch. P1 is not
  merged and remains draft pending owner review. P2 has not started.
- **M6 (YouTube publishing) not started. M7 not started.**

## 3. Layered architecture (where to look)

| Layer | Path | Contract |
|---|---|---|
| Config | `src/avp/config.py` | `AVP_*` env vars; `paid_ops_enabled` defaults false; redaction filter for secret-looking keys |
| Persistence | `src/avp/db.py`, `migrations/` | SQLite WAL, FKs on, transactional additive migration runner |
| State machine | `src/avp/statemachine.py` | Approved states/transitions (`STATE_MACHINE.md` §3); `PAUSED_ALLOWANCE_EXHAUSTED` pause/resume; failures never mutate state |
| Events | `src/avp/events.py` | Append-only events + transitions enforced by DB triggers |
| Idempotency | `src/avp/operations.py` | Operation keys: register → skip → reconcile; never blind re-execution |
| Allowance | `src/avp/ledger.py` | `allowance_ledger` v2.2; pre-flight refusal; 409 `ALLOWANCE_EXHAUSTED` |
| Storage | `src/avp/storage.py` | Local job-scoped tree; no overwrite of stored assets |
| Repos | `src/avp/repos.py` | Jobs/manifests/assets repositories — the only writers of production state |
| Providers | `src/avp/providers/` | Capability declarations (M3 §5 fields); structural paid guard in `base.py`; connected = mock/manual lanes only |
| Content (M2) | `src/avp/content/` | Profiles, ideas, scripts (versioned), scene breakdown, per-shot routes, manifest builder + **gated** validator |
| Creative (M3) | `src/avp/creative/` | Characters (versioned, freeze rule §3.7), asset-backed references, voice profiles, generation-request lifecycle, rights taxonomy |
| Media (M4) | `src/avp/media/` | FFprobe inspection + compatibility validation; versioned timelines; audio mix plans (loudnorm −16 LUFS); subtitles with strict timing policy (estimated timing REFUSED); FFmpeg render engine (`-xerror`, temp-path, ffprobe validation before registration); render identity = sha256(timeline hash + asset checksums + settings hash + ffmpeg version); dependency invalidation (8 change classes; full-re-encode honesty); previews tied to exact render id |
| Orchestration | `src/avp/orchestration/` | Embedded LangGraph; checkpoints in separate file; nodes mutate state only via repos |
| Service | `src/avp/service/` | FastAPI factory; 107 routes across M1–M4; consistent error envelope `{"error": {code, message, detail}}` |

DB tables added per milestone: 0001 core jobs/manifests/checkpoints/events,
0002 assets, 0003 generation_jobs/usage/allowance_ledger, 0004 content
intelligence, 0005 creative layer, 0006 `render_timelines`, `renders`,
`render_previews`, `subtitle_tracks`.

## 4. Running the system

See README "Setup and verification" block. Minimal loop:

```bash
pip install -r requirements.txt
pip install -e ".[dev]"
python -m avp.bootstrap
uvicorn avp.service.main:create_app --factory --port 8000
# → http://127.0.0.1:8000/studio/ (connected Studio UI; initial P1 shell)
pytest
python scripts/demo_vs1_render.py
```

FFmpeg 7.1.5 with libx264/libass/aac is required for renders. No GPU, no
network services needed. Rendering 60 s @ 12 fps ultrafast took seconds on
2 vCPU / 4 GB RAM.

## 5. Deliberate design decisions a newcomer must know

1. **Manifest immutability**: manifests are versioned; validation is gated —
   an invalid manifest can never become production-ready; later character
   versions enter only via explicit association + new manifest version.
2. **Render identity & no-overwrite**: identical inputs reuse a render
   (idempotent); any input/settings change yields a new identity; completed
   renders are never overwritten; failed renders retry safely under the
   same operation key; crash reconciliation is deterministic.
3. **Partial rendering is honestly unsupported**: renders are full
   deterministic re-encodes; invalidation lists affected creative kinds but
   does not claim partial FFmpeg assembly (recorded in M4_REPORT §1).
4. **Subtitle timing policy**: timing derived by spreading script text
   evenly is REFUSED; only measured/transcribed/imported/muxed timing marks
   `timing_verified`. faster-whisper was assessed and deliberately NOT made
   a dependency (no GPU prerequisite allowed).
5. **Rights taxonomy**: CLEARED / CONDITIONALLY_CLEARED / UNVERIFIED /
   PROHIBITED with evidence rules; the system never self-asserts CLEARED;
   PROHIBITED blocks generation requests.
6. **Two `status` concepts**: job state machine (jobs) vs generation-request
   lifecycle (requests) — see README §8 of the canonical app README
   (`docs/source-record/APP_README_M4.md`).

## 6. Known defects and risks

See `docs/TECHNICAL_AUDIT.md` (A-01…A-09, R-01…R-04). A-01's missing Pillow
declaration is corrected on the product branch and clean-install verified
(2026-12-16). P1 verification surfaced and fixed: archived-stage caption
(A-07), test import path (A-08), cross-thread SQLite connections (A-09).
Other headlines: canonical README predates M4 (A-02); M5 source recovered
but not integrated (A-03); binary evidence not committed (A-04);
byte-level render determinism not achieved (A-05, accepted by design);
single-process synchronous rendering (A-06, acceptable at sandbox scale).

## 7. Next engineering tasks (in product order)

1. **Close P1 Studio shell:** owner review of the 2026-12-16 verification
   evidence (suite, VS1 reproduction, browser smoke test); after acceptance,
   merge PR #3. Remaining P1 follow-up for later phases: the ARCHIVED state
   becomes reachable through the API only once the M5 QA capability adds the
   REJECTED path (A-07's caption fix already covers it).
2. **Deliver P2 M1–M4 connected workspace:** expose idea/content planning,
   creative assets, rights/provenance, timeline, render and preview workflows
   through the same Studio UI.
3. **Deliver P3 M5 QA/editorial gate:** use the recovered source as a
   capability reference only; integrate into M4 after P1/P2, preserving
   M4's schema, registries and render identity. The owner has authorized
   this sequence; implementation remains a separate controlled change set.
4. **P4 M6 distribution:** requires separate explicit owner authorization.
5. **P5 second-format validation and expansion:** evidence-led; no premature
   SaaS, teams, multi-tenancy, billing or multi-channel UI.
