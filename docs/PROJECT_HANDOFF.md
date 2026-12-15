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

An FFmpeg-centred AI video production pipeline: idea → script → scene
breakdown → creative assets (characters/voice/references) → deterministic
timeline + render → (future) QA/approval → (future) YouTube publishing.
Zero-cost by design: SQLite (WAL) as the sole authoritative store, embedded
LangGraph for workflow checkpoints, mock/manual provider lanes only, paid
operations structurally blocked. Human approval precedes distribution;
character identity, media provenance and rights tracking are foundational.

Controlling specification: M0 v2.2 (`docs/architecture/`,
`docs/milestones/M0_REVIEW_PACKAGE.md`, `IMPLEMENTATION_ROADMAP.md`).

## 2. Implementation state (as verified 2026-12-14)

- **M1–M4 implemented in `src/avp/`** (cumulative, migrations 0001–0006).
  The full suite is **202 tests (59 M1 + 43 M2 + 49 M3 + 51 M4), all
  passing** — reproduced in the establishment sandbox (Python 3.12.16,
  ffmpeg 7.1.5, SQLite 3.53.1). Defect A-01: `requirements.txt` omits
  `pillow`, which `tests/media_fixtures.py` imports.
- **M4 VS1 demonstration reproduces.** `scripts/demo_vs1_render.py` runs
  end-to-end and produces the 60 s, 1280×720@12fps H.264/AAC animatic plus
  byte-identical preview assets. It is an animatic (stills + real audio mix
  + burned-in subtitles), not cinematic footage; all inputs are locally
  generated fixtures; rights are UNVERIFIED.
- **M5 source is recovered but NOT integrated.** The archive contains
  QA, review, revision and approval services plus a reconstructed host.
  The 20/20 demo was independently reproduced and all 71 tests passed in
  module-wise runs. The reconstructed host is schema-incompatible with M4;
  adapt capabilities only. See `M5_RECOVERY_NOTICE.md`.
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
pip install -r requirements.txt && pip install "pillow>=11,<12" && pip install -e .
python -m avp.bootstrap
uvicorn avp.service.main:create_app --factory --port 8000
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

See `docs/TECHNICAL_AUDIT.md` (A-01…A-06, R-01…R-04). Headlines:
requirements.txt misses `pillow` (A-01); canonical README predates M4
(A-02); M5 source recovered but not integrated (A-03); binary evidence not committed (A-04);
byte-level render determinism not achieved (A-05, accepted by design);
single-process synchronous rendering (A-06, acceptable at sandbox scale).

## 7. Next engineering tasks (in order)

1. **Complete A-01 verification** on a clean environment: install the
   documented dependencies, run the full 202-test M4 suite and the VS1 demo.
2. **P1 — Studio shell:** complete the connected dashboard and production
   intake/detail flow; verify it against the actual FastAPI service.
3. **P2 — Connected M1–M4 workspace:** expose content, creative assets,
   assembly, render and preview through the same Studio UI.
4. **P3 — M5 integration:** owner-authorized, but deliberately sequenced
   after P1/P2. Adapt QA/review/revision/approval capabilities to M4's schema
   and render registry; test checksum-bound approval and tamper rejection.
5. **P4 — M6 distribution:** separate explicit owner authorization required.
