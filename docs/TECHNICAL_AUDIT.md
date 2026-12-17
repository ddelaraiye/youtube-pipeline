# TECHNICAL_AUDIT.md

Written during repository establishment (2026-12-14). Findings are separated
into (A) defects/limitations verified in this session, (R) risks, and (V)
claims recorded by earlier reports that were **not** re-verified here. Each
finding names the exact files involved. The directive's previously prepared
`TECHNICAL_AUDIT.md` was not accessible (V-07); this document is fresh and
does not inherit its contents.

## A. Verified findings (2026-12-14 establishment; 2026-12-16 P1 branch verification)

**A-01 — Pillow test dependency was omitted; declaration corrected and
clean-install verified (2026-12-16).**
`tests/media_fixtures.py` imports `PIL`; `tests/m4_helpers.py` imports
`media_fixtures`; consequently five M4 test modules fail collection when
Pillow is absent. The prior establishment run verified that installing
Pillow 11.3.0 manually made the 202-test suite pass. The correction adds
`pillow==11.3.0` to the pinned `requirements.txt` test dependencies and
`Pillow>=11,<12` to the `dev` optional extra in `pyproject.toml`
(reconciled onto the product branch without discarding its newer
packaging configuration). Pillow remains test/fixture-only; it is not an
application runtime dependency. Clean-install verification completed
2026-12-16: a fresh Python 3.12.16 venv installed only the documented
dependencies and ran the full suite (207 passed) plus the VS1
demonstration.

**A-02 — canonical `README.md` predates M4.** The README shipped inside the
M4 ZIP (preserved verbatim at `docs/source-record/APP_README_M4.md`) still
describes "M1+M2+M3", cites "151 tests" and omits the `src/avp/media/`
module, the M4 routes and migration 0006. The authoritative M4 facts live
in `M4_REPORT.md` (202 tests; 107 routes; tables `render_timelines`,
`renders`, `render_previews`, `subtitle_tracks`). The repository root
`README.md` (authored at establishment) carries the corrected current
state; the stale canonical file is preserved unmodified as evidence.

**A-03 — M5 source recovered; reconstructed host is incompatible with
canonical M4 (integration not started).** The archive
`M5_video_platform_source.zip` was found inside the Library's nested
`UNPACK.zip` / `Youtube-Pipeline.zip` chain. Its SHA-256 and reproduction
record are in `docs/source-record/M5_RECOVERY_NOTICE.md`. M5's own report
states that its execution environment lacked M1–M4 source and reconstructed
a minimal host. Schema comparison confirms only four overlapping table
names between the M5 host and M4, with all four column contracts different.
Do not merge M5 migration 001, host repositories or render engine. Adapt
only the QA/review/revision/approval capabilities to M4's existing
registries and additive migration sequence. The 20/20 demo and 71/71
module-wise tests were reproduced; a single-process 71-test run did not
complete in this environment.
**Resolution (P3, 2026-12-17, branch `product/personal-studio-v1`):** the
capability adaptation was implemented under explicit owner authorization
— `migrations/0007_qa_editorial.sql` + `src/avp/qa/` +
`src/avp/service/routes_m5.py` + Studio Review workspace, proven by
`tests/test_qa_editorial_m5.py` against real M4 renders (full suite 228
passed). The reconstructed host remains un-merged; A-03's schema
incompatibility finding stands as the reason the capabilities were
re-implemented on M4 contracts rather than imported.

**A-04 — VS1 binary evidence not committed.** The establishment sandbox has
no git CLI credentials; GitHub writes go through a text-only API channel
that cannot carry binary files. The four VS1 evidence files are preserved
in the owner's archive with SHA-256 checksums recorded in
`assets/vs1/README.md`; the demonstration is fully reproducible from
`scripts/demo_vs1_render.py` (preview assets byte-identical on re-run).

**A-05 — master render is not byte-deterministic across runs (accepted,
documented).** Re-running the demo produced a structurally identical
render (H.264 1280×720@12fps, AAC, 60.0 s, exactly 371,137 bytes) with a
different SHA-256 (`1152d8b7…` vs `b3036397…`), while both preview assets
were byte-identical. This does not contradict the design: render *identity*
in `src/avp/media/registry.py` is a deterministic function of inputs
(timeline hash + asset checksums + settings hash + ffmpeg version) used for
idempotent reuse within one database — byte-level output determinism is
never claimed. Documented so nobody mistakes the differing hashes for a
reproduction failure.

**A-06 — renders execute synchronously in-process (limitation, recorded by
M4_REPORT §5 and confirmed by module shape in `src/avp/media/render.py`).**
No background worker exists in M4; the API blocks until the FFmpeg
subprocess finishes. Acceptable at sandbox scale; a worker/queue belongs to
a later reliability milestone (M7 territory), not to repository
establishment.

