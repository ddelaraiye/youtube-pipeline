# SOURCE INVENTORY

Established 2026-12-14 during repository establishment, per directive §4.
"Independent reproduction" means re-executed in the establishment sandbox
on 2026-12-14, not merely recorded. Push status refers to this repository;
staged pushes complete in order (text-only API channel — see V-08 in
`docs/VERIFICATION_REPORT.md`).

## A. Controlling specifications (M0)

| Item | Original location | Type | Milestone | Complete | Independently reproduced | Needed to build/test | Push status |
|---|---|---|---|---|---|---|---|
| M0 package v2.2 (controlling) | `download/ai-video-production-M0-package-v2.2.zip` SHA-256 `336d65ab…3445d10a28` | Specification | M0 | Yes (25 files) | n/a (spec) | Reference for architecture/tests | Yes — `docs/architecture/`, `docs/milestones/`, `docs/verification/`, `scripts/environment_check.py` |
| M0 package v2.1 | `download/ai-video-production-M0-package-v2.1.zip` SHA-256 `93616218…502fb05232` | Specification (superseded) | M0 | Yes | n/a | No — superseded by v2.2 | Inventory only |
| M0 package v2 | `download/ai-video-production-M0-package-v2.zip` SHA-256 `d5880f61…890ac82a9` | Specification (superseded) | M0 | Yes | n/a | No | Inventory only |
| M0 package v1 | `download/ai-video-production-M0-package.zip` SHA-256 `5d21ddf5…fa54fb84` | Specification (superseded) | M0 | Yes | n/a | No | Inventory only |

Version precedence resolved by decision trail: v2.2 is controlling (M0
review package + final closure changelog inside the v2.2 ZIP mark v2/v2.1
superseded; implementation reports cite v2.2 documents).

## B. Implementation source

| Item | Original location | Type | Milestone | Complete | Independently reproduced | Needed | Push status |
|---|---|---|---|---|---|---|---|
| M1–M4 cumulative source tree `m1/` (103 files: `src/avp/`, migrations 0001–0006, 26 test modules, 4 demo scripts, manifests, README, CHANGELOG, M4_REPORT) | `download/ai-video-production-M4-implementation.zip` SHA-256 `b908f22d…082f8fd3f7` | Original source | M1–M4 | Yes | **Yes** — deps installed from pinned requirements; 202/202 tests passed (50.09 s); VS1 demo re-run exit 0 | **Yes — canonical** | In progress — migrations + media pushed; per-area status below |
| M2-era snapshot | `download/ai-video-production-M2-implementation.zip` SHA-256 `49d17f68…d14ec77` | Original source (superseded by M4 ZIP) | M1–M2 | Yes | n/a (superset in M4 ZIP) | No | Inventory only |
| M3-era snapshot | `download/ai-video-production-M3-implementation.zip` SHA-256 `8083fbb0…6664e63c3` | Original source (superseded) | M1–M3 | Yes | n/a | No | Inventory only |
| M1-era snapshot | `download/ai-video-production-M1-implementation.zip` SHA-256 `21f03123…e012e82e` | Original source (superseded) | M1 | Yes | n/a | No | Inventory only |
| **M5 implementation** | **not present in accessible archive** | Source (missing) | M5 | **Unknown — cannot verify** | No | Yes, for YTP-D01 integration | **Not recoverable** — see `M5_RECOVERY_NOTICE.md` |

The M1/M2/M3 ZIPs are earlier snapshots of the same `m1/` tree (identical
layout, monotonically growing file counts: 50 → 72 → 94 → 115). The M4 ZIP
is the latest state and the sole push source. No competing versions were
found; file dates inside the ZIPs are monotonic (2026-11-29 21:49 →
2026-11-30 16:29).

Push status by area (this table is updated as staged pushes complete):

