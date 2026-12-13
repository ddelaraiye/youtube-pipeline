-- Migration 0004: M2 Content Intelligence (DATA_MODEL §3.4 scripts, §3.5 scenes,
-- §3.6 manifests extensions + M2 additions authorised by the M2 directive).
-- Additive only: existing M1 tables/columns are never dropped or retyped.
-- New tables:
--   ideas               idea intake records (unique IDs) linked to jobs
--   shots               per-scene shot units carrying production routes
--   content_references  character/scene/environment/style references
--                       (assets now; Character Registry via logical refs - M3)
--   manifest_validations  immutable validation outcomes per manifest version
-- Extended tables (new nullable/defaulted columns):
--   production_jobs.idea_id     job <-> idea relationship
--   scripts.idea_id/source/approved/approved_at  versioned scripts + provenance
--   scenes.breakdown_id/script_version_id/title/narrative_purpose/location/
--           visual_direction/camera_direction/characters_json/audio_json/
--           required_assets_json  structured scene breakdown
-- Seeds: five production profiles (ACTION_CINEMATIC v3 = v2 parameters +
-- structured M2 definition; four new profiles at v1) and route definitions.

CREATE TABLE ideas (
  idea_id                TEXT PRIMARY KEY,
  title                  TEXT NOT NULL,
  description            TEXT NOT NULL,
  intended_audience      TEXT NOT NULL,
  format_profile_id      TEXT NOT NULL,
  target_duration_seconds REAL,
  language               TEXT NOT NULL,
  creative_direction     TEXT,
  status                 TEXT NOT NULL DEFAULT 'ACTIVE',
  created_at             TEXT NOT NULL,
  updated_at             TEXT NOT NULL
);
CREATE INDEX idx_ideas_profile ON ideas(format_profile_id, created_at);

ALTER TABLE production_jobs ADD COLUMN idea_id TEXT REFERENCES ideas(idea_id);
CREATE INDEX idx_jobs_idea ON production_jobs(idea_id);

ALTER TABLE scripts ADD COLUMN idea_id TEXT;
ALTER TABLE scripts ADD COLUMN source TEXT NOT NULL DEFAULT 'generated';
ALTER TABLE scripts ADD COLUMN approved INTEGER NOT NULL DEFAULT 0;
ALTER TABLE scripts ADD COLUMN approved_at TEXT;
CREATE INDEX idx_scripts_idea ON scripts(idea_id);

ALTER TABLE scenes ADD COLUMN breakdown_id TEXT;
ALTER TABLE scenes ADD COLUMN script_version_id TEXT;
ALTER TABLE scenes ADD COLUMN title TEXT;
ALTER TABLE scenes ADD COLUMN narrative_purpose TEXT;
ALTER TABLE scenes ADD COLUMN location TEXT;
ALTER TABLE scenes ADD COLUMN visual_direction TEXT;
ALTER TABLE scenes ADD COLUMN camera_direction TEXT;
ALTER TABLE scenes ADD COLUMN characters_json TEXT;
ALTER TABLE scenes ADD COLUMN audio_json TEXT;
ALTER TABLE scenes ADD COLUMN required_assets_json TEXT;
CREATE INDEX idx_scenes_breakdown ON scenes(job_id, breakdown_id);

CREATE TABLE shots (
  shot_id          TEXT PRIMARY KEY,
  job_id           TEXT NOT NULL REFERENCES production_jobs(job_id),
  scene_id         TEXT NOT NULL REFERENCES scenes(scene_id),
  breakdown_id     TEXT,
  sequence         INTEGER NOT NULL,
  description      TEXT NOT NULL,
  route_id         TEXT NOT NULL,
  route_config_json TEXT,
  required_assets_json TEXT,
  estimated_duration_seconds REAL,
  created_at       TEXT NOT NULL,
  updated_at       TEXT NOT NULL,
  UNIQUE (scene_id, sequence)
);
CREATE INDEX idx_shots_job ON shots(job_id, breakdown_id);

CREATE TABLE content_references (
  reference_id     TEXT PRIMARY KEY,
  job_id           TEXT NOT NULL REFERENCES production_jobs(job_id),
  scene_id         TEXT REFERENCES scenes(scene_id),
  shot_id          TEXT REFERENCES shots(shot_id),
  breakdown_id     TEXT,
  reference_kind   TEXT NOT NULL,
  ref_mode         TEXT NOT NULL,
  asset_id         TEXT REFERENCES assets(asset_id),
  character_id     TEXT,
  character_version_id TEXT,
  label            TEXT,
  description      TEXT,
  created_at       TEXT NOT NULL
);
CREATE INDEX idx_refs_job ON content_references(job_id, reference_kind);
CREATE INDEX idx_refs_scene ON content_references(scene_id);

