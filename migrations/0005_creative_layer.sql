-- Migration 0005: M3 Characters & Creative Providers (DATA_MODEL §3.7
-- characters/character_versions, §3.8 voice_profiles; M3 directive §2-§7).
-- Additive only: existing M1/M2 tables/columns are never dropped or retyped.
-- New tables:
--   voice_profiles               reusable voice identities (provider-independent)
--   characters                   persistent character identities
--   character_versions           versioned visual/voice identity + continuity
--                                (new revision = NEW row; referenced versions
--                                freeze - DATA_MODEL §3.7 freeze rule)
--   character_scene_associations exact character-version <-> scene/shot usage
--   reference_assets             reference management ON TOP of the M1 asset
--                                registry (never a second asset store): every
--                                reference IS an assets row
--   generation_requests          provider-independent generation request
--                                lifecycle (M3 directive §6); execution
--                                attempts continue to live in the approved
--                                generation_jobs table (DATA_MODEL §3.11)
--   rights_records               rights status taxonomy + evidence ledger
--                                (M3 directive §7)
-- No seeds: characters/voice profiles are user-created production data.

CREATE TABLE voice_profiles (
  voice_profile_id     TEXT PRIMARY KEY,
  name                 TEXT NOT NULL,
  intended_role        TEXT NOT NULL,          -- NARRATION | CHARACTER
  language             TEXT NOT NULL,
  accent_description   TEXT,
  voice_characteristics TEXT,
  delivery_instructions TEXT,
  speaking_pace        TEXT,
  emotional_range      TEXT,
  provider_preference  TEXT,                   -- data only, NOT a connection
  provider_config_json TEXT,
  rights_consent_json  TEXT,                   -- consent metadata (cloning etc.)
  status               TEXT NOT NULL DEFAULT 'ACTIVE',
  created_at           TEXT NOT NULL,
  updated_at           TEXT NOT NULL
);
CREATE INDEX idx_voice_role ON voice_profiles(intended_role, status);

CREATE TABLE characters (
  character_id    TEXT PRIMARY KEY,
  name            TEXT NOT NULL,
  description     TEXT NOT NULL,
  narrative_role  TEXT,
  personality     TEXT,
  backstory       TEXT,
  status          TEXT NOT NULL DEFAULT 'ACTIVE',  -- ACTIVE | ARCHIVED
  ownership_json  TEXT,                       -- likeness/consent metadata
  created_at      TEXT NOT NULL,
  updated_at      TEXT NOT NULL
);
CREATE INDEX idx_characters_status ON characters(status);

CREATE TABLE character_versions (
  character_version_id TEXT PRIMARY KEY,
  character_id         TEXT NOT NULL REFERENCES characters(character_id),
  version              INTEGER NOT NULL,
  visual_identity_json TEXT,   -- appearance/proportions/facial/hair/clothing/
                               -- palette/style (M3 directive §2 visual identity)
  voice_profile_id     TEXT REFERENCES voice_profiles(voice_profile_id),
  voice_identity_json  TEXT,   -- description/delivery/accent/language/style
  continuity_rules_json TEXT,
  approved_reference_ids_json TEXT,  -- exact approved reference versions
  status               TEXT NOT NULL DEFAULT 'DRAFT',  -- DRAFT|APPROVED|FROZEN|ARCHIVED
  change_note          TEXT,
  source_version_id    TEXT REFERENCES character_versions(character_version_id),
  created_at           TEXT NOT NULL,
  updated_at           TEXT NOT NULL,
  UNIQUE (character_id, version)
);
CREATE INDEX idx_charver_char ON character_versions(character_id, status);

CREATE TABLE character_scene_associations (
  association_id       TEXT PRIMARY KEY,
  character_version_id TEXT NOT NULL REFERENCES character_versions(character_version_id),
  job_id               TEXT NOT NULL REFERENCES production_jobs(job_id),
  scene_id             TEXT REFERENCES scenes(scene_id),
  shot_id              TEXT REFERENCES shots(shot_id),
  role_in_scene        TEXT,
  created_at           TEXT NOT NULL
);
CREATE INDEX idx_charassoc_job ON character_scene_associations(job_id);
CREATE INDEX idx_charassoc_ver ON character_scene_associations(character_version_id);

-- Reference management builds on the M1 asset registry: the file lives in
-- `assets` (checksum, source, license metadata, supersession); this table
-- adds the reference semantics (category, character/environment association,
-- reference version, rights pointer). Superseded references are preserved.
CREATE TABLE reference_assets (
  reference_id         TEXT PRIMARY KEY,
  asset_id             TEXT NOT NULL REFERENCES assets(asset_id),
  reference_category   TEXT NOT NULL,
  character_id         TEXT REFERENCES characters(character_id),
  character_version_id TEXT REFERENCES character_versions(character_version_id),
  environment_label    TEXT,
  version              INTEGER NOT NULL DEFAULT 1,
  superseded_by        TEXT REFERENCES reference_assets(reference_id),
  created_at           TEXT NOT NULL
);
CREATE INDEX idx_refassets_cat ON reference_assets(reference_category);
CREATE INDEX idx_refassets_char ON reference_assets(character_id, version);
CREATE INDEX idx_refassets_ver ON reference_assets(character_version_id);

CREATE TABLE generation_requests (
  request_id            TEXT PRIMARY KEY,
  job_id                TEXT NOT NULL REFERENCES production_jobs(job_id),
  manifest_id           TEXT REFERENCES manifests(manifest_id),
  manifest_version      INTEGER,
  scene_id              TEXT,
  shot_id               TEXT,
  character_version_ids_json TEXT,
  reference_asset_ids_json   TEXT,
  voice_profile_id      TEXT REFERENCES voice_profiles(voice_profile_id),
  provider_id           TEXT NOT NULL,
  model_id              TEXT,
  operation             TEXT NOT NULL,
  route_id              TEXT,
  prompt                TEXT,
  parameters_json       TEXT,
  input_fingerprint     TEXT,
  dependencies_json     TEXT,
  output_asset_ids_json TEXT,
  status                TEXT NOT NULL DEFAULT 'REQUESTED',
  attempt               INTEGER NOT NULL DEFAULT 0,
  operation_key         TEXT UNIQUE,
  failure_json          TEXT,
  state_history_json    TEXT,
  created_at            TEXT NOT NULL,
  updated_at            TEXT NOT NULL
);
CREATE INDEX idx_genreq_job ON generation_requests(job_id, status);
CREATE INDEX idx_genreq_status ON generation_requests(status);

-- Rights taxonomy ledger (M3 directive §7). Single evaluation authority:
-- tables carry no materialized rights columns; consumers read the newest
-- rights_records row per subject (default UNVERIFIED when none exists).
CREATE TABLE rights_records (
  rights_id    TEXT PRIMARY KEY,
  subject_type TEXT NOT NULL,   -- ASSET|REFERENCE|CHARACTER|CHARACTER_VERSION|
                               -- VOICE_PROFILE|PROVIDER|MODEL
  subject_id   TEXT NOT NULL,
  rights_status TEXT NOT NULL,  -- CLEARED|CONDITIONALLY_CLEARED|UNVERIFIED|PROHIBITED
  evidence_json TEXT,           -- required for CLEARED (source attribution,
                                -- license refs, consent records)
  conditions   TEXT,            -- required for CONDITIONALLY_CLEARED
  evaluator    TEXT NOT NULL DEFAULT 'owner',
  notes        TEXT,
  created_at   TEXT NOT NULL
);
CREATE INDEX idx_rights_subject ON rights_records(subject_type, subject_id, created_at);
