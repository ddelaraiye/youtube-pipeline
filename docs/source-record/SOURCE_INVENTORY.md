# SOURCE INVENTORY

Established 2026-12-14 during repository establishment, per directive §4.
"Independent reproduction" means re-executed in the establishment sandbox,
not merely recorded. Push status refers to this repository. This file is the execution tracker: every row states verified reality as of
its last update. The clean-checkout verification in §H is anchored at
`035b179`; later inventory corrections and the M5 source recovery are
recorded in subsequent sections.

## A. Controlling specifications (M0)

| Item | Original location | Type | Milestone | Complete | Independently reproduced | Needed to build/test | Push status |
|---|---|---|---|---|---|---|---|
| M0 package v2.2 (controlling) | `download/ai-video-production-M0-package-v2.2.zip` SHA-256 `336d65ab…3445d10a28` | Specification | M0 | Yes (25 files) | n/a (spec) | Reference for architecture/tests | **Pushed & blob-verified** — all 23 text members (20 docs + `environment_check.py` + `.gitignore`/README set) are in `docs/`, `scripts/`, root; every pushed blob SHA-1 matches the ZIP member. VS1 binaries never were package members |
| M0 package v2.1 | `download/ai-video-production-M0-package-v2.1.zip` SHA-256 `93616218…502fb05232` | Specification (superseded) | M0 | Yes | n/a | No — superseded by v2.2 | Inventory only |
| M0 package v2 | `download/ai-video-production-M0-package-v2.zip` SHA-256 `d5880f61…890ac82a9` | Specification (superseded) | M0 | Yes | n/a | No | Inventory only |
| M0 package v1 | `download/ai-video-production-M0-package.zip` SHA-256 `5d21ddf5…fa54fb84` | Specification (superseded) | M0 | Yes | n/a | No | Inventory only |

Version precedence resolved by decision trail: v2.2 is controlling (M0
review package + final closure changelog inside the v2.2 ZIP mark v2/v2.1
superseded; implementation reports cite v2.2 documents).

## B. Implementation source

| Item | Original location | Type | Milestone | Complete | Independently reproduced | Needed | Push status |
|---|---|---|---|---|---|---|---|
| M1–M4 cumulative source tree `m1/` (103 files: `src/avp/`, migrations 0001–0006, 26 test modules, 4 demo scripts, manifests, README, CHANGELOG, M4_REPORT) | `download/ai-video-production-M4-implementation.zip` SHA-256 `b908f22d…082f8fd3f7` | Original source | M1–M4 | Yes | **Yes** — deps installed from pinned requirements; 202/202 tests passed (50.09 s); VS1 demo re-run exit 0 | **Yes — canonical** | **Pushed & verified complete** (see per-area table below; every blob SHA-1 matched the canonical tree; see §F for the forward fidelity fixes) |
| M2-era snapshot | `download/ai-video-production-M2-implementation.zip` SHA-256 `49d17f68…d14ec77` | Original source (superseded by M4 ZIP) | M1–M2 | Yes | n/a (superset in M4 ZIP) | No | Inventory only |
| M3-era snapshot | `download/ai-video-production-M3-implementation.zip` SHA-256 `8083fbb0…6664e63c3` | Original source (superseded) | M1–M3 | Yes | n/a | No | Inventory only |
| M1-era snapshot | `download/ai-video-production-M1-implementation.zip` SHA-256 `21f03123…e012e82e` | Original source (superseded) | M1 | Yes | n/a | No | Inventory only |
| **M5 implementation** | Library nested archive: `UNPACK.zip` → `UNPACK/Youtube-Pipeline.zip` → `Youtube-Pipeline/M5_video_platform_source.zip`; SHA-256 `177aebb54321019cb2ec4dc67771f99af9b2cc47c177ae94f4d6a415a093e4e1` | Source archive (reconstructed host + M5 capabilities) | M5 | Yes — archive inventory complete | **Partially reproduced:** 20/20 demo steps; 71/71 tests in module-wise runs; one-process full suite did not complete in this environment | Yes — capability reference for YTP-D01, not as a second host | **Recovered in Library; not copied into repo.** The prior eight ZIP scan did not include this nested Library archive; see §I and `M5_RECOVERY_NOTICE.md` |

