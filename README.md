# youtube-pipeline

Canonical repository for the FFmpeg-centred AI Video Production Pipeline
("AVP" / `avp` package). This repository was established on 2026-12-14 from
the original project archive; it carries the actual implementation, the
controlling specifications and the verification evidence — not a rebuild.

## What is canonical here

| Area | Path | Status |
|---|---|---|
| **M4 — canonical application (M1–M4 cumulative)** | `src/avp/`, `migrations/`, `tests/`, `scripts/` | Canonical. Migrations 0001–0006; 202/202 tests reproduced 2026-12-14 |
| M5 — QA & approval capabilities | **Integrated into M4 on branch `product/personal-studio-v1` (P3)**: `migrations/0007_qa_editorial.sql`, `src/avp/qa/`, `src/avp/service/routes_m5.py`, Studio Review workspace | Capabilities adapted to M4 contracts per YTP-D01; the recovered M5 host/`app/` layout remains un-merged (see `docs/source-record/M5_RECOVERY_NOTICE.md`) |
| M6 — distribution (P4, YouTube first) | **Implemented on branch `product/personal-studio-v1` (P4)**: `migrations/0008_distribution.sql`, `src/avp/distribution/`, `src/avp/service/routes_m6.py`, Studio Distribution workspace | Platform-adapter publishing that consumes exact approved renders through the P3 gate; live uploads require operator-supplied Google OAuth credentials (setup: `docs/setup/YOUTUBE_CREDENTIALS.md`); the manual export path works without credentials |
| M0 v2.2 — controlling specification | `docs/architecture/`, `docs/milestones/`, `docs/verification/` | Controlling architecture, data model, state machine, provider contracts |
| Owner-approved decision YTP-D01 | `docs/decisions/DECISION_RECORD_YTP-D01.md` | M4 stays canonical; M5 capabilities integrate INTO M4 |
| Conversation records (decision provenance) | `docs/source-record/CONVERSATION_RECORD_*.md/.txt` | Original exports; unmodified |

**Approved architectural decision (YTP-D01):** M4 remains the canonical
application. M5 QA/review/revision/approval capabilities are integrated INTO
M4 (P3, 2026-12-17: migration 0007, `src/avp/qa/`, Studio Review workspace).
M5's reconstructed host (`app/` layout) remains un-merged. P4 distribution
(2026-12-17: migration 0008, `src/avp/distribution/`, Studio Distribution
workspace) is implemented on this branch under explicit owner authorization;
live publishing additionally requires operator-supplied YouTube OAuth
credentials and an explicit operator action per upload.

## Architecture in one paragraph

SQLite (WAL) is the sole authoritative production store. A FastAPI service
(`avp.service`) exposes jobs, manifests, assets, allowance, providers,
content (M2), creative (M3), media/rendering (M4), QA/editorial/approval
(M5) and distribution (P4) operations. An embedded LangGraph orchestration
layer keeps its checkpoints in a **separate** SQLite file and mutates
production state only through the repos layer. Creative generation runs
through declared provider adapters (mock/manual lanes connected; live lanes
declared-not-connected; paid operations structurally blocked). M4 adds the
deterministic media engineering layer — FFprobe media inspection, versioned
timelines, multi-track audio mixing, subtitle documents with strict timing
policy, and an FFmpeg render engine with render-identity versioning,
dependency invalidation and previews. P4 adds platform-adapter distribution:
a distribution job binds one exact approved render (identity + checksum +
approval evidence), validates YouTube metadata, runs a preflight gate, and
uploads through the official YouTube Data API v3 resumable protocol only
after an explicit operator confirmation and initiation — publishing results
are recorded on the distribution lifecycle and never change production
state.

## Setup and verification (baseline verified 2026-12-14; branch re-verified 2026-12-16, incl. P2 workspace)

```bash
python3 -m venv .venv && . .venv/bin/activate    # Python 3.12+ (3.12.16 verified)
pip install -r requirements.txt                  # pinned versions; PyPI required
pip install -e .                                 # Pillow test dependency is included in requirements.txt
python -m avp.bootstrap                          # init DB + storage + default allowance
uvicorn avp.service.main:create_app --factory --port 8000   # Studio: /studio/ · API: /docs · health: /health
pytest                                           # 247 passed on this branch (59 M1 + 43 M2 + 49 M3 + 51 M4 + 4 studio shell + 1 cross-thread + 1 asset-file + 7 P2 workspace + 1 P2 marker + 12 P3 QA/editorial/approval + 23 P4 distribution; 224/247 also reproduced in the dev sandbox 2026-12-17)
python scripts/demo_vs1_render.py                # writes VS1_* artifacts (see assets/vs1/README.md)
python scripts/demo_recovery.py                  # M1 recovery demo
python scripts/demo_content_pipeline.py          # M2 pipeline demo
python scripts/demo_creative_pipeline.py         # M3 creative demo
```

External runtime dependencies: `ffmpeg` + `ffprobe` on PATH (7.1.5 verified;
libx264/libass/aac required for rendering and burned-in subtitles); `httpx`
(pinned, used by the live YouTube adapter over the official REST API) and
optionally `keyring` (OS-keyring token storage; a chmod-600 file fallback is
used when absent). No GPU, no paid services, no live AI calls — everything
runs locally on fixtures. Live YouTube publishing additionally requires the
operator's own Google Cloud OAuth configuration (free tier; see
`docs/setup/YOUTUBE_CREDENTIALS.md`); without it the distribution workflow
runs in local/manual mode.

## Documentation map

- `docs/PROJECT_HANDOFF.md` — start here as a new engineer/agent.
- `docs/product/` — owner-approved Studio vision, architecture, principles,
  delivery roadmap and agent guide; follow this order before M5 integration.
- `docs/TECHNICAL_AUDIT.md` — verified findings, defects, risks (A-01…).
- `docs/MILESTONE_STATUS.md` — actual M0–M7 status with evidence.
- `docs/VERIFICATION_REPORT.md` — checks run during repository establishment.
- `docs/source-record/SOURCE_INVENTORY.md` — every recovered item, its
  provenance, milestone, completeness and push status.
- `docs/architecture/` — ARCHITECTURE, DATA_MODEL, STATE_MACHINE,
  PROVIDER_CONTRACTS, REMOTE_COMPUTE_ARCHITECTURE, RISK_REGISTER.
- `docs/milestones/` — M0 v2.2 specification set + M2/M3/M4 reports.
- `docs/verification/` — environment/cloud/tool assessments, zero-cost plan.
- `assets/vs1/` — VS1 demonstration evidence checksums and regeneration.

## Boundaries honoured in this repository

No paid APIs, subscriptions, accounts or deployments. No live provider
calls (mock/manual lanes only). Media rights on all demonstrated material
are **UNVERIFIED / locally generated** — nothing here claims commercially
cleared content. The VS1 output is an **animatic** (registered stills +
real audio mix + burned-in subtitles), explicitly not cinematic footage.
Demo actor/role headers are not production IAM. Notion is a projection
interface, never the authoritative store. Distribution never uploads
without an explicit operator action, never stores OAuth tokens in the
database or logs, and no live publishing has been verified — the P4 tests
use a mocked platform adapter exclusively.