| Area | Files | Push status |
|---|---:|---|
| `migrations/` (0001–0006) | 6 | **Pushed** |
| `src/avp/media/` | 8 | **Pushed** |
| `src/avp/` root modules (config, db, statemachine, events, operations, ledger, storage, repos, bootstrap, errors, ids, logging_setup, __init__) | 13 | Pending (stage 3) |
| `src/avp/providers/` | 5 | Pending (stage 3) |
| `src/avp/orchestration/` | 4 | Pending (stage 3) |
| `src/avp/content/` | 10 | Pending (stage 4) |
| `src/avp/creative/` | 6 | Pending (stage 4) |
| `src/avp/service/` | 10 | Pending (stage 4) |
| `tests/` | 26 | Pending (stage 5) |
| `scripts/` (4 demos + environment_check) | 5 | Pending (stage 5) |
| manifests (`pyproject.toml`, `requirements.txt`, `.env.example`, `.gitignore`, `CHANGELOG.md`) | 5 | **Pushed** |
| governance/handoff docs (README, AGENTS, MILESTONE_STATUS, VERIFICATION_REPORT, PROJECT_HANDOFF, TECHNICAL_AUDIT, DECISION_RECORD, SOURCE_INVENTORY, M5_RECOVERY_NOTICE, assets/vs1/README) | 10 | **Pushed / pushing in this commit** |
| `docs/architecture/` + `docs/milestones/` + `docs/verification/` (M0 v2.2 set + M2–M4 reports) | 23 | Pending (stage 6) |
| conversation records (2 files) + `docs/source-record/APP_README_M4.md` | 3 | Pending (stage 6) |

## C. Reports and evidence

| Item | Original location | Type | Milestone | Complete | Independently reproduced | Push status |
|---|---|---|---|---|---|---|
| `M4_REPORT.md` | `download/M4_REPORT.md` (also inside M4 ZIP) | Report | M4 | Yes | Claims re-verified: 202/202 tests + VS1 re-run this session | Pending (stage 6) — `docs/milestones/` |
| `M3_REPORT.md` | `download/M3_REPORT.md` | Report | M3 | Yes | Not reproduced (claims: 151/151) | Pending (stage 6) |
| `M2_REPORT.md` | `download/M2_REPORT.md` | Report | M2 | Yes | Not reproduced (claims: 102/102 M1+M2) | Pending (stage 6) |
| `VS1_animatic_render.mp4` | `download/VS1_animatic_render.mp4` | Generated evidence | M4/VS1 | Yes | **Yes** — ffprobe re-verified; fresh demo structurally identical | Checksums in `assets/vs1/README.md`; binary not pushable (V-08) |
| `VS1_preview_320p.mp4` | same | Generated evidence | M4/VS1 | Yes | **Yes** — byte-identical re-render | same |
| `VS1_preview_frame.png` | same | Generated evidence | M4/VS1 | Yes | **Yes** — byte-identical re-render | same |
| `VS1_demo_report.json` | same | Generated evidence | M4/VS1 | Yes | Re-generated (ids/paths differ by design) | same |
| M0 verification/planning docs (21 files) | inside M0 v2.2 ZIP | Specification/evidence | M0 | Yes | n/a | Pending (stage 6) |

## D. Conversation records (decision provenance)

| Item | Original location | Type | Push status |
|---|---|---|---|
| `AI Video Production System.txt` (50,119 B, SHA-256 `2fc98ea8…858d1eb37`) | `upload/` | Conversation record | Pending (stage 6) → `docs/source-record/CONVERSATION_RECORD_AI_VIDEO_PRODUCTION_SYSTEM.txt` |
| `ChatGPT_YouTube-Pipeline-Recall_20261129-2341.md` (61,872 B, SHA-256 `2d299655…572c02f`) | `upload/` | Conversation record | Pending (stage 6) → `docs/source-record/CONVERSATION_RECORD_CHATGPT_RECALL_2026-11-29.md` |

Scanned for personal data and secrets before inclusion: no email addresses,
no credential patterns found.

## E. Git metadata

| Item | Finding |
|---|---|
| Original project Git history | **Does not exist.** The work predates this repository. |
| Workspace `.git` in the establishment sandbox (`/home/z/my-project/.git`, branch `main`, 13 commits with UUID-message names, no remotes/tags) | Inspected. These are session-workspace snapshots, not project history; not used. **No historical commit history was fabricated** — repository commits carry establishment dates only. Original milestone dates are recorded from evidence in `docs/MILESTONE_STATUS.md`. |
| Tags/releases | None existed; none fabricated. |