The M1/M2/M3 ZIPs are earlier snapshots of the same `m1/` tree (identical
layout, monotonically growing file counts: 50 → 72 → 94 → 115). The M4 ZIP
is the latest state and the sole push source. No competing versions were
found; file dates inside the ZIPs are monotonic (2026-11-29 21:49 →
2026-11-30 16:29).

Push status by area (final, all blob-verified):

| Area | Files | Push status |
|---|---:|---|
| `migrations/` (0001–0006) | 6 | Pushed (commit 66c4357) |
| `src/avp/` root modules (config, db, statemachine, events, operations, ledger, storage, repos, bootstrap, errors, ids, logging_setup) | 12 | Pushed (commits 5f84bd8 core + a89c4cc-era scaffolding) |
| `src/avp/providers/` | 7 | Pushed (commit 3151978). Count corrected 2026-12-15: the tracker previously grouped 5; the canonical M4-ZIP layout — and this repository — holds 7 files (incl. `__init__.py` + mock lanes). Repository == ZIP, verified |
| `src/avp/orchestration/` | 3 | Pushed (commit 3151978). Count corrected 2026-12-15: canonical M4-ZIP layout — and this repository — holds 3 files; the earlier grouping of 4 was approximate. Repository == ZIP, verified |
| `src/avp/media/` | 8 | Pushed (commits 89918d5/4a504d9/d91373d/2b99aa4) + integrity fix `43a6d68` restored canonical ZIP bytes for registry.py (`803e6b28`), render.py (`901cf24f`), timeline.py (`f54d41a8`) |
| `src/avp/content/` | 10 | Pushed (commits 38c1a67/0c40a98/dc505ae) + integrity fixes `43a6d68` (mock_script.py `3ec829bf`, breakdown.py `51eedf59`) and `e4839ad` (manifest.py `4eb41b92`) restored canonical ZIP bytes |
| `src/avp/creative/` | 6 | Pushed & verified (commits a5350ff part 1 + 800f1d0 part 2; every blob SHA-1 matches the canonical tree, incl. generation.py `d02327af…`) |
| `src/avp/service/` | 10 | Pushed & verified (commit dabdfd1; all 10 blob SHA-1s match the canonical tree) |
| `src/avp/__init__.py` | 1 | Pushed |
| `tests/` (26 test modules + conftest + m4_helpers + media_fixtures) | 29 | **Pushed & verified** — all 29 files present on main, unmodified from the M4 ZIP (anchor commit `d0ee6759` onward; 59dd7a01-era completion confirmed 2026-12-15) |
| `scripts/` (4 demos + environment_check) | 5 | **Pushed & verified** — all 5 present on main unmodified (incl. `environment_check.py` from the M0 v2.2 package) |
| manifests (`pyproject.toml`, `requirements.txt`, `.env.example`, `.gitignore`, `CHANGELOG.md`) | 5 | Pushed (commit ef30345) |
| `docs/` (architecture 6, milestones 11, verification 6, decisions 1, source-record 3 text + 2 conversation records excluded, PROJECT_HANDOFF, TECHNICAL_AUDIT) | 31 | **Complete** — architecture (commits 3a1a9163 part 3 incl.), milestones (59dd7a01 + 996802d + 9bf343fb), verification (fc57ec70 + cadf2245 + a2c5b071 + bbc681ba + 0e177f7c), APP_README_M4 (5c080800); every pushed blob SHA-1 matches the canonical M0 v2.2 ZIP / M4 ZIP member. Details in §G |
| `assets/vs1/` text evidence (`README.md`, `SHA256SUMS.txt`, `VS1_demo_report.json`) | 3 | **Pushed & verified** — binaries not pushable (V-08 text-only channel); original SHA-256s recorded in `README.md` + `SHA256SUMS.txt` |
| root `README.md`, `AGENTS.md`, `MILESTONE_STATUS.md`, `VERIFICATION_REPORT.md` | 4 | Pushed (commit a89c4cc / ef30345) |

## C. Reports and evidence

