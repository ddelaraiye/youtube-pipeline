-- Migration 0007: P3 M5 QA, editorial review, revision and render-bound
-- approval (M5_RECOVERY_NOTICE.md §5 capability map, adapted to canonical
-- M4 contracts). Additive only: existing M1-M6 tables are never dropped or
-- retyped; the recovered M5 host schema (15-table app/ layout) is NOT
-- adopted. Events/idempotency stay in the M1 tables; renders stay in the
-- M4 renders table - QA binds to render_id + render_identity + output
-- checksum, it never creates a second render identity.
--
-- qa_policies         versioned QA policy (thresholds per check catalog).
--                     Catalog semantics live in avp.qa.checks; the policy
--                     row pins which thresholds a report ran under.
-- qa_reports          IMMUTABLE report snapshots bound to one COMPLETED
--                     render (identity + output sha256 + policy version).
--                     Trigger-enforced append-only, like events.
-- qa_findings         per-check findings with forward-only resolution
--                     (OPEN -> ACKNOWLEDGED -> RESOLVED, or WAIVED with a
--                     recorded justification for non-blocking severities).
--                     Resolution is enforced in avp.qa.engine and audited
--                     through the M1 event log.
-- editorial_reviews   IMMUTABLE human review records bound to the exact
--                     render + checksum; decision may be APPROVE,
--                     REQUEST_REVISION or NULL (observation only).
-- revision_requests   revision lifecycle linking review/finding feedback to
--                     NEW M4 asset/manifest/timeline versions and a distinct
--                     resulting render. Original renders are never touched.
-- render_approvals    render-bound approval evidence: render id + identity +
--                     output checksum + manifest/timeline pins + QA report
--                     and review references + outstanding-findings snapshot.
--                     Evidence columns are trigger-protected; lifecycle
--                     columns (status/verification/invalidation) evolve
--                     forward only. A new completed render invalidates the
--                     previous ACTIVE approval (hook in RenderRegistry).
--
-- Conventions unchanged (DATA_MODEL §1): prefixed opaque IDs, UTC ISO-8601
-- TEXT timestamps, enums as TEXT validated by the application, FKs ON.

CREATE TABLE qa_policies (
  policy_id            TEXT NOT NULL,
  version              INTEGER NOT NULL,
  name                 TEXT NOT NULL,
  description          TEXT,
  min_duration_seconds REAL,
  max_duration_seconds REAL,
  thresholds_json      TEXT NOT NULL,   -- per-check thresholds (avp.qa.checks)
  created_at           TEXT NOT NULL,
  PRIMARY KEY (policy_id, version)
);

INSERT INTO qa_policies (policy_id, version, name, description,
                         min_duration_seconds, max_duration_seconds,
                         thresholds_json, created_at)
VALUES ('policy_default', 1, 'Default personal-studio QA policy',
        'Standard technical checks for locally rendered productions; '
        || 'duration limits and audio safeguards match the M4 render engine defaults.',
        1.0, 3600.0,
        '{"duration_tolerance_seconds": 0.6, "silent_threshold_db": -55.0,'
        || ' "clip_threshold_db": -0.3, "allowed_video_codecs": ["h264"],'
        || ' "allowed_audio_codecs": ["aac"], "allowed_containers": ["mp4", "mov", "mpegts"]}',
        '2026-12-17T00:00:00Z');