CREATE TABLE manifest_validations (
  validation_id    TEXT PRIMARY KEY,
  job_id           TEXT NOT NULL REFERENCES production_jobs(job_id),
  manifest_id      TEXT NOT NULL REFERENCES manifests(manifest_id),
  manifest_version INTEGER NOT NULL,
  passed           INTEGER NOT NULL,
  production_ready INTEGER NOT NULL,
  errors_json      TEXT,
  warnings_json    TEXT,
  created_at       TEXT NOT NULL
);
CREATE INDEX idx_mval_job ON manifest_validations(job_id, created_at);

-- Seed profiles. ACTION_CINEMATIC v3 keeps the approved v2 production
-- parameters (9:16 / 720p / 30fps / 60s) and adds the structured M2 fields;
-- a new version row (never an in-place edit - DATA_MODEL §3.2).
INSERT INTO production_profiles (profile_id, version, name, definition_yaml, created_at)
VALUES ('prof_action_cinematic', 3, 'ACTION_CINEMATIC',
'{"name":"ACTION_CINEMATIC","display_name":"Cinematic action short","aspect_ratio":"9:16","resolution":"720p","fps":30,"target_duration_seconds":60,"creative_profile":"ACTION_CINEMATIC","duration_constraints":{"min_seconds":30,"max_seconds":120,"target_seconds":60},"narrative_structure":[{"beat":"hook","weight":1.5},{"beat":"escalation","weight":2},{"beat":"climax","weight":2},{"beat":"resolution","weight":1.5}],"scene_composition":{"min_scenes":4,"max_scenes":10,"requires_characters":true,"characters_allowed":true,"requires_dialogue":false,"dialogue_allowed":true,"narration":true,"shots_per_scene":{"min":1,"max":4,"target_seconds":6}},"visual_requirements":{"style":"cinematic live action","motion":"dynamic camera","color":"high-contrast grade","mandatory":["action continuity between cuts"]},"audio_requirements":{"music":"tension build","sfx":"impact hits","narration_voice":"single narrator","loudness_target_lufs":-14},"subtitle_requirements":{"enabled":true,"style":"bold sans-serif, bottom-center","burn_in":true},"qa_requirements":[{"check":"action_continuity","category":"production"},{"check":"loudness","category":"audio"},{"check":"subtitle_sync","category":"subtitle"}],"default_route":"flow_assisted","allowed_routes":["flow_assisted","provider_api","imported_media","procedural","deferred"]}',
'2026-11-30T00:00:00Z');

INSERT INTO production_profiles (profile_id, version, name, definition_yaml, created_at)
VALUES ('prof_animated_explainer', 1, 'ANIMATED_EXPLAINER',
'{"name":"ANIMATED_EXPLAINER","display_name":"Animated explainer","aspect_ratio":"16:9","resolution":"720p","fps":30,"target_duration_seconds":90,"creative_profile":"ANIMATED_EXPLAINER","duration_constraints":{"min_seconds":45,"max_seconds":180,"target_seconds":90},"narrative_structure":[{"beat":"hook","weight":1},{"beat":"problem","weight":1.5},{"beat":"explanation","weight":3},{"beat":"example","weight":2},{"beat":"recap","weight":1},{"beat":"call_to_action","weight":1}],"scene_composition":{"min_scenes":4,"max_scenes":12,"requires_characters":false,"characters_allowed":true,"requires_dialogue":false,"dialogue_allowed":false,"narration":true,"shots_per_scene":{"min":1,"max":3,"target_seconds":8}},"visual_requirements":{"style":"2D motion graphics","motion":"kinetic text + diagram builds","color":"flat palette, brand accent","mandatory":["on-screen text matches narration key terms"]},"audio_requirements":{"music":"light upbeat loop","sfx":"UI pops","narration_voice":"clear neutral narrator","loudness_target_lufs":-14},"subtitle_requirements":{"enabled":true,"style":"clean sans-serif, bottom-center","burn_in":false},"qa_requirements":[{"check":"narration_text_alignment","category":"production"},{"check":"loudness","category":"audio"},{"check":"on_screen_text_readability","category":"video"}],"default_route":"procedural","allowed_routes":["procedural","flow_assisted","provider_api","imported_media","deferred"]}',
'2026-11-30T00:00:00Z');

