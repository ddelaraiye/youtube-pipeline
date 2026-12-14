# M5 SOURCE RECOVERY AND COMPATIBILITY NOTICE

**Status: Source recovered; integration not started.**

The M5 implementation archive has been located in the user's Library. It is
not yet part of this repository and has **not** been integrated into M4.

## 1. Recovered source

Archive chain in the Library:

`UNPACK.zip` → `UNPACK/Youtube-Pipeline.zip` →
`Youtube-Pipeline/M5_video_platform_source.zip`

- Recovered archive: `M5_video_platform_source.zip`
- SHA-256: `177aebb54321019cb2ec4dc67771f99af9b2cc47c177ae94f4d6a415a093e4e1`
- ZIP entries: 74
- Uncompressed contents: 331,962 bytes
- Contents: `app/` source, migrations 001/002, seven test modules,
  VS-1 demo and artifacts, API/architecture/decision docs, README and
  implementation report.
- Archive member timestamp: 2026-12-06 11:57:12.

The archive was found inside the Library's nested `UNPACK.zip` container,
outside the eight `ai-video-production-*.zip` project archives examined
during repository establishment. The earlier negative search was accurate
for those eight archives, but incomplete for the wider Library.

## 2. What the recovered implementation actually is

The recovered `REPORT.md` explicitly states that the M5 execution
environment did not contain the M1–M4 source tree. The implementer therefore
reconstructed a minimal host baseline so M5 could run against real media
files. It does **not** claim that this reconstructed host is the canonical
M1–M4 implementation.

M5 capabilities present in the archive:

- Automated media QA, policy profiles, immutable reports and findings.
- Human editorial reviews and immutable review history.
- Revision records linking review feedback to replacement renders.
- Render-bound approvals, automatic invalidation, consumption-time
  checksum verification and tamper rejection.
- Notion projection through a mock-backed, outage-tolerant adapter.

The archive also contains a demo-grade actor/role header model and a Notion
HTTP stub. Human editorial judgement in the demo is scripted operator input,
not automated quality judgement. M6 publishing is not implemented.

## 3. Independent reproduction

Environment used: Python 3.13.5, pytest 9.0.2, FFmpeg/ffprobe 7.1.5.

- **VS-1 demo:** independently executed; transcript reports 20/20 steps
  passed. It exercised real local renders, QA measurements, review/revision,
  approval invalidation, exact-render binding, checksum verification and
  tamper rejection. Notion remained mock-backed.
- **Tests:** all seven modules passed in module-wise runs, totalling 71/71:
  API 12, approval binding 16, Notion mock 4, QA engine 12,
  M1–M4 regression 9, reviews/revisions 8, subtitles 10.
- **Single-process suite:** attempts to run all 71 tests in one process did
  not complete within the available 90–300 second execution windows.
  No assertion failure was reported before timeout. Therefore this record
  claims module-wise reproduction, not a completed one-process full-suite
  run.

The original demo artifacts were preserved before re-execution. The fresh
demo output was generated in the inspection workspace and has not been
committed to this repository.

## 4. M4 compatibility finding — do not merge the reconstructed host

The M5 archive's migration set creates a 15-table reconstructed host.
Canonical M4 migrations 0001–0006 create 31 tables. Only four table names
overlap — `assets`, `events`, `manifests`, and `renders` — and all
four have different column contracts.

Examples:

- M5 render records use `id`, `file_path`, `checksum`, `duration_s`;
  M4 uses `render_id`, registered output assets, `output_sha256`,
  `output_duration_seconds`, `timeline_id` and `render_identity`.
- M5 manifests use `id`, `content_json` and `fingerprint`;
  M4 uses `manifest_id`, `content_uri`, `content_hash` and
  `validated`.
- M5 assets use `id`, `file_path`, `checksum` and `rights_state`;
  M4 uses `asset_id`, `storage_uri`, `sha256`, provenance fields and
  the canonical asset lifecycle.
- M5 events use `event_type`, `entity_id` and `payload_json`;
  M4 uses `operation`, `job_id`, `detail_json` and its established
  event contract.

Consequently, M5's `001_m1m4_core.sql`, reconstructed host repositories,
and local render engine must not be copied into M4. M5's QA, review,
revision and approval services are reference implementations. They must
be adapted to M4's existing `RenderRegistry`, `AssetsRepo`, jobs,
manifests, storage and event contracts. Any new schema must be an additive
M4 migration, designed against the canonical M4 tables.

## 5. Current decision and next work

YTP-D01 remains in force: M4 is the only canonical application; M5
contributes capabilities, not a second host or database. M6 remains out of
scope.

The source-recovery prerequisite is now satisfied. The next engineering
task is a capability-by-capability M5→M4 integration map and test plan.
No M5 code, migration, runtime dependency or API has been merged into M4
during this recovery pass.