CREATE TABLE qa_reports (
  report_id       TEXT PRIMARY KEY,
  job_id          TEXT NOT NULL REFERENCES production_jobs(job_id),
  render_id       TEXT NOT NULL REFERENCES renders(render_id),
  render_identity TEXT NOT NULL,
  output_sha256   TEXT NOT NULL,
  policy_id       TEXT NOT NULL,
  policy_version  INTEGER NOT NULL,
  overall_status  TEXT NOT NULL,   -- PASSED | PASSED_WITH_WARNINGS | FAILED
  checks_json     TEXT NOT NULL,   -- immutable snapshot: every check + outcome + measurement
  disclosure_json TEXT,            -- M0 v2.2: per-scene AI-content disclosure assessment
  provenance_json TEXT,            -- M0 v2.2: provenance / watermark evidence (independent of disclosure)
  allowance_json  TEXT,            -- M0 v2.2: allowance report from the M1 ledger
  report_sha256   TEXT NOT NULL,   -- canonical hash of the report document
  passed_count    INTEGER NOT NULL DEFAULT 0,
  warning_count   INTEGER NOT NULL DEFAULT 0,
  failed_count    INTEGER NOT NULL DEFAULT 0,
  unassessed_count INTEGER NOT NULL DEFAULT 0,
  created_by      TEXT NOT NULL,
  created_at      TEXT NOT NULL
);
CREATE INDEX idx_qa_reports_render ON qa_reports(render_id, created_at);
CREATE INDEX idx_qa_reports_job ON qa_reports(job_id, created_at);

CREATE TRIGGER qa_reports_no_update BEFORE UPDATE ON qa_reports
BEGIN SELECT RAISE(ABORT, 'qa_reports is append-only evidence; re-run QA to record a new report'); END;
CREATE TRIGGER qa_reports_no_delete BEFORE DELETE ON qa_reports
BEGIN SELECT RAISE(ABORT, 'qa_reports is append-only evidence'); END;

CREATE TABLE qa_findings (
  finding_id      TEXT PRIMARY KEY,
  report_id       TEXT NOT NULL REFERENCES qa_reports(report_id),
  job_id          TEXT NOT NULL REFERENCES production_jobs(job_id),
  render_id       TEXT NOT NULL REFERENCES renders(render_id),
  render_identity TEXT NOT NULL,
  output_sha256   TEXT NOT NULL,
  check_id        TEXT NOT NULL,
  category        TEXT NOT NULL,   -- FILE|VIDEO|AUDIO|SUBTITLE|PRODUCTION|DISCLOSURE|PROVENANCE|ALLOWANCE
  severity        TEXT NOT NULL,   -- BLOCKER | WARNING | INFO
  status          TEXT NOT NULL DEFAULT 'OPEN',  -- OPEN|ACKNOWLEDGED|RESOLVED|WAIVED (forward-only)
  title           TEXT NOT NULL,
  message         TEXT NOT NULL,
  evidence_json   TEXT,            -- measurements / references backing the finding
  resolution_note TEXT,
  resolved_by     TEXT,
  resolved_at     TEXT,
  created_at      TEXT NOT NULL
);
CREATE INDEX idx_qa_findings_render ON qa_findings(render_id, status);
CREATE INDEX idx_qa_findings_job ON qa_findings(job_id, status);
CREATE INDEX idx_qa_findings_report ON qa_findings(report_id);

CREATE TABLE editorial_reviews (
  review_id        TEXT PRIMARY KEY,
  job_id           TEXT NOT NULL REFERENCES production_jobs(job_id),
  render_id        TEXT NOT NULL REFERENCES renders(render_id),
  render_identity  TEXT NOT NULL,
  output_sha256    TEXT NOT NULL,
  qa_report_id     TEXT REFERENCES qa_reports(report_id),
  reviewer         TEXT NOT NULL,
  decision         TEXT,           -- APPROVE | REQUEST_REVISION | NULL (observation only)
  notes            TEXT,
  observations_json TEXT,          -- per-aspect editorial evaluation (§13 human review aspects)
  created_at       TEXT NOT NULL
);
CREATE INDEX idx_reviews_render ON editorial_reviews(render_id, created_at);
CREATE INDEX idx_reviews_job ON editorial_reviews(job_id, created_at);

CREATE TRIGGER reviews_no_update BEFORE UPDATE ON editorial_reviews
BEGIN SELECT RAISE(ABORT, 'editorial_reviews is append-only history'); END;
CREATE TRIGGER reviews_no_delete BEFORE DELETE ON editorial_reviews
BEGIN SELECT RAISE(ABORT, 'editorial_reviews is append-only history'); END;