INSERT INTO production_profiles (profile_id, version, name, definition_yaml, created_at)
VALUES ('prof_faceless_narrated', 1, 'FACELESS_NARRATED',
'{"name":"FACELESS_NARRATED","display_name":"Faceless narrated storytelling","aspect_ratio":"9:16","resolution":"720p","fps":30,"target_duration_seconds":60,"creative_profile":"FACELESS_NARRATED","duration_constraints":{"min_seconds":30,"max_seconds":180,"target_seconds":60},"narrative_structure":[{"beat":"hook","weight":1},{"beat":"setup","weight":1.5},{"beat":"development","weight":2},{"beat":"twist","weight":1.5},{"beat":"payoff","weight":1}],"scene_composition":{"min_scenes":3,"max_scenes":12,"requires_characters":false,"characters_allowed":false,"requires_dialogue":false,"dialogue_allowed":false,"narration":true,"shots_per_scene":{"min":1,"max":3,"target_seconds":6}},"visual_requirements":{"style":"b-roll + generated stills, no on-camera talent","motion":"slow push-ins","color":"moody, story-consistent","mandatory":["no faces of real identifiable people","burned-in subtitles"]},"audio_requirements":{"music":"ambient underscore","sfx":"minimal","narration_voice":"warm storyteller","loudness_target_lufs":-14},"subtitle_requirements":{"enabled":true,"style":"large centered word-group","burn_in":true},"qa_requirements":[{"check":"no_identifiable_person","category":"production"},{"check":"subtitle_sync","category":"subtitle"},{"check":"loudness","category":"audio"}],"default_route":"flow_assisted","allowed_routes":["flow_assisted","imported_media","provider_api","procedural","deferred"]}',
'2026-11-30T00:00:00Z');

INSERT INTO production_profiles (profile_id, version, name, definition_yaml, created_at)
VALUES ('prof_educational', 1, 'EDUCATIONAL',
'{"name":"EDUCATIONAL","display_name":"Educational video","aspect_ratio":"16:9","resolution":"720p","fps":30,"target_duration_seconds":180,"creative_profile":"EDUCATIONAL","duration_constraints":{"min_seconds":60,"max_seconds":600,"target_seconds":180},"narrative_structure":[{"beat":"hook","weight":1},{"beat":"learning_objectives","weight":1},{"beat":"concept_1","weight":2.5},{"beat":"concept_2","weight":2.5},{"beat":"worked_example","weight":2},{"beat":"summary","weight":1},{"beat":"quiz_recap","weight":1}],"scene_composition":{"min_scenes":5,"max_scenes":16,"requires_characters":false,"characters_allowed":true,"requires_dialogue":false,"dialogue_allowed":true,"narration":true,"shots_per_scene":{"min":1,"max":3,"target_seconds":12}},"visual_requirements":{"style":"slides + diagrams + screen capture","motion":"stepwise builds","color":"high-contrast readable","mandatory":["on-screen text for every key term","sources shown for claims"]},"audio_requirements":{"music":"none or very low","sfx":"none","narration_voice":"clear instructor","loudness_target_lufs":-16},"subtitle_requirements":{"enabled":true,"style":"standard bottom, full sentences","burn_in":false},"qa_requirements":[{"check":"claim_source_present","category":"production"},{"check":"subtitle_accuracy","category":"subtitle"},{"check":"loudness","category":"audio"}],"default_route":"procedural","allowed_routes":["procedural","flow_assisted","provider_api","imported_media","deferred"]}',
'2026-11-30T00:00:00Z');

INSERT INTO production_profiles (profile_id, version, name, definition_yaml, created_at)
VALUES ('prof_documentary', 1, 'DOCUMENTARY',
'{"name":"DOCUMENTARY","display_name":"Documentary-style video","aspect_ratio":"16:9","resolution":"720p","fps":30,"target_duration_seconds":300,"creative_profile":"DOCUMENTARY","duration_constraints":{"min_seconds":90,"max_seconds":900,"target_seconds":300},"narrative_structure":[{"beat":"cold_open","weight":1.5},{"beat":"context","weight":2},{"beat":"investigation","weight":3},{"beat":"evidence","weight":2.5},{"beat":"turning_point","weight":2},{"beat":"conclusion","weight":1.5}],"scene_composition":{"min_scenes":6,"max_scenes":24,"requires_characters":false,"characters_allowed":true,"requires_dialogue":false,"dialogue_allowed":true,"narration":true,"shots_per_scene":{"min":1,"max":4,"target_seconds":10}},"visual_requirements":{"style":"archival + location b-roll + interviews","motion":"restrained, observational","color":"neutral documentary grade","mandatory":["archival assets carry license metadata","factual claims sourced"]},"audio_requirements":{"music":"sparse underscore","sfx":"diegetic only","narration_voice":"measured narrator","loudness_target_lufs":-16},"subtitle_requirements":{"enabled":true,"style":"standard bottom; speaker labels for interviews","burn_in":false},"qa_requirements":[{"check":"archival_license_metadata","category":"production"},{"check":"claim_source_present","category":"production"},{"check":"loudness","category":"audio"}],"default_route":"imported_media","allowed_routes":["imported_media","flow_assisted","procedural","provider_api","deferred"]}',
'2026-11-30T00:00:00Z');