| Item | Original location | Type | Milestone | Complete | Independently reproduced | Push status |
|---|---|---|---|---|---|---|
| `M4_REPORT.md` | `download/M4_REPORT.md` (also inside M4 ZIP) | Report | M4 | Yes | Claims re-verified: 202/202 tests + VS1 re-run this session | **Pushed** → `docs/milestones/` (blob-verified vs canonical tree) |
| `M3_REPORT.md` | `download/M3_REPORT.md` | Report | M3 | Yes | Not reproduced (claims: 151/151) | **Pushed** → `docs/milestones/` |
| `M2_REPORT.md` | `download/M2_REPORT.md` | Report | M2 | Yes | Not reproduced (claims: 102/102 M1+M2) | **Pushed** → `docs/milestones/` |
| `VS1_animatic_render.mp4` | `download/VS1_animatic_render.mp4` | Generated evidence | M4/VS1 | Yes | **Yes** — ffprobe re-verified; fresh demo structurally identical | **Intentionally omitted from push** (V-08: binary not transferable over the text-only API channel). SHA-256 recorded in `assets/vs1/README.md` + `SHA256SUMS.txt`; reproducible from `scripts/demo_vs1_render.py` |
| `VS1_preview_320p.mp4` | same | Generated evidence | M4/VS1 | Yes | **Yes** — byte-identical re-render | **Intentionally omitted** — same rationale |
| `VS1_preview_frame.png` | same | Generated evidence | M4/VS1 | Yes | **Yes** — byte-identical re-render | **Intentionally omitted** — same rationale |
| `VS1_demo_report.json` | same | Generated evidence | M4/VS1 | Yes | Re-generated (ids/paths differ by design) | **Pushed** → `assets/vs1/` |
| M0 verification/planning docs (21 files) | inside M0 v2.2 ZIP | Specification/evidence | M0 | Yes | n/a | **Pushed** — see §G reconciliation |

## D. Conversation records (decision provenance)

| Item | Original location | Type | Push status |
|---|---|---|---|
| `AI Video Production System.txt` (50,119 B, SHA-256 `2fc98ea8…858d1eb37`) | `upload/` | Conversation record | **Intentionally omitted from push** (directive §6: include only where records carry decision-provenance value). Every decision fact needed to build/test is already captured verbatim in `M5_RECOVERY_NOTICE.md`, `PROJECT_HANDOFF.md`, `TECHNICAL_AUDIT.md`, `VERIFICATION_REPORT.md` and `DECISION_RECORD_YTP-D01.md`. Raw transcript preserved in the owner archive with the SHA-256 above. |
| `ChatGPT_YouTube-Pipeline-Recall_20261129-2341.md` (61,872 B, SHA-256 `2d299655…572c02f`) | `upload/` | Conversation record | **Intentionally omitted from push** — same rationale |

Scanned for personal data and secrets before inclusion decisions: no email
addresses, no credential patterns found in either record.

## E. Git metadata

| Item | Finding |
|---|---|
| Original project Git history | **Does not exist.** The work predates this repository. |
| Workspace `.git` in the establishment sandbox (`/home/z/my-project/.git`, branch `main`, commits with UUID-message names, no remotes/tags) | Inspected. These are session-workspace snapshots, not project history; not used. **No historical commit history was fabricated** — repository commits carry establishment dates only. Original milestone dates are recorded from evidence in `docs/MILESTONE_STATUS.md`. |
| Tags/releases | None existed; none fabricated. |

## F. Integrity record (2026-12-14/15)

Pushed content is verified by comparing GitHub blob SHA-1s against
`git hash-object` of the canonical tree (M4 ZIP `m1/`; M0 v2.2 ZIP members).
Six divergences were found and fixed by forward commits (no history
rewrite):

1. Commit `43a6d68` — media registry/render/timeline + content
   mock_script/breakdown restored to exact M4-ZIP bytes (pushed blobs had
   diverged from the canonical ZIP members).
2. Commit `e4839ad` — content/manifest.py restored to canonical blob
   `4eb41b92` (its message-completes the `43a6d68` restoration, whose
   message had named only the three media modules).
3. Commit `21504eae` — `docs/verification/GITHUB_REUSE_ASSESSMENT.md`
   re-pushed after blob comparison found one extra blank line vs the
   canonical ZIP member; corrected blob = canonical `caf10f9034f1b3f10e3b8ac889cccfbf6a9967c5`
   (verified post-push).
