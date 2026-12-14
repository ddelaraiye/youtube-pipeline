# SOURCE INVENTORY

Established 2026-12-14 during repository establishment, per directive §4.
"Independent reproduction" means re-executed in the establishment sandbox
on 2026-12-14, not merely recorded. Push status refers to this repository;
staged pushes complete in order (text-only API channel — see V-08 in
`docs/VERIFICATION_REPORT.md`). This file is the execution tracker: every
row below states verified reality as of its last update (2026-12-14,
HEAD `e4839ad` + tests/scripts staging in progress).

## A. Controlling specifications (M0)

| Item | Original location | Type | Milestone | Complete | Independently reproduced | Needed to build/test | Push status |
|---|---|---|---|---|---|---|---|
| M0 package v2.2 (controlling) | `download/ai-video-production-M0-package-v2.2.zip` SHA-256 `336d65ab…3445d10a28` | Specification | M0 | Yes (25 files) | n/a (spec) | Reference for architecture/tests | Recovered locally (25 files, blob SHA-1s precomputed); **push pending (stage 5)** |
| M0 package v2.1 | `download/ai-video-production-M0-package-v2.1.zip` SHA-256 `93616218…502fb05232` | Specification (superseded) | M0 | Yes | n/a | No — superseded by v2.2 | Inventory only |
| M0 package v2 | `download/ai-video-production-M0-package-v2.zip` SHA-256 `d5880f61…890ac82a9` | Specification (superseded) | M0 | Yes | n/a | No | Inventory only |
| M0 package v1 | `download/ai-video-production-M0-package.zip` SHA-256 `5d21ddf5…fa54fb84` | Specification (superseded) | M0 | Yes | n/a | No | Inventory only |

Version precedence resolved by decision trail: v2.2 is controlling (M0
review package + final closure changelog inside the v2.2 ZIP mark v2/v2.1
superseded; implementation reports cite v2.2 documents).

## B. Implementation source

| Item | Original location | Type | Milestone | Complete | Independently reproduced | Needed | Push status |
|---|---|---|---|---|---|---|---|
| M1–M4 cumulative source tree `m1/` (103 files: `src/avp/`, migrations 0001–0006, 26 test modules, 4 demo scripts, manifests, README, CHANGELOG, M4_REPORT) | `download/ai-video-production-M4-implementation.zip` SHA-256 `b908f22d…082f8fd3f7` | Original source | M1–M4 | Yes | **Yes** — deps installed from pinned requirements; 202/202 tests passed (50.09 s); VS1 demo re-run exit 0 | **Yes — canonical** | **`src/avp/` + migrations + manifests complete (18 commits)**; tests/scripts/docs staged — per-area status below |
| M2-era snapshot | `download/ai-video-production-M2-implementation.zip` SHA-256 `49d17f68…d14ec77` | Original source (superseded by M4 ZIP) | M1–M2 | Yes | n/a (superset in M4 ZIP) | No | Inventory only |
| M3-era snapshot | `download/ai-video-production-M3-implementation.zip` SHA-256 `8083fbb0…6664e63c3` | Original source (superseded) | M1–M3 | Yes | n/a | No | Inventory only |
| M1-era snapshot | `download/ai-video-production-M1-implementation.zip` SHA-256 `21f03123…e012e82e` | Original source (superseded) | M1 | Yes | n/a | No | Inventory only |
| **M5 implementation** | **not present in accessible archive** | Source (missing) | M5 | **Unknown — cannot verify** | No | Yes, for YTP-D01 integration | **Not recoverable** — see `M5_RECOVERY_NOTICE.md`. Member-level re-check 2026-12-14: all 8 archive ZIPs (`download/ai-video-production-*.zip`) scanned at ZIP-member level — **no `m5`/`app/` members, no nested archives**; negative result confirms the notice |

The M1/M2/M3 ZIPs are earlier snapshots of the same `m1/` tree (identical
layout, monotonically growing file counts: 50 → 72 → 94 → 115). The M4 ZIP
is the latest state and the sole push source. No competing versions were
found; file dates inside the ZIPs are monotonic (2026-11-29 21:49 →
2026-11-30 16:29).

Push status by area (this table is updated as staged pushes complete):

