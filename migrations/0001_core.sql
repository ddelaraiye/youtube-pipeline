-- Migration 0001: M1 core subset of DATA_MODEL (v1.0, owner-approved).
-- Implements DATA_MODEL §3.1-§3.7 (channels, profiles, jobs, scripts,
-- scenes, manifests), §3.17-§3.20 (workflow_executions, state_transitions,
-- checkpoints, events) and the M1 operation-key registry (DATA_MODEL §6
-- mechanics, generic form - see README "Implementation decisions").
-- Conventions (DATA_MODEL §1): prefixed opaque IDs, UTC ISO-8601 TEXT
-- timestamps, enums as TEXT validated by the application, foreign keys ON.
-- Schema note: production_profiles uses a composite PK (profile_id, version)
-- because profile changes create a NEW VERSION ROW (DATA_MODEL §3.2) while
-- jobs pin the exact version they used via a composite FK.

CREATE TABLE production_profiles (
  profile_id      TEXT NOT NULL,
  version         INTEGER NOT NULL,
  name            TEXT NOT NULL,
  -- approved column name kept; M1 stores JSON text (no YAML dependency in M1)
  definition_yaml TEXT NOT NULL,
  created_at      TEXT NOT NULL,
  PRIMARY KEY (profile_id, version)
);

CREATE TABLE channels (
  channel_id          TEXT PRIMARY KEY,
  name                TEXT NOT NULL,
  platform            TEXT NOT NULL,
  -- logical reference to a profile; single-column FK impractical against the
  -- composite-PK profiles table (documented in README implementation notes)
  default_profile_id  TEXT,
  youtube_channel_ref TEXT,
  status              TEXT NOT NULL DEFAULT 'ACTIVE',
  created_at          TEXT NOT NULL
);

CREATE TABLE production_jobs (
  job_id              TEXT PRIMARY KEY,
  channel_id          TEXT NOT NULL REFERENCES channels(channel_id),
  profile_id          TEXT NOT NULL,
  profile_version     INTEGER NOT NULL,
  title               TEXT NOT NULL,
  current_state       TEXT NOT NULL,
  current_stage       TEXT NOT NULL,
  idea_text           TEXT,
  youtube_video_id    TEXT,
  budget_cap_minor    INTEGER,
  budget_currency     TEXT NOT NULL DEFAULT 'USD',
  spent_estimate_minor INTEGER NOT NULL DEFAULT 0,
  created_at          TEXT NOT NULL,
  updated_at          TEXT NOT NULL,
  FOREIGN KEY (profile_id, profile_version)
    REFERENCES production_profiles(profile_id, version)
);
CREATE INDEX idx_jobs_channel ON production_jobs(channel_id, created_at);
CREATE INDEX idx_jobs_state ON production_jobs(current_state);

CREATE TABLE scripts (
  script_id    TEXT PRIMARY KEY,
  job_id       TEXT NOT NULL REFERENCES production_jobs(job_id),
  version      INTEGER NOT NULL,
  content_uri  TEXT NOT NULL,
  content_hash TEXT NOT NULL,
  change_note  TEXT,
  created_at   TEXT NOT NULL,
  UNIQUE (job_id, version)
);

CREATE TABLE scenes (
  scene_id         TEXT PRIMARY KEY,
  job_id           TEXT NOT NULL REFERENCES production_jobs(job_id),
  manifest_version INTEGER,
  sequence         INTEGER NOT NULL,
  description      TEXT NOT NULL,
  duration_seconds REAL,
  dialogue_json    TEXT,
  created_at       TEXT NOT NULL,
  updated_at       TEXT NOT NULL,
  UNIQUE (job_id, manifest_version, sequence)
);

CREATE TABLE manifests (
  manifest_id  TEXT PRIMARY KEY,
  job_id       TEXT NOT NULL REFERENCES production_jobs(job_id),
  version      INTEGER NOT NULL,
  content_uri  TEXT NOT NULL,
  content_hash TEXT NOT NULL,
  validated    INTEGER NOT NULL DEFAULT 0,
  created_at   TEXT NOT NULL,
  UNIQUE (job_id, version)
);

-- STATE_MACHINE §3: every accepted transition is recorded - no exceptions.
CREATE TABLE state_transitions (
  transition_id TEXT PRIMARY KEY,
  job_id        TEXT NOT NULL REFERENCES production_jobs(job_id),
  from_state    TEXT NOT NULL,
  to_state      TEXT NOT NULL,
  actor         TEXT NOT NULL,
  reason        TEXT,
  created_at    TEXT NOT NULL
);
CREATE INDEX idx_transitions_job ON state_transitions(job_id, created_at);

