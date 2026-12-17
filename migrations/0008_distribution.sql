-- Migration 0008: P4 distribution — platform-adapter publishing (M6).
-- Additive only: existing M1-M7 tables are never dropped or retyped; the
-- production workflow (jobs / renders / QA / approvals) is untouched.
-- Distribution is a SEPARATE lifecycle that consumes an exact approved
-- render through the P3 approval gate; a publishing failure never changes
-- production job state (the job stays APPROVAL_VERIFIED; the approved
-- state machine's PUBLISH rows remain reserved and are deliberately not
-- driven by P4, because they have no failure-safe backward transitions).
--
-- distribution_accounts  local record of external platform accounts (public
--                        identifiers only: channel id/title, OAuth state).
--                        OAuth tokens NEVER live here or anywhere in this
--                        database - they go to the local credential store
--                        (avp.distribution.credentials: OS keyring when
--                        available, chmod-600 file fallback otherwise).
-- distribution_jobs      one intended publication: bound to the EXACT
--                        render (id + identity + output sha256) and its
--                        ACTIVE approval. Binding columns are trigger-
--                        protected; lifecycle columns evolve forward.
--                        Status: READY -> CONFIRMED -> UPLOADING ->
--                        PROCESSING -> COMPLETED, plus FAILED / CANCELLED.
-- distribution_metadata_revisions  append-only metadata history per
--                        distribution; a COMPLETED publication with the
--                        same metadata hash blocks an exact duplicate,
--                        a new revision is a new intended publication.
-- distribution_upload_attempts  append-only attempt history (never
--                        overwritten): UPLOADING | INTERRUPTED |
--                        OUTCOME_UNKNOWN | COMPLETED | FAILED, with the
--                        resumable session URI and byte offsets needed to
--                        resume or reconcile without duplicating videos.
--                        Only one attempt may be in flight (UPLOADING or
--                        OUTCOME_UNKNOWN) per distribution.
--
-- Conventions unchanged (DATA_MODEL §1): prefixed opaque IDs, UTC ISO-8601
-- TEXT timestamps, enums as TEXT validated by the application, FKs ON.

CREATE TABLE distribution_accounts (
  account_id      TEXT PRIMARY KEY,
  platform        TEXT NOT NULL,
  label           TEXT NOT NULL,
  channel_id      TEXT,
  channel_title   TEXT,
  status          TEXT NOT NULL DEFAULT 'NOT_CONNECTED',
                  -- NOT_CONNECTED | CONNECTED | EXPIRED | REVOKED | REMOVED
  oauth_scope     TEXT,
  connected_at    TEXT,
  last_refresh_at TEXT,
  last_checked_at TEXT,
  note            TEXT,
  created_at      TEXT NOT NULL,
  updated_at      TEXT NOT NULL,
  UNIQUE (platform, label)
);

CREATE TABLE distribution_jobs (
  distribution_id     TEXT PRIMARY KEY,
  job_id              TEXT NOT NULL REFERENCES production_jobs(job_id),
  render_id           TEXT NOT NULL REFERENCES renders(render_id),
  render_identity     TEXT NOT NULL,
  output_sha256       TEXT NOT NULL,
  approval_id         TEXT NOT NULL REFERENCES render_approvals(approval_id),
  approval_verified_sha256 TEXT,   -- consumption-time verification evidence
  approval_verified_at     TEXT,
  platform            TEXT NOT NULL,
  account_id          TEXT REFERENCES distribution_accounts(account_id),
  metadata_revision   INTEGER NOT NULL DEFAULT 1,
  metadata_sha256     TEXT NOT NULL,
  privacy_status      TEXT,
  status              TEXT NOT NULL DEFAULT 'READY',
                      -- READY | CONFIRMED | UPLOADING | PROCESSING |
                      -- COMPLETED | FAILED | CANCELLED
  preflight_status    TEXT,        -- NOT_RUN | PASSED | BLOCKED | STALE
  preflight_json      TEXT,
  preflight_at        TEXT,
  confirmed_at        TEXT,
  confirmed_by        TEXT,
  upload_initiated_at TEXT,
  upload_initiated_by TEXT,
  video_id            TEXT,
  video_url           TEXT,
  upload_status       TEXT,        -- platform-reported ('UNVERIFIED' for manual records)
  processing_status   TEXT,        -- platform-reported processing lifecycle
  publication_source  TEXT,        -- ADAPTER | MANUAL
  failure_code        TEXT,        -- classified failure; retryability per avp.distribution.base
  failure_detail      TEXT,
  retry_count         INTEGER NOT NULL DEFAULT 0,
  created_by          TEXT NOT NULL,
  created_at          TEXT NOT NULL,
  updated_at          TEXT NOT NULL
);
CREATE INDEX idx_dist_jobs_job ON distribution_jobs(job_id, status);
CREATE INDEX idx_dist_jobs_render ON distribution_jobs(render_id, platform, status);
-- idempotency: one live distribution per (render, platform); completed and
-- cancelled ones are history and never block a corrected re-publication.
CREATE UNIQUE INDEX idx_dist_jobs_active ON distribution_jobs(render_id, platform)
  WHERE status IN ('READY', 'CONFIRMED', 'UPLOADING', 'PROCESSING');