| Area | Files | Push status |
|---|---:|---|
| `migrations/` (0001–0006) | 6 | Pushed (commit 66c4357) |
| `src/avp/` root modules (config, db, statemachine, events, operations, ledger, storage, repos, bootstrap, errors, ids, logging_setup) | 12 | Pushed (commits 5f84bd8 core + a89c4cc-era scaffolding) |
| `src/avp/providers/` | 5 | Pushed (commit 3151978) |
| `src/avp/orchestration/` | 4 | Pushed (commit 3151978) |
| `src/avp/media/` | 8 | Pushed (commits 89918d5/4a504d9/d91373d/2b99aa4) + integrity fix `43a6d68` restored canonical ZIP bytes for registry.py (`803e6b28`), render.py (`901cf24f`), timeline.py (`f54d41a8`) |
| `src/avp/content/` | 10 | Pushed (commits 38c1a67/0c40a98/dc505ae) + integrity fixes `43a6d68` (mock_script.py `3ec829bf`, breakdown.py `51eedf59`) and `e4839ad` (manifest.py `4eb41b92`) restored canonical ZIP bytes |
| `src/avp/creative/` | 6 | Pushed & verified (commits a5350ff part 1 + 800f1d0 part 2; every blob SHA-1 matches the canonical tree, incl. generation.py `d02327af…`) |
| `src/avp/service/` | 10 | Pushed & verified (commit dabdfd1; all 10 blob SHA-1s match the canonical tree) |
| `src/avp/__init__.py` | 1 | Pushed |
| `tests/` (26 test modules + conftest + m4_helpers + media_fixtures) | 29 | Pending (stage 4) — blob SHA-1s precomputed; push in progress |
| `scripts/` (4 demos + environment_check) | 5 | Pending (stage 4) |
| manifests (`pyproject.toml`, `requirements.txt`, `.env.example`, `.gitignore`, `CHANGELOG.md`) | 5 | Pushed (commit ef30345) |
| `docs/` (architecture 6, milestones 11, verification 6, decisions 1, source-record 5, PROJECT_HANDOFF, TECHNICAL_AUDIT) | 31 | decisions 1 + source-record 2 + PROJECT_HANDOFF + TECHNICAL_AUDIT pushed (commit a89c4cc); architecture/milestones/verification (23 files) **pending (stage 5)** — recovered locally with precomputed blob SHA-1s |
| `assets/vs1/` text evidence (`README.md` pushed; `SHA256SUMS.txt` + `VS1_demo_report.json` pending stage 4) | 3 | Partial — binaries not pushable (V-08), checksums documented |
| root `README.md`, `AGENTS.md`, `MILESTONE_STATUS.md`, `VERIFICATION_REPORT.md` | 4 | Pushed (commit a89c4cc / ef30345) |

## C. Reports and evidence

| Item | Original location | Type | Milestone | Complete | Independently reproduced | Push status |
|---|---|---|---|---|---|---|
| `M4_REPORT.md` | `download/M4_REPORT.md` (also inside M4 ZIP) | Report | M4 | Yes | Claims re-verified: 202/202 tests + VS1 re-run this session | Pending (stage 5) → `docs/milestones/` |
| `M3_REPORT.md` | `download/M3_REPORT.md` | Report | M3 | Yes | Not reproduced (claims: 151/151) | Pending (stage 5) |
| `M2_REPORT.md` | `download/M2_REPORT.md` | Report | M2 | Yes | Not reproduced (claims: 102/102 M1+M2) | Pending (stage 5) |
| `VS1_animatic_render.mp4` | `download/VS1_animatic_render.mp4` | Generated evidence | M4/VS1 | Yes | **Yes** — ffprobe re-verified; fresh demo structurally identical | Checksums in `assets/vs1/README.md`; binary not pushable (V-08) |
| `VS1_preview_320p.mp4` | same | Generated evidence | M4/VS1 | Yes | **Yes** — byte-identical re-render | same |
| `VS1_preview_frame.png` | same | Generated evidence | M4/VS1 | Yes | **Yes** — byte-identical re-render | same |
| `VS1_demo_report.json` | same | Generated evidence | M4/VS1 | Yes | Re-generated (ids/paths differ by design) | Text file — push pending (stage 4) → `assets/vs1/` |
| M0 verification/planning docs (21 files) | inside M0 v2.2 ZIP | Specification/evidence | M0 | Yes | n/a | Pending (stage 5) |

## D. Conversation records (decision provenance)

| Item | Original location | Type | Push status |
|---|---|---|---|
| `AI Video Production System.txt` (50,119 B, SHA-256 `2fc98ea8…858d1eb37`) | `upload/` | Conversation record | **Excluded from push** (directive §6: include only where records carry decision-provenance value). Every decision fact needed to build/test is already captured verbatim in `M5_RECOVERY_NOTICE.md`, `PROJECT_HANDOFF.md`, `TECHNICAL_AUDIT.md`, `VERIFICATION_REPORT.md` and `DECISION_RECORD_YTP-D01.md`. Raw transcript preserved in the owner archive with the SHA-256 above. |
| `ChatGPT_YouTube-Pipeline-Recall_20261129-2341.md` (61,872 B, SHA-256 `2d299655…572c02f`) | `upload/` | Conversation record | **Excluded from push** — same rationale |

Scanned for personal data and secrets before inclusion decisions: no email
addresses, no credential patterns found in either record.

## E. Git metadata

| Item | Finding |
|---|---|
| Original project Git history | **Does not exist.** The work predates this repository. |
| Workspace `.git` in the establishment sandbox (`/home/z/my-project/.git`, branch `main`, 13 commits with UUID-message names, no remotes/tags) | Inspected. These are session-workspace snapshots, not project history; not used. **No historical commit history was fabricated** — repository commits carry establishment dates only. Original milestone dates are recorded from evidence in `docs/MILESTONE_STATUS.md`. |
| Tags/releases | None existed; none fabricated. |

## F. Integrity record (2026-12-14)

Staged pushes are verified by comparing GitHub blob SHA-1s against
`git hash-object` of the canonical tree (`work/m4-canonical/`). Two
divergences were found and fixed by forward commits (no history rewrite):

1. Commit `43a6d68` — media registry/render/timeline + content
   mock_script/breakdown restored to exact M4-ZIP bytes (pushed blobs had
   diverged from the canonical ZIP members).
2. Commit `e4839ad` — content/manifest.py restored to canonical blob
   `4eb41b92` (its message-completes the `43a6d68` restoration, whose
   message had named only the three media modules).
