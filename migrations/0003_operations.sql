-- Migration 0003: operations and cost/allowance - DATA_MODEL §3.11
-- (generation_jobs), §3.12 (usage_records + v_job_cost view), and the
-- v2.2 allowance_ledger (ZERO_COST_IMPLEMENTATION_PLAN §4 design extension
-- to DATA_MODEL §9). Generation providers are NOT implemented in M1; the
-- tables exist so M3 adapters attach to the approved schema unchanged.

CREATE TABLE generation_jobs (
  generation_job_id  TEXT PRIMARY KEY,
  job_id             TEXT NOT NULL REFERENCES production_jobs(job_id),
  asset_id           TEXT REFERENCES assets(asset_id),
  scene_id           TEXT,
  character_version_id TEXT,
  voice_profile_id   TEXT,
  script_line_ids    TEXT,
  provider_id        TEXT NOT NULL,
  model_id           TEXT,
  operation          TEXT NOT NULL,
  request_payload_uri TEXT,
  status             TEXT NOT NULL,
  provider_job_ref   TEXT,
  error_class        TEXT,
  error_detail       TEXT,
  attempt            INTEGER NOT NULL DEFAULT 1,
  operation_key      TEXT NOT NULL UNIQUE,
  started_at         TEXT,
  finished_at        TEXT
);
CREATE INDEX idx_gjobs_job ON generation_jobs(job_id, status);

CREATE TABLE usage_records (
  usage_id             TEXT PRIMARY KEY,
  job_id               TEXT NOT NULL REFERENCES production_jobs(job_id),
  generation_job_id    TEXT REFERENCES generation_jobs(generation_job_id),
  asset_id             TEXT REFERENCES assets(asset_id),
  provider_id          TEXT NOT NULL,
  model_id             TEXT,
  operation            TEXT NOT NULL,
  units                REAL,
  unit_type            TEXT,
  estimated_cost_minor INTEGER,
  currency             TEXT DEFAULT 'USD',
  is_paid              INTEGER NOT NULL DEFAULT 0,
  provider_request_ref TEXT,
  created_at           TEXT NOT NULL
);
CREATE INDEX idx_usage_job ON usage_records(job_id, created_at);

-- Per-job cost rollup (DATA_MODEL §3.12).
CREATE VIEW v_job_cost AS
SELECT job_id, SUM(estimated_cost_minor) AS spent_estimate_minor, currency
FROM usage_records GROUP BY job_id, currency;

-- v2.2 allowance ledger (ZERO_COST_IMPLEMENTATION_PLAN §4).
-- allowance_class: PERMANENT_FREE | RECURRING_ALLOWANCE | INTRODUCTORY | TRIAL | PAID
-- window_type:     DAY | WEEK | MONTH | ONE_TIME
-- units_type:      flow_credits | gpu_hours | neurons | api_requests | usd_cents
CREATE TABLE allowance_ledger (
  id               TEXT PRIMARY KEY,
  provider_id      TEXT NOT NULL,
  allowance_class  TEXT NOT NULL,
  window_type      TEXT NOT NULL,
  window_start     TEXT NOT NULL,
  window_end       TEXT,
  units_granted    REAL NOT NULL,
  units_type       TEXT NOT NULL,
  units_used       REAL NOT NULL DEFAULT 0,
  source_usage_ids TEXT,
  balance_snapshot TEXT,
  recorded_at      TEXT NOT NULL
);
CREATE INDEX idx_ledger_provider ON allowance_ledger(provider_id, window_start);
