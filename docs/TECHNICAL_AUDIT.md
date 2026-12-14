# TECHNICAL_AUDIT.md

Written during repository establishment (2026-12-14). Findings are separated
into (A) defects/limitations verified in this session, (R) risks, and (V)
claims recorded by earlier reports that were **not** re-verified here. Each
finding names the exact files involved. The directive's previously prepared
`TECHNICAL_AUDIT.md` was not accessible (V-07); this document is fresh and
does not inherit its contents.

## A. Verified findings (this session, 2026-12-14)

**A-01 — `requirements.txt` / `pyproject.toml` omit `pillow` (defect).**
`tests/media_fixtures.py` line 15 does `from PIL import Image, ImageDraw`;
`tests/m4_helpers.py` imports `media_fixtures`; consequently five M4 test
modules fail collection (`test_audio_subtitles_m4.py`, `test_m4_api.py`,
`test_media_inspection.py`, `test_render_engine.py`,
`test_timeline_m4.py`) with `ModuleNotFoundError: No module named 'PIL'`
when following `requirements.txt` alone. Verified: installing
`pillow 11.3.0` into the environment (not committed — no repo file was
changed) made the full 202-test suite pass. M4_REPORT §6 execution steps
are therefore incomplete as written. Recommendation: add `pillow` to
`requirements.txt` + `pyproject.toml` dev/test extras via an approved
follow-up task (repository establishment did not modify application files).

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
| M5: 20/20 demo steps; 71/71 tests | Establishment directive §3 (previous handoff) | Source not recoverable (A-03); numbers preserved as claims only. |
| Production-host facts in M0 assessments (2 vCPU/4 GB, Python 3.12.16, SQLite 3.53.1) | `docs/verification/ENVIRONMENT_ASSESSMENT.md` | Establishment sandbox independently matched Python/SQLite/ffmpeg versions (see VERIFICATION_REPORT V-02) but is not the original production host. |

## Cross-reference

- Verification commands and results: `docs/VERIFICATION_REPORT.md`.
- Inventory with checksums: `docs/source-record/SOURCE_INVENTORY.md`.
- Approved integration decision: `docs/decisions/DECISION_RECORD_YTP-D01.md`.