**A-07 — Studio detail page showed "Current stage" for archived
productions (defect, fixed on the product branch).**
`renderProductionDetail` in `src/avp/web/static/studio.js` treats
`ARCHIVED` as a stopped state for the summary row ("LAST ACTIVE STAGE")
but its caption chain only handled FAILED / PAUSED_ALLOWANCE_EXHAUSTED /
CANCELLED, so archived productions fell through to the active-production
caption "Current stage". The ARCHIVED branch now renders "Archived here",
matching the sibling captions ("Failed here", "Paused here", "Stopped
here"). Regression test:
`tests/test_studio_ui.py::test_studio_archived_productions_get_archived_caption`.
Reachability note: `ARCHIVED` cannot be produced through the API today
(its only approved transition is REJECTED → ARCHIVED, and REJECTED has no
incoming transition until the M5 QA capability integrates), so the fix
protects the future integration path; the parallel FAILED caption
("Failed here") plus "LAST ACTIVE STAGE" summary were verified live in the
2026-12-16 browser smoke test.

**A-08 — `tests/test_generation_requests.py` used a package-style import
that fails under the documented setup (defect, fixed).**
The test imported `from tests.conftest import build_pipeline_job`. With
no `tests/__init__.py`, pytest's prepend import mode places `tests/`
—not the repository root—on `sys.path`, so the documented invocation
(bare `pytest` after `pip install -r requirements.txt && pip install
-e .`) failed with `ModuleNotFoundError: No module named 'tests'`. The
earlier 202/202 pass was produced from a different checkout/invocation
that masked the defect; the clean-environment run exposed it, and a
pristine `main` checkout failed identically under bare `pytest` on
2026-12-16 before the fix. Fixed by aligning with the repository's
established sibling-import convention (`from conftest import
build_pipeline_job`); no assertion was changed or weakened.

**A-09 — request-scoped SQLite connections were not usable across
threads; parallel Studio first-paint fetches returned intermittent 500s
(defect, fixed).**
`avp.db.connect` opened connections without `check_same_thread=False`.
FastAPI runs sync dependency setup, endpoint execution and teardown on
different anyio worker threads, so one request-scoped connection
legitimately crosses threads; sequential traffic (tests, demos, curl)
accidentally reused the same idle worker thread and masked the defect
since M1. The P1 Studio fires six parallel fetches on first paint. Under
an 8-way parallel burst on 2026-12-16, `/health` returned 500
(`sqlite3.ProgrammingError: SQLite objects created in a thread can only
be used in that same thread`) in 3 of 24 requests pre-fix, and 1 of 16
requests in a mixed first-paint burst. Fix: pass
`check_same_thread=False` (connections are never shared between
requests; WAL and `busy_timeout=5000` remain). Post-fix: 100/100
parallel burst requests returned 200. Regression test:
`tests/test_migrations_db.py::test_connection_is_usable_across_threads`.

## R. Risks

**R-01 — Single-authority discipline is load-bearing.** SQLite is the only
authoritative store by design; every future feature (including the M5
integration) must keep writes flowing through `repos.py`/registries. A
second store or second render identity would silently break idempotency,
checksum verification and tamper rejection. Guarded by tests
(`test_m3_regression.py` asserts the single-authority + paid-lane guards;
keep them green).

**R-02 — Rights/provenance are process guarantees, not content guarantees.**
All demonstrated material is locally generated with UNVERIFIED rights
(`tests/media_fixtures.py` fixtures; `assets/vs1/README.md`). The rights
taxonomy (`src/avp/creative/rights.py`) records claims with evidence rules
but cannot verify third-party content by itself. Any move toward real
published content needs a rights-verification step that does not yet exist.

**R-03 — Mock-lane determinism is a testing convenience, not product
behaviour.** Provider outputs used in demos/tests come from
`src/avp/providers/mock*.py` and `tests/media_fixtures.py`. Live lanes
(Gemini/Flow/Kokoro/hosted voice) remain declared-not-connected
(`src/avp/providers/registry.py`); nothing should infer production-quality
creative output from demo videos.

**R-04 — Test-suite statistics were measured against pinned versions.**
The 202/202 result was reproduced with the exact pins in
`requirements.txt` (fastapi 0.128.0, langgraph 1.2.24, …) on Python
3.12.16 / SQLite 3.53.1 / ffmpeg 7.1.5. Upgrades may change behaviour;
re-run the suite before bumping pins.

## V. Recorded claims NOT re-verified in this session

| Claim | Source | Why not re-verified |
|---|---|---|
| M2 report: 102/102 M1+M2 tests at M2 time | `docs/milestones/M2_REPORT.md` | Superseded by the cumulative M1–M4 suite, which was re-run (202/202). The historical run itself was not re-executed. |
| M3 report: 151/151 tests at M3 time; 13-step creative demo | `docs/milestones/M3_REPORT.md` | Same — covered by the 202/202 cumulative run; demo not separately re-run in this session. |
| M1 recovery demo (`scripts/demo_recovery.py`) passing | M1-era reports | Not executed in this session (suite covers the underlying mechanics). |
| Production-host facts in M0 assessments (2 vCPU/4 GB, Python 3.12.16, SQLite 3.53.1) | `docs/verification/ENVIRONMENT_ASSESSMENT.md` | Establishment sandbox independently matched Python/SQLite/ffmpeg versions (see VERIFICATION_REPORT V-02) but is not the original production host. |

## Cross-reference

- Verification commands and results: `docs/VERIFICATION_REPORT.md`.
- Inventory with checksums: `docs/source-record/SOURCE_INVENTORY.md`.
- Approved integration decision: `docs/decisions/DECISION_RECORD_YTP-D01.md`.