-- DATA_MODEL §3.19: stage-completion resume points (production state).
CREATE TABLE checkpoints (
  checkpoint_id    TEXT PRIMARY KEY,
  job_id           TEXT NOT NULL REFERENCES production_jobs(job_id),
  stage            TEXT NOT NULL,
  status           TEXT NOT NULL DEFAULT 'VALID',
  manifest_version INTEGER,
  payload_uri      TEXT,
  created_at       TEXT NOT NULL
);
CREATE INDEX idx_checkpoints_job ON checkpoints(job_id, created_at);

-- DATA_MODEL §3.20: append-only event log (ADR-006). Triggers below make
-- the append-only property structural, not conventional.
CREATE TABLE events (
  event_id             TEXT PRIMARY KEY,
  job_id               TEXT REFERENCES production_jobs(job_id),
  scene_id             TEXT,
  asset_id             TEXT,
  render_id            TEXT,
  workflow_execution_id TEXT,
  operation            TEXT NOT NULL,
  outcome              TEXT NOT NULL,
  detail_json          TEXT,
  created_at           TEXT NOT NULL
);
CREATE INDEX idx_events_job ON events(job_id, created_at);
CREATE INDEX idx_events_outcome ON events(outcome);

CREATE TRIGGER events_no_update BEFORE UPDATE ON events
BEGIN SELECT RAISE(ABORT, 'events is append-only (ADR-006)'); END;
CREATE TRIGGER events_no_delete BEFORE DELETE ON events
BEGIN SELECT RAISE(ABORT, 'events is append-only (ADR-006)'); END;
CREATE TRIGGER transitions_no_update BEFORE UPDATE ON state_transitions
BEGIN SELECT RAISE(ABORT, 'state_transitions is append-only'); END;
CREATE TRIGGER transitions_no_delete BEFORE DELETE ON state_transitions
BEGIN SELECT RAISE(ABORT, 'state_transitions is append-only'); END;

-- DATA_MODEL §3.17: workflow execution status is descriptive only - job
-- state changes only via the application layer (STATE_MACHINE §1).
CREATE TABLE workflow_executions (
  execution_id      TEXT PRIMARY KEY,
  job_id            TEXT NOT NULL REFERENCES production_jobs(job_id),
  workflow_name     TEXT NOT NULL,
  n8n_execution_id  TEXT,
  status            TEXT NOT NULL,
  started_at        TEXT NOT NULL,
  finished_at       TEXT,
  error_detail      TEXT
);
CREATE INDEX idx_wfexec_job ON workflow_executions(job_id, started_at);

-- M1 operation-key registry (DATA_MODEL §6 mechanics in generic form).
-- operation_key = job_id + stage + target_id + operation + attempt_intent.
CREATE TABLE operation_records (
  operation_key  TEXT PRIMARY KEY,
  job_id         TEXT NOT NULL REFERENCES production_jobs(job_id),
  stage          TEXT NOT NULL,
  operation      TEXT NOT NULL,
  target_id      TEXT,
  attempt_intent INTEGER NOT NULL DEFAULT 1,
  status         TEXT NOT NULL,
  result_json    TEXT,
  error_class    TEXT,
  error_detail   TEXT,
  created_at     TEXT NOT NULL,
  updated_at     TEXT NOT NULL
);
CREATE INDEX idx_oprec_job ON operation_records(job_id, updated_at);

-- Seed: MVP is exactly one channel (DATA_MODEL §3.1) and the approved
-- ACTION_CINEMATIC 720p v2 profile.
INSERT INTO production_profiles (profile_id, version, name, definition_yaml, created_at)
VALUES ('prof_action_cinematic', 2, 'ACTION_CINEMATIC',
        '{"name":"ACTION_CINEMATIC","aspect_ratio":"9:16","resolution":"720p","fps":30,"target_duration_seconds":60,"creative_profile":"ACTION_CINEMATIC"}',
        '2026-11-29T00:00:00Z');

INSERT INTO channels (channel_id, name, platform, default_profile_id, status, created_at)
VALUES ('chan_default', 'Default Channel', 'youtube', 'prof_action_cinematic', 'ACTIVE', '2026-11-29T00:00:00Z');
