-- Migration 0006: M4 Media Engineering & Rendering (M4 directive §4-§10).
-- Additive only: existing M1-M3 tables/columns are never dropped or retyped.
--
-- render_timelines   versioned timeline documents (immutable rows; the JSON
--                    document lives in the M1 StorageBackend like scripts and
--                    manifests). A timeline is generated from a VALIDATED
--                    manifest version - the manifest stays immutable.
-- renders            render registry (§8): unique render id, manifest/timeline
--                    version pinning, exact settings, ffmpeg version, input
--                    fingerprint (asset ids + checksums), render identity
--                    (deterministic hash - a changed asset, timeline or
--                    setting produces a NEW identity/row), output asset
--                    reference (registered through the M1 asset registry -
--                    no second media store), output checksum/geometry,
--                    exact argv, status, error info, attempt counter.
-- render_previews    preview outputs (§10): low-res preview video or
--                    representative frame, linked to the exact source render.
-- subtitle_tracks    subtitle pipeline records (§6): SUBTITLE assets with
--                    format, TIMING SOURCE and timing verification - a track
--                    without a measured/imported timing source can never be
--                    flagged timing_verified.
--
-- Conventions unchanged (DATA_MODEL §1): prefixed opaque IDs, UTC ISO-8601
-- TEXT timestamps, enums as TEXT validated by the application, FKs ON.

CREATE TABLE render_timelines (
  timeline_id       TEXT PRIMARY KEY,
  job_id            TEXT NOT NULL REFERENCES production_jobs(job_id),
  manifest_id       TEXT NOT NULL REFERENCES manifests(manifest_id),
  manifest_version  INTEGER NOT NULL,
  version           INTEGER NOT NULL,
  content_uri       TEXT NOT NULL,
  content_hash      TEXT NOT NULL,
  validated         INTEGER NOT NULL DEFAULT 0,
  created_at        TEXT NOT NULL,
  UNIQUE (job_id, version)
);

CREATE TABLE renders (
  render_id               TEXT PRIMARY KEY,
  job_id                  TEXT NOT NULL REFERENCES production_jobs(job_id),
  manifest_id             TEXT NOT NULL REFERENCES manifests(manifest_id),
  manifest_version        INTEGER NOT NULL,
  timeline_id             TEXT NOT NULL REFERENCES render_timelines(timeline_id),
  timeline_version        INTEGER NOT NULL,
  settings_json           TEXT NOT NULL,
  settings_hash           TEXT NOT NULL,
  inputs_hash             TEXT NOT NULL,
  -- deterministic identity: hash(timeline hash + asset checksums + settings
  -- hash + ffmpeg version). Same identity + COMPLETED => idempotent reuse.
  render_identity         TEXT NOT NULL UNIQUE,
  ffmpeg_version          TEXT NOT NULL,
  status                  TEXT NOT NULL DEFAULT 'PENDING',
  attempt                 INTEGER NOT NULL DEFAULT 0,
  operation_key           TEXT UNIQUE,
  output_asset_id         TEXT REFERENCES assets(asset_id),
  output_sha256           TEXT,
  output_file_size        INTEGER,
  output_duration_seconds REAL,
  output_width            INTEGER,
  output_height           INTEGER,
  output_frame_rate       REAL,
  command_json            TEXT,
  error_class             TEXT,
  error_detail            TEXT,
  started_at              TEXT,
  finished_at             TEXT,
  created_at              TEXT NOT NULL
);
CREATE INDEX idx_renders_job ON renders(job_id, status);
CREATE INDEX idx_renders_timeline ON renders(timeline_id, timeline_version);

CREATE TABLE render_previews (
  preview_id    TEXT PRIMARY KEY,
  render_id     TEXT NOT NULL REFERENCES renders(render_id),
  kind          TEXT NOT NULL,          -- PREVIEW_VIDEO | FRAME
  asset_id      TEXT NOT NULL REFERENCES assets(asset_id),
  settings_json TEXT,
  created_at    TEXT NOT NULL
);
CREATE INDEX idx_previews_render ON render_previews(render_id, kind);

CREATE TABLE subtitle_tracks (
  subtitle_id     TEXT PRIMARY KEY,
  job_id          TEXT NOT NULL REFERENCES production_jobs(job_id),
  asset_id        TEXT NOT NULL REFERENCES assets(asset_id),
  format          TEXT NOT NULL,        -- srt | vtt
  timing_source   TEXT NOT NULL,        -- transcription | alignment | manual_imported | muxed
  timing_verified INTEGER NOT NULL DEFAULT 0,
  language        TEXT,
  timing_json     TEXT,                 -- measured-timing metadata (evidence)
  created_at      TEXT NOT NULL
);
CREATE INDEX idx_subtitle_tracks_job ON subtitle_tracks(job_id);