4. Commits `300bba5` / `48a4a0f` / `035b179` — fidelity sweep (2026-12-15,
   full-repo blob re-verification against the M4 ZIP) found 6 pushed files
   whose blobs diverged from the canonical members by exactly the final
   byte(s): missing trailing newline on `src/avp/repos.py`,
   `src/avp/creative/characters.py`, `src/avp/creative/__init__.py`,
   `src/avp/orchestration/__init__.py`, `src/avp/providers/__init__.py`,
   and the canonical final blank line on `src/avp/errors.py`. All six were
   re-pushed verbatim and post-push blob-verified equal to the canonical
   members (`e5864638…`, `0fb54b84…`, `d9e9fcb8…`, `f196d093…`,
   `fafc2d43…`, `6349c79b…`).

## G. Transfer reconciliation record (2026-12-15)

Per the owner's revised directive, the remaining inventory items were
judged on content (unique information necessary for implementation,
accepted decisions, reproducibility, or operational handoff) — not on
inventory quota. Outcome:

**Transferred & blob-verified (2026-12-14/15 session):**

| File | Reason it is unique | Commit |
|---|---|---|
| `docs/milestones/M0_FINAL_CLOSURE_CHANGELOG.md` | Authoritative v2.1→v2.2 closure record: Generation Yield accounting rules, T-V acceptance strengthening, canonical-budget reconciliation, correction classification, consistency check | 996802d |
| `docs/milestones/M0_REVIEW_PACKAGE.md` | Owner approval gate; consolidated Group A/B decision register; authorization boundaries; named in PROJECT_HANDOFF as controlling spec | 996802d |
| `docs/milestones/M0_VERIFICATION_RECORD.md` | Blueprint §27 checklist + evidence register (E1 URLs + dates) + owner test cards T1–T7/T-V (only place the seven-criterion Kokoro acceptance is operationalized) + risks R-19..R-24 + deviations register | 9bf343fb |
| `docs/verification/CLOUD_COMPUTE_ASSESSMENT.md` | E1 provider facts (Kaggle two-T4 correction, quotas, billing traps), GPU single-device fit table, compute policy, CC-1..CC-9 | cadf2245 |
| `docs/verification/FREE_TOOL_ASSESSMENT.md` | Four-status rights scheme definition + seven rights layers (enforced by src/avp/creative rights taxonomy); $0 toolchain per stage; exclusion register | a2c5b071 |
| `docs/verification/HOSTED_GENERATION_ASSESSMENT.md` | Flow per-model credit table (E1), Gemini free-tier matrix with exact TTS model IDs + data-use warning, voice lanes, rights matrix, HG-1..HG-9 | bbc681ba |
| `docs/verification/GITHUB_REUSE_ASSESSMENT.md` | License-verification evidence base for the adopted stack; build-vs-reuse boundary (the platform core src/avp implements); rejection register with verified reasons; UNVERIFIED register | 0e177f7c (+ fix 21504eae) |
| `docs/source-record/APP_README_M4.md` | Canonical application README from the M4 ZIP (predates M4 — defect A-02): the only application-authored operational documentation; referenced by PROJECT_HANDOFF + TECHNICAL_AUDIT | 5c080800 |

**Intentionally omitted (documented reasons, not gaps):**

- Two conversation records (`AI Video Production System.txt`,
  `ChatGPT_YouTube-Pipeline-Recall_20261129-2341.md`) — directive §6:
  all decision facts already captured verbatim in the five repo documents
  listed in §D; raw transcripts remain in the owner archive with SHA-256.
- VS1 binaries (`VS1_animatic_render.mp4`, `VS1_preview_320p.mp4`,
  `VS1_preview_frame.png`) — V-08: binary transfer impossible on the
  text-only API channel; SHA-256 checksums recorded in
  `assets/vs1/README.md` + `SHA256SUMS.txt`; outputs reproducible from
  `scripts/demo_vs1_render.py` (VS1 reproducibility is check V-04/05 of
  VERIFICATION_REPORT.md).

**Genuinely outstanding (cannot be closed from the accessible archive):**

- M5 source implementation — not present in any of the 8 archive ZIPs
  (member-level negative scan recorded in §B); recovery is the next
  engineering task per `M5_RECOVERY_NOTICE.md` and DECISION_RECORD_YTP-D01.
