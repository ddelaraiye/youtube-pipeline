# VERIFICATION_REPORT.md

Checks executed during repository establishment on **2026-12-14**, in the
establishment sandbox (Linux; Python 3.12.16; SQLite 3.53.1; ffmpeg/ffprobe
7.1.5-0+deb13u1; 2 vCPU-class environment). Each result states whether it
reproduces a previously recorded claim or is a new finding.

## Results table (directive §8)

| Check | Result | Evidence |
|---|---|---|
| Dependency installation | **PASS** — all pinned requirements installed from PyPI (fastapi 0.128.0, uvicorn 0.44.0, pydantic 2.12.5, pydantic-settings 2.13.1, langgraph 1.2.24, langgraph-checkpoint-sqlite 3.1.3, python-multipart 0.0.24, pytest 9.0.2, httpx 0.28.1). This resolves the previous handoff's blocker ("LangGraph dependencies were unavailable and the package index could not be reached"). | V-01 |
| Application startup | **PASS (import/bootstrap level)** — `avp.bootstrap.initialize` runs inside the test suite and the VS1 demo (exit 0); uvicorn app factory imports 107 routes per M4_REPORT. A live `uvicorn` port-bind check was not separately performed in this session. | V-06 |
| Database migrations | **PASS** — migrations 0001–0006 applied by the transactional runner during suite/demo runs; `test_migrations_db.py` green. | V-03 |
| M4 tests | **PASS — 202 passed, 1 deprecation warning (starlette BlockingPortal), 50.09 s** (59 M1 + 43 M2 + 49 M3 + 51 M4), after installing `pillow 11.3.0` (defect A-01: missing from requirements). | V-03 |
| M4 VS1 reproduction | **PASS** — `python scripts/demo_vs1_render.py` exit 0; fresh master render H.264 1280×720@12fps, AAC, 60.0 s, 371,137 bytes (structurally identical; SHA-256 differs — A-05); preview video + frame byte-identical to the recorded evidence. | V-04, V-05 |
| M5 tests | **NOT RUN — source not recoverable** (A-03). Recorded claims (71/71 across 7 modules, non-single-process) preserved as claims only. | V-09 |
| M5 demo | **NOT RUN — source not recoverable** (A-03). Recorded claim 20/20 steps preserved as claims only. | V-09 |

## V-item details

**V-01 — Environment and installation.** `python3 -m venv` + `pip install
-r requirements.txt` from the M4 tree; PyPI reachable; every pin resolved
exactly (no version drift needed). Transitive stack included
langchain-core 1.9.4, aiosqlite 0.22.1, sqlite-vec 0.1.9. Pillow then
installed manually as `pillow>=11,<12` → 11.3.0 (A-01).

**V-02 — Toolchain match with recorded evidence.** ffmpeg/ffprobe 7.1.5
matches the version recorded in `M4_REPORT.md` §4; Python 3.12.16 and
SQLite 3.53.1 match `requirements.txt` comments and
`ENVIRONMENT_ASSESSMENT.md` figures. The M4 suite therefore ran on the
same toolchain family it was built against.

**V-03 — Test suite.** Command: `python -m pytest tests/ -v --tb=short`
from the repository root with the package installed editable. First run
failed collection on five modules (A-01); after installing Pillow:
`202 passed, 1 warning in 50.09s`. Full log retained at
establishment time (`work/pytest_full.log` in the establishment sandbox;
summary figures quoted here). No test was modified, skipped or weakened;
no application file was changed during establishment.

**V-04 — VS1 demo reproduction.** Command: `python
scripts/demo_vs1_render.py` (exit 0). Original evidence checksums (recorded
2026-11-30 set): `VS1_animatic_render.mp4` 371,137 B
`b3036397160522deb9f130489a768925159c38d7d0055b0128473d7ed7483296`;
`VS1_preview_320p.mp4` `1e307d77…527bf31`; `VS1_preview_frame.png`
`e39e9db6…4527bf31`; `VS1_demo_report.json`
`a25f230c…d26e65d7060d`. Fresh run (2026-12-14): master render
`1152d8b7622aad938c75305de1229b40659dfba9546237a7fbd30fa46f5d147d`
(371,137 B); previews byte-identical to the originals; demo report differs
by design (fresh random ids/timestamps/paths). ffprobe verification of
both master files: H.264, 1280×720, 12/1 fps; AAC 48 kHz stereo; 60.0 s.

**V-05 — Independent media inspection of the ORIGINAL archived MP4**
(prior-handoff claim re-verified): ffprobe confirms the reported media
properties (codec/geometry/fps/duration/size) and the demo report's
sha256 prefix `b3036397160522de` matches the archived file.

**V-06 — Startup scope.** Bootstrap + service import are exercised by the
suite (TestClient) and the demo (initialize). A dedicated long-running
`uvicorn` bind was not separately performed; recorded here as scope, not
as failure.

**V-07 — Handoff package search (negative result).** `DECISION_RECORD_YTP-D01.md`,
`PROJECT_HANDOFF.md`, `TECHNICAL_AUDIT.md` (the previously prepared
package) and the M5 implementation were searched for across the archive by
filename and full text; not found. Consequence: fresh, provenance-flagged
documents were authored (`docs/decisions/`, `docs/PROJECT_HANDOFF.md`,
`docs/TECHNICAL_AUDIT.md`, `docs/source-record/M5_RECOVERY_NOTICE.md`) —
contents written from verifiable evidence, not invented copies of the
missing originals.

**V-08 — Push channel limitation.** The sandbox has no git CLI credentials
(no `gh`, no SSH keys, no token env vars); GitHub writes are performed
through the GitHub API integration, whose file-write tools carry text
content only. Binary evidence (MP4/PNG) and the full content volume
(~1.24 MB) are pushed in staged commits; binaries themselves cannot cross
this channel and are documented with checksums in `assets/vs1/README.md`
(A-04). Commit history is therefore established via staged API commits
with establishment dates — no historical dates are fabricated (see
SOURCE_INVENTORY §E).

**V-09 — M5 non-runs.** Both M5 rows are non-runs by absence of source
(A-03), recorded so the gap stays visible until recovery.

## What was deliberately NOT done

- No application behaviour was changed to make tests pass (A-01 fixed in
  the environment only; repo manifests untouched for a follow-up task).
- No architecture redesign, no M5→M4 integration, no M6 work, no paid
  services, no deployments, no publishing.
- No fabricated Git history (UUID-named workspace snapshots inspected and
  deliberately not reused — SOURCE_INVENTORY §E).
