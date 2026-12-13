-- Migration 0002: asset registry - DATA_MODEL §3.9 (assets) and §3.10
-- (asset_dependencies). Originals are preserved; replacements supersede via
-- superseded_by, never overwrite (DATA_MODEL §9, blueprint §10.3).

CREATE TABLE assets (
  asset_id             TEXT PRIMARY KEY,
  job_id               TEXT REFERENCES production_jobs(job_id),
  asset_type           TEXT NOT NULL,
  storage_uri          TEXT NOT NULL,
  file_name            TEXT NOT NULL,
  mime_type            TEXT,
  file_size            INTEGER,
  sha256               TEXT NOT NULL,
  source_type          TEXT NOT NULL,
  provider_id          TEXT,
  provider_job_id      TEXT,
  model_id             TEXT,
  generation_prompt    TEXT,
  input_fingerprint    TEXT,
  character_version_id TEXT,
  scene_id             TEXT,
  script_version_id    TEXT,
  duration_seconds     REAL,
  width                INTEGER,
  height               INTEGER,
  frame_rate           REAL,
  audio_sample_rate    INTEGER,
  license_metadata     TEXT,
  approval_status      TEXT NOT NULL,
  superseded_by        TEXT REFERENCES assets(asset_id),
  created_at           TEXT NOT NULL
);
CREATE INDEX idx_assets_job_type ON assets(job_id, asset_type);
CREATE INDEX idx_assets_fp ON assets(input_fingerprint);

-- DATA_MODEL §3.10: populated at generation/import time, read-only after.
CREATE TABLE asset_dependencies (
  dependency_id             TEXT PRIMARY KEY,
  asset_id                  TEXT NOT NULL REFERENCES assets(asset_id),
  depends_on_asset_id       TEXT REFERENCES assets(asset_id),
  depends_on_kind           TEXT NOT NULL,
  depends_on_ref            TEXT,
  input_fingerprint_component TEXT,
  created_at                TEXT NOT NULL
);
CREATE INDEX idx_dep_asset ON asset_dependencies(asset_id);
CREATE INDEX idx_dep_target ON asset_dependencies(depends_on_asset_id, depends_on_kind, depends_on_ref);