- Owner-executed validation tests T1–T7 + T-V (M0.5) — these are owner
  actions defined in `docs/milestones/M0_VERIFICATION_RECORD.md` §5, not
  repository content; none are claimed passed.

No duplicate or filler documents were created to make the inventory look
complete; every pushed file is verbatim canonical content whose blob
SHA-1 matches its source.

## H. Final verification record (2026-12-15, clean checkout HEAD `035b179`)

All eight checks executed on a fresh `git clone` of this repository (no
test weakening; suite run as-is):

| # | Check | Result |
|---|---|---|
| 1 | Source completeness vs this inventory (tests 29, scripts 5, migrations 6, `src/avp/` 57 files per ZIP layout, docs 28, assets/vs1 3, root 9) | PASS |
| 2 | Blob SHA-1 fidelity vs canonical sources (M4 ZIP `m1/` + M0 v2.2 ZIP members): 104 compared — all matched; the only mapping-level difference is the root `README.md`, which is the establishment-authored repository README by design (the application README is preserved verbatim at `docs/source-record/APP_README_M4.md`, blob-verified) | PASS |
| 3 | Dependencies: all 9 `requirements.txt` pins match the installed environment exactly; defect A-01 (`pillow` missing from requirements, required by `tests/media_fixtures.py`) re-confirmed present — recorded, not silently fixed | PASS (A-01 noted) |
| 4 | Full test suite, unmodified: **202 passed in 49.12 s, exit 0** | PASS |
| 5 | Scripts runnable: `demo_recovery.py` (DEMO RESULT: PASS), `demo_content_pipeline.py` (exit 0, validated manifest), `demo_creative_pipeline.py` (13 steps, all lanes MOCK), `environment_check.py` (read-only probe, exit 0) | PASS |
| 6 | Migrations/bootstrap on a fresh database: `python -m avp.bootstrap` exit 0 — 32 tables, WAL mode, seeds (channel, ACTION_CINEMATIC profile, default 50-credit `flow` DAY window), `paid_ops_enabled=false` | PASS |
| 7 | VS1 reproducibility: `demo_vs1_render.py` re-run exit 0; fresh `VS1_preview_320p.mp4` **byte-identical** (SHA-256 `1e307d77…` == original == `assets/vs1/SHA256SUMS.txt`); fresh animatic structurally identical (60.0 s, h264/aac, 1280×720@12 fps, same byte size 371137) with a differing byte hash — the recorded, accepted limitation A-05 (byte-level render determinism not achieved by design) | PASS (A-05 noted) |
| 8 | Secrets scan over every tracked file: no credential patterns found | PASS |

Verification environment: Python 3.12, ffmpeg 7.1.5 (libx264/libass/aac),
2 vCPU / 4 GB RAM sandbox; suite run unmodified from the repository.


## I. M5 source recovery and compatibility verification (2026-12-14)

The previously missing M5 archive was found inside the Library's nested
`UNPACK.zip` container. The exact source archive is
`M5_video_platform_source.zip` (74 ZIP entries; 331,962 uncompressed bytes;
SHA-256 `177aebb54321019cb2ec4dc67771f99af9b2cc47c177ae94f4d6a415a093e4e1`).

Independent verification in the inspection environment (Python 3.13.5,
pytest 9.0.2, FFmpeg/ffprobe 7.1.5):

- VS-1 demonstration: 20/20 steps passed.
- Seven test modules: 71/71 passed when run module-wise (12 API, 16 approval
  binding, 4 Notion mock, 12 QA engine, 9 M1–M4 regression, 8 reviews and
  revisions, 10 subtitles).
- A single-process run of all 71 tests did not complete within the available
  90–300 second execution windows; no assertion failure was reported before
  timeout. Do not record a one-process full-suite pass.

Compatibility comparison:

- Canonical M4 migrations 0001–0006 create 31 tables.
- M5's reconstructed host creates 15 tables.
- Only four table names overlap (`assets`, `events`, `manifests`,
  `renders`), and all four have different column contracts.

Conclusion: the M5 source is recovered as a capability/reference archive.
Its reconstructed host is not the M4 application and must not be merged.
Only QA, editorial review, revision and approval capabilities may be mapped
onto M4's existing persistence, asset registry and render identity. No M5
source or migration has been imported into this repository.