CREATE TABLE revision_requests (
  revision_id          TEXT PRIMARY KEY,
  job_id               TEXT NOT NULL REFERENCES production_jobs(job_id),
  source_render_id     TEXT REFERENCES renders(render_id),
  source_render_identity TEXT,
  source_output_sha256 TEXT,
  origin               TEXT NOT NULL,   -- QA_REPORT | EDITORIAL_REVIEW | OPERATOR
  origin_id            TEXT,            -- review_id / report_id, where applicable
  finding_ids_json     TEXT,
  title                TEXT NOT NULL,
  description          TEXT NOT NULL,
  status               TEXT NOT NULL DEFAULT 'OPEN',  -- OPEN|IN_PROGRESS|COMPLETED|CANCELLED (forward-only)
  target_scope         TEXT,            -- ASSET_PRODUCTION | RENDERING (set when started)
  new_asset_ids_json   TEXT,
  new_manifest_id      TEXT,
  new_timeline_id      TEXT,
  resulting_render_id  TEXT REFERENCES renders(render_id),
  resulting_render_identity TEXT,
  resulting_output_sha256   TEXT,
  created_by           TEXT NOT NULL,
  created_at           TEXT NOT NULL,
  completed_at         TEXT,
  cancelled_reason     TEXT
);
CREATE INDEX idx_revisions_job ON revision_requests(job_id, status);
CREATE INDEX idx_revisions_source ON revision_requests(source_render_id, status);

CREATE TABLE render_approvals (
  approval_id        TEXT PRIMARY KEY,
  job_id             TEXT NOT NULL REFERENCES production_jobs(job_id),
  render_id          TEXT NOT NULL REFERENCES renders(render_id),
  render_identity    TEXT NOT NULL,
  output_sha256      TEXT NOT NULL,
  manifest_id        TEXT NOT NULL,
  manifest_version   INTEGER NOT NULL,
  timeline_id        TEXT NOT NULL,
  timeline_version   INTEGER NOT NULL,
  qa_report_id       TEXT REFERENCES qa_reports(report_id),
  review_id          TEXT REFERENCES editorial_reviews(review_id),
  outstanding_findings_json TEXT,     -- snapshot of outstanding findings at approval time
  decision           TEXT NOT NULL DEFAULT 'APPROVED',
  approver           TEXT NOT NULL,
  approval_note      TEXT,
  status             TEXT NOT NULL DEFAULT 'ACTIVE',  -- ACTIVE | INVALIDATED
  invalidated_at     TEXT,
  invalidated_reason TEXT,
  verified_at        TEXT,             -- consumption-time checksum verification
  verified_sha256    TEXT,
  created_at         TEXT NOT NULL
);
CREATE INDEX idx_approvals_job ON render_approvals(job_id, status);
CREATE INDEX idx_approvals_render ON render_approvals(render_id, status);

-- Approval evidence (which render, which bytes, who decided, when) is
-- immutable; only the lifecycle columns may move forward.
CREATE TRIGGER approvals_evidence_immutable BEFORE UPDATE ON render_approvals
WHEN OLD.render_id IS NOT NEW.render_id
  OR OLD.render_identity IS NOT NEW.render_identity
  OR OLD.output_sha256 IS NOT NEW.output_sha256
  OR OLD.manifest_id IS NOT NEW.manifest_id
  OR OLD.manifest_version IS NOT NEW.manifest_version
  OR OLD.timeline_id IS NOT NEW.timeline_id
  OR OLD.timeline_version IS NOT NEW.timeline_version
  OR OLD.decision IS NOT NEW.decision
  OR OLD.approver IS NOT NEW.approver
  OR OLD.created_at IS NOT NEW.created_at
BEGIN SELECT RAISE(ABORT, 'approval evidence is immutable; approve the new render explicitly instead'); END;
CREATE TRIGGER approvals_no_delete BEFORE DELETE ON render_approvals
BEGIN SELECT RAISE(ABORT, 'render_approvals is append-only evidence'); END;