CREATE TRIGGER distribution_jobs_binding_immutable BEFORE UPDATE ON distribution_jobs
WHEN OLD.render_id IS NOT NEW.render_id
  OR OLD.render_identity IS NOT NEW.render_identity
  OR OLD.output_sha256 IS NOT NEW.output_sha256
  OR OLD.approval_id IS NOT NEW.approval_id
  OR OLD.platform IS NOT NEW.platform
  OR OLD.created_at IS NOT NEW.created_at
BEGIN SELECT RAISE(ABORT, 'distribution binding is immutable; prepare a new distribution instead'); END;

CREATE TABLE distribution_metadata_revisions (
  distribution_id TEXT NOT NULL REFERENCES distribution_jobs(distribution_id),
  revision_no     INTEGER NOT NULL,
  metadata_json   TEXT NOT NULL,
  metadata_sha256 TEXT NOT NULL,
  validation_json TEXT,
  valid           INTEGER NOT NULL DEFAULT 1,
  created_by      TEXT NOT NULL,
  created_at      TEXT NOT NULL,
  PRIMARY KEY (distribution_id, revision_no)
);
CREATE TRIGGER metadata_revisions_no_update BEFORE UPDATE ON distribution_metadata_revisions
BEGIN SELECT RAISE(ABORT, 'metadata revisions are append-only history'); END;
CREATE TRIGGER metadata_revisions_no_delete BEFORE DELETE ON distribution_metadata_revisions
BEGIN SELECT RAISE(ABORT, 'metadata revisions are append-only history'); END;

CREATE TABLE distribution_upload_attempts (
  attempt_id           TEXT PRIMARY KEY,
  distribution_id      TEXT NOT NULL REFERENCES distribution_jobs(distribution_id),
  attempt_no           INTEGER NOT NULL,
  resumed_from_attempt TEXT,
  state                TEXT NOT NULL DEFAULT 'UPLOADING',
                       -- UPLOADING | INTERRUPTED | OUTCOME_UNKNOWN |
                       -- COMPLETED | FAILED
  session_uri          TEXT,    -- resumable-session URI (opaque platform URL)
  bytes_uploaded       INTEGER NOT NULL DEFAULT 0,
  total_bytes          INTEGER,
  video_id             TEXT,
  error_code           TEXT,
  error_detail         TEXT,
  initiated_by         TEXT NOT NULL,
  initiated_at         TEXT NOT NULL,
  finished_at          TEXT,
  UNIQUE (distribution_id, attempt_no)
);
CREATE INDEX idx_attempts_dist ON distribution_upload_attempts(distribution_id, attempt_no);
-- exactly one in-flight or unresolved attempt per distribution: retries must
-- reconcile an uncertain outcome before any second upload can start.
CREATE UNIQUE INDEX idx_attempts_inflight ON distribution_upload_attempts(distribution_id)
  WHERE state IN ('UPLOADING', 'OUTCOME_UNKNOWN');
CREATE TRIGGER attempts_no_delete BEFORE DELETE ON distribution_upload_attempts
BEGIN SELECT RAISE(ABORT, 'upload attempts are historical evidence; retry appends a new attempt'); END;
