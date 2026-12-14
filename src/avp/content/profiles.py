"""Production profile registry (M2 directive §B).

Profiles are DATA - not code. Each profile is a versioned row in
production_profiles (composite PK profile_id+version, DATA_MODEL §3.2) whose
definition (stored as JSON text in the approved `definition_yaml` column)
declares:

  duration_constraints      min/target/max seconds
  narrative_structure       ordered beats with relative weights
  scene_composition         scene/shot counts, characters/dialogue/narration
  visual_requirements       style, motion, colour, mandatory items
  audio_requirements        music, sfx, narration voice, loudness target
  subtitle_requirements     enabled, style, burn-in
  qa_requirements           applicable QA checks with categories
  default_route, allowed_routes   per-shot production route configuration

Orchestration and validators read profiles through this registry; nothing in
the pipeline hardcodes a profile. Changing a profile = inserting a NEW
VERSION ROW (never an in-place edit), so jobs keep pinning the version they
used. Structure validation (ProfileDefinitionError) keeps bad definitions out.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from avp import errors
from avp.db import utc_now_iso
from avp.ids import new_id
from avp.logging_setup import get_logger, log

log_ = get_logger("avp.content.profiles")

# Required structure of a profile definition (M2 directive §B).
_REQUIRED_TOP = ("name", "aspect_ratio", "resolution", "fps",
                 "duration_constraints", "narrative_structure",
                 "scene_composition", "visual_requirements",
                 "audio_requirements", "subtitle_requirements",
                 "qa_requirements", "default_route", "allowed_routes")
_REQUIRED_DURATION = ("min_seconds", "target_seconds", "max_seconds")
_REQUIRED_SCENE = ("min_scenes", "max_scenes", "requires_characters",
                   "characters_allowed", "requires_dialogue", "dialogue_allowed",
                   "narration", "shots_per_scene")
_REQUIRED_SHOTS = ("min", "max", "target_seconds")

# Default profiles shipped with M2 (definition text lives in migration 0004;
# this list documents the five directive profiles and is used by tests).
M2_PROFILE_IDS = (
    "prof_action_cinematic",     # 1. Cinematic action short (v2 approved; v3 = + M2 structure)
    "prof_animated_explainer",   # 2. Animated explainer
    "prof_faceless_narrated",    # 3. Faceless narrated storytelling
    "prof_educational",          # 4. Educational video
    "prof_documentary",          # 5. Documentary-style video
)


def validate_profile_definition(definition: dict) -> None:
    """Raise ProfileDefinitionError with an actionable message when the
    definition misses required structure. Values themselves (durations, beat
    names, QA checks) are creative configuration and intentionally free-form."""
    if not isinstance(definition, dict):
        raise errors.ProfileDefinitionError("profile definition must be a JSON object")
    missing = [k for k in _REQUIRED_TOP if k not in definition]
    if missing:
        raise errors.ProfileDefinitionError(
            f"profile definition is missing required keys: {missing}",
            missing=missing)
    dc = definition.get("duration_constraints") or {}
    miss_dc = [k for k in _REQUIRED_DURATION if k not in dc]
    if miss_dc:
        raise errors.ProfileDefinitionError(
            f"duration_constraints is missing {miss_dc}", missing=miss_dc)
    if not (dc["min_seconds"] <= dc["target_seconds"] <= dc["max_seconds"]):
        raise errors.ProfileDefinitionError(
            "duration_constraints must satisfy min <= target <= max")
    sc = definition.get("scene_composition") or {}
    miss_sc = [k for k in _REQUIRED_SCENE if k not in sc]
    if miss_sc:
        raise errors.ProfileDefinitionError(
            f"scene_composition is missing {miss_sc}", missing=miss_sc)
    if sc.get("requires_characters") and not sc.get("characters_allowed"):
        raise errors.ProfileDefinitionError(
            "scene_composition.requires_characters=true needs characters_allowed=true")
    if sc.get("requires_dialogue") and not sc.get("dialogue_allowed"):
        raise errors.ProfileDefinitionError(
            "scene_composition.requires_dialogue=true needs dialogue_allowed=true")
    sps = sc.get("shots_per_scene") or {}
    miss_sps = [k for k in _REQUIRED_SHOTS if k not in sps]
    if miss_sps:
        raise errors.ProfileDefinitionError(
            f"scene_composition.shots_per_scene is missing {miss_sps}", missing=miss_sps)
    if not definition.get("narrative_structure"):
        raise errors.ProfileDefinitionError(
            "narrative_structure must list at least one beat")
    route = definition.get("default_route")
    if route not in definition.get("allowed_routes", []):
        raise errors.ProfileDefinitionError(
            f"default_route {route!r} must be listed in allowed_routes")


class ProfileRegistry:
    """Read/validate/version production profiles. The DB row is the authority;
    `definition` parses the stored JSON text."""

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def latest(self, profile_id: str) -> dict:
        row = self.conn.execute(
            "SELECT * FROM production_profiles WHERE profile_id=?"
            " ORDER BY version DESC LIMIT 1", (profile_id,)).fetchone()
        if row is None:
            raise errors.NotFoundError(f"profile {profile_id!r} not found")
        return self._with_definition(row)

    def get(self, profile_id: str, version: int | None = None) -> dict:
        return self.latest(profile_id) if version is None else self.get_pinned(profile_id, version)

    def get_pinned(self, profile_id: str, version: int) -> dict:
        row = self.conn.execute(
            "SELECT * FROM production_profiles WHERE profile_id=? AND version=?",
            (profile_id, version)).fetchone()
        if row is None:
            raise errors.NotFoundError(
                f"profile {profile_id!r}@{version} not found")
        return self._with_definition(row)

    def list(self) -> list[dict]:
        """Latest version of every profile."""
        rows = self.conn.execute(
            "SELECT p.* FROM production_profiles p"
            " JOIN (SELECT profile_id, MAX(version) AS v FROM production_profiles"
            "       GROUP BY profile_id) m ON p.profile_id=m.profile_id AND p.version=m.v"
            " ORDER BY p.profile_id").fetchall()
        return [self._with_definition(r) for r in rows]

    def create_version(self, profile_id: str, definition: dict, *,
                       name: str | None = None) -> dict:
        """Insert a NEW version row for an existing profile (configurable
        profiles: change = new version, jobs keep their pinned version)."""
        validate_profile_definition(definition)
        prev = self.conn.execute(
            "SELECT MAX(version) AS v FROM production_profiles WHERE profile_id=?",
            (profile_id,)).fetchone()
        if prev is None or prev["v"] is None:
            raise errors.NotFoundError(
                f"profile {profile_id!r} does not exist; seed profiles ship with"
                " migration 0004 and new profile kinds are added by migration")
        version = prev["v"] + 1
        self.conn.execute(
            "INSERT INTO production_profiles (profile_id, version, name,"
            " definition_yaml, created_at) VALUES (?,?,?,?,?)",
            (profile_id, version,
             name or definition.get("name") or self.latest(profile_id)["name"],
             json.dumps(definition, ensure_ascii=False, sort_keys=True),
             utc_now_iso()))
        record = self.get_pinned(profile_id, version)
        log(log_, 20, "profile version created", profile_id=profile_id, version=version)
        return record

    @staticmethod
    def _with_definition(row) -> dict:
        d = dict(row)
        try:
            d["definition"] = json.loads(d.pop("definition_yaml"))
        except json.JSONDecodeError as exc:
            raise errors.ProfileDefinitionError(
                f"profile {d['profile_id']}@{d['version']} definition is not valid"
                f" JSON: {exc}") from exc
        validate_profile_definition(d["definition"])
        return d
