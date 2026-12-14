"""Persistent Character Registry + versioning + continuity (M3 directive §2,
DATA_MODEL §3.7).

Identity lives on `characters`; the visual/voice identity and continuity
rules live on IMMUTABLE `character_versions` rows (a revision is a NEW row -
a revision never silently alters previously approved versions). The freeze
rule (DATA_MODEL §3.7): a character version referenced by a scene/shot
association, a generation or a manifest becomes FROZEN; further edits create
a new version, and historical rows keep the exact version used in production.

Scene/shot associations are stored twice on purpose:
- `character_scene_associations` - the exact-version usage record, and
- a `content_references` row (kind CHARACTER_VERSION) so the M2 manifest
  builder picks the exact character version up inside manifests (the M2
  integration surface, now resolved against this registry).
"""
from __future__ import annotations

import json
import sqlite3

from avp import errors
from avp.creative.voice import VoiceProfileRegistry
from avp.content.routes import new_reference_id
from avp.db import utc_now_iso
from avp.events import record_event
from avp.ids import new_id
from avp.logging_setup import get_logger, log

log_ = get_logger("avp.creative.characters")

CHARACTER_STATUSES = {"ACTIVE", "ARCHIVED"}
VERSION_STATUSES = {"DRAFT", "APPROVED", "FROZEN", "ARCHIVED"}
# version status flow (freeze rule: referenced versions freeze)
VERSION_FLOW = {
    ("DRAFT", "APPROVED"), ("DRAFT", "FROZEN"), ("DRAFT", "ARCHIVED"),
    ("APPROVED", "FROZEN"), ("APPROVED", "ARCHIVED"),
    ("FROZEN", "ARCHIVED"),
}
# M3 directive §2 visual identity fields (approved reference images are
# tracked separately via approved_reference_ids)
VISUAL_IDENTITY_FIELDS = {"appearance", "body_proportions",
                          "facial_characteristics", "hair_and_features",
                          "clothing_and_accessories", "color_palette",
                          "visual_style"}
VOICE_IDENTITY_FIELDS = {"voice_description", "delivery_characteristics",
                         "accent_language", "speaking_style"}


class CharacterRegistry:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn
        self.voices = VoiceProfileRegistry(conn)

    # -- identity ------------------------------------------------------------
    def create(self, *, name: str, description: str,
               narrative_role: str | None = None,
               personality: str | None = None, backstory: str | None = None,
               ownership: dict | None = None) -> dict:
        missing = [f for f, v in (("name", name), ("description", description))
                   if not v or not str(v).strip()]
        if missing:
            raise errors.InvalidStateValueError(
                f"character is missing required fields: {missing}",
                missing=missing)
        cid = new_id("char")
        now = utc_now_iso()
        self.conn.execute(
            "INSERT INTO characters (character_id, name, description,"
            " narrative_role, personality, backstory, status, ownership_json,"
            " created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (cid, name.strip(), description.strip(), narrative_role,
             personality, backstory, "ACTIVE",
             json.dumps(ownership, ensure_ascii=False) if ownership else None,
             now, now))
        record_event(self.conn, operation="character_create",
                     outcome="SUCCEEDED",
                     detail={"character_id": cid, "name": name.strip(),
                             "narrative_role": narrative_role})
        log(log_, 20, "character created", character_id=cid)
        return self.get(cid)

    def get(self, character_id: str) -> dict:
        row = self.conn.execute("SELECT * FROM characters WHERE character_id=?",
                                (character_id,)).fetchone()
        if row is None:
            raise errors.NotFoundError(f"character {character_id!r} not found")
        d = dict(row)
        if d.get("ownership_json"):
            d["ownership"] = json.loads(d["ownership_json"])
        d["versions"] = self.list_versions(character_id, include_archived=True)
        return d

    def list(self, status: str | None = None) -> list[dict]:
        if status and status not in CHARACTER_STATUSES:
            raise errors.InvalidStateValueError(
                f"character status must be one of {sorted(CHARACTER_STATUSES)}")
        q = "SELECT * FROM characters"
        params: list = []
        if status:
            q += " WHERE status=?"
            params.append(status)
        q += " ORDER BY created_at DESC"
        return [self._identity_row(r) for r in self.conn.execute(q, params)]

    def archive(self, character_id: str) -> dict:
        c = self.get(character_id)
        self.conn.execute(
            "UPDATE characters SET status='ARCHIVED', updated_at=?"
            " WHERE character_id=?", (utc_now_iso(), character_id))
        record_event(self.conn, operation="character_archive",
                     outcome="SUCCEEDED",
                     detail={"character_id": c["character_id"]})
        return self.get(character_id)

    @staticmethod
    def _identity_row(row) -> dict:
        d = dict(row)
        if d.get("ownership_json"):
            d["ownership"] = json.loads(d["ownership_json"])
        d.pop("ownership_json", None)
        return d

    # -- versions (immutability + freeze rule) --------------------------------
    def create_version(self, character_id: str, *,
                       visual_identity: dict | None = None,
                       voice_identity: dict | None = None,
                       voice_profile_id: str | None = None,
                       continuity_rules: list | None = None,
                       approved_reference_ids: list[str] | None = None,
                       change_note: str | None = None,
                       source_version_id: str | None = None) -> dict:
        character = self.get(character_id)
        if character["status"] != "ACTIVE":
            raise errors.InvalidStateValueError(
                f"character {character_id} is {character['status']};"
                " versions can only be created for ACTIVE characters")
        if visual_identity is not None:
            if not isinstance(visual_identity, dict):
                raise errors.InvalidStateValueError(
                    "visual_identity must be a JSON object")
            unknown = set(visual_identity) - VISUAL_IDENTITY_FIELDS
            if unknown:
                raise errors.InvalidStateValueError(
                    f"visual_identity has unknown fields {sorted(unknown)};"
                    f" allowed: {sorted(VISUAL_IDENTITY_FIELDS)}")
            if not (visual_identity.get("appearance") or "").strip():
                raise errors.InvalidStateValueError(
                    "visual_identity.appearance (physical appearance"
                    " description) is required")
        if voice_identity is not None:
            if not isinstance(voice_identity, dict):
                raise errors.InvalidStateValueError(
                    "voice_identity must be a JSON object")
            unknown = set(voice_identity) - VOICE_IDENTITY_FIELDS
            if unknown:
                raise errors.InvalidStateValueError(
                    f"voice_identity has unknown fields {sorted(unknown)};"
                    f" allowed: {sorted(VOICE_IDENTITY_FIELDS)}")
        if voice_profile_id:
            self.voices.get(voice_profile_id)  # NotFound if unknown
        refs = list(approved_reference_ids or [])
        for rid in refs:
            row = self.conn.execute(
                "SELECT ra.reference_id, ra.character_id, a.superseded_by,"
                " a.approval_status FROM reference_assets ra"
                " JOIN assets a ON a.asset_id = ra.asset_id"
                " WHERE ra.reference_id=?", (rid,)).fetchone()
            if row is None:
                raise errors.NotFoundError(
                    f"reference {rid!r} not found (approved_reference_ids)")
            if row["character_id"] != character_id:
                raise errors.InvalidStateValueError(
                    f"reference {rid} belongs to another character"
                    f" ({row['character_id']})")
            if row["superseded_by"]:
                raise errors.InvalidStateValueError(
                    f"reference {rid} is superseded by {row['superseded_by']};"
                    " snapshot the surviving reference version instead")

        row = self.conn.execute(
            "SELECT COALESCE(MAX(version),0)+1 AS v FROM character_versions"
            " WHERE character_id=?", (character_id,)).fetchone()
        version_no = row["v"]
        cv_id = new_id("charver")
        now = utc_now_iso()
        self.conn.execute(
            "INSERT INTO character_versions (character_version_id,"
            " character_id, version, visual_identity_json, voice_profile_id,"
            " voice_identity_json, continuity_rules_json,"
            " approved_reference_ids_json, status, change_note,"
            " source_version_id, created_at, updated_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (cv_id, character_id, version_no,
             json.dumps(visual_identity, ensure_ascii=False,
                        sort_keys=True) if visual_identity else None,
             voice_profile_id,
             json.dumps(voice_identity, ensure_ascii=False,
                        sort_keys=True) if voice_identity else None,
             json.dumps(continuity_rules or [], ensure_ascii=False),
             json.dumps(refs, ensure_ascii=False),
             "DRAFT", change_note, source_version_id, now, now))
        record_event(self.conn, operation="character_version_create",
                     outcome="SUCCEEDED",
                     detail={"character_version_id": cv_id,
                             "character_id": character_id,
                             "version": version_no,
                             "source_version_id": source_version_id,
                             "change_note": change_note})
        log(log_, 20, "character version created", character_id=character_id,
            version=version_no)
        return self.get_version(cv_id)

    def revise(self, character_id: str, *, change_note: str | None = None,
               visual_identity: dict | None = None,
               voice_identity: dict | None = None,
               voice_profile_id: str | None = None,
               continuity_rules: list | None = None,
               approved_reference_ids: list[str] | None = None) -> dict:
        """Create a NEW version based on the latest one (previous versions
        are never altered). A change_note is required - the revision must be
        explainable (M3 directive §2 continuity)."""
        if not (change_note or "").strip():
            raise errors.InvalidStateValueError(
                "a character revision requires a change_note describing what"
                " changed and why")
        latest = self.latest_version(character_id)
        merged = dict(latest.get("visual_identity") or {})
        merged.update(visual_identity or {})
        merged_voice = dict(latest.get("voice_identity") or {})
        merged_voice.update(voice_identity or {})
        return self.create_version(
            character_id,
            visual_identity=merged or None,
            voice_identity=merged_voice or None,
            voice_profile_id=voice_profile_id or latest.get("voice_profile_id"),
            continuity_rules=continuity_rules
            if continuity_rules is not None else latest.get("continuity_rules"),
            approved_reference_ids=(approved_reference_ids
                                    if approved_reference_ids is not None
                                    else latest.get("approved_reference_ids")),
            change_note=change_note,
            source_version_id=latest["character_version_id"])

    def latest_version(self, character_id: str) -> dict:
        self.get(character_id)
        row = self.conn.execute(
            "SELECT * FROM character_versions WHERE character_id=?"
            " ORDER BY version DESC LIMIT 1", (character_id,)).fetchone()
        if row is None:
            raise errors.NotFoundError(
                f"character {character_id!r} has no versions")
        return self.get_version(row["character_version_id"])

    def get_version(self, character_version_id: str) -> dict:
        row = self.conn.execute(
            "SELECT * FROM character_versions WHERE character_version_id=?",
            (character_version_id,)).fetchone()
        if row is None:
            raise errors.NotFoundError(
                f"character version {character_version_id!r} not found")
        d = dict(row)
        for key in ("visual_identity_json", "voice_identity_json",
                    "continuity_rules_json", "approved_reference_ids_json"):
            raw = d.pop(key, None)
            if raw:
                d[key[:-5]] = json.loads(raw)
        # resolved voice profile (identity separate from any provider)
        if d.get("voice_profile_id"):
            try:
                d["voice_profile"] = self.voices.get(d["voice_profile_id"])
            except errors.NotFoundError:
                d["voice_profile"] = None
        d["associations"] = [dict(r) for r in self.conn.execute(
            "SELECT * FROM character_scene_associations WHERE"
            " character_version_id=? ORDER BY created_at",
            (character_version_id,)).fetchall()]
        d["references"] = [dict(r) for r in self.conn.execute(
            "SELECT ra.*, a.sha256, a.approval_status AS asset_approval_status"
            " FROM reference_assets ra JOIN assets a ON a.asset_id=ra.asset_id"
            " WHERE ra.character_version_id=? OR ra.character_id=?"
            " ORDER BY ra.created_at",
            (character_version_id, d["character_id"])).fetchall()]
        return d

    def list_versions(self, character_id: str,
                      include_archived: bool = True) -> list[dict]:
        exists = self.conn.execute(
            "SELECT 1 FROM characters WHERE character_id=?",
            (character_id,)).fetchone()
        if exists is None:
            raise errors.NotFoundError(f"character {character_id!r} not found")
        q = "SELECT * FROM character_versions WHERE character_id=?"
        if not include_archived:
            q += " AND status != 'ARCHIVED'"
        q += " ORDER BY version"
        out = []
        for r in self.conn.execute(q, (character_id,)).fetchall():
            d = dict(r)
            for key in ("visual_identity_json", "voice_identity_json",
                        "continuity_rules_json", "approved_reference_ids_json"):
                raw = d.pop(key, None)
                if raw:
                    d[key[:-5]] = json.loads(raw)
            out.append(d)
        return out

    # -- status transitions (approve / freeze / archive) -----------------------
    def set_version_status(self, character_version_id: str, status: str, *,
                           reason: str | None = None) -> dict:
        if status not in VERSION_STATUSES:
            raise errors.InvalidStateValueError(
                f"character version status must be one of {sorted(VERSION_STATUSES)}")
        v = self.get_version(character_version_id)
        current = v["status"]
        if status == current:
            raise errors.InvalidStateValueError(
                f"character version already in status {status!r}")
        if (current, status) not in VERSION_FLOW:
            raise errors.CharacterVersionStateError(
                f"character version status {current} -> {status} is not an"
                " approved flow (DATA_MODEL §3.7 freeze rule)",
                character_version_id=character_version_id,
                from_status=current, to_status=status)
        if status == "APPROVED":
            # approved versions must rest on APPROVED/VALIDATED references
            unresolved = [r["reference_id"] for r in v.get("references", [])
                          if r.get("asset_approval_status")
                          not in ("APPROVED", "VALIDATED")]
            snap = v.get("approved_reference_ids") or []
            missing = [rid for rid in snap if rid not in
                       {r["reference_id"] for r in v.get("references", [])}]
            if missing:
                raise errors.InvalidStateValueError(
                    f"approved_reference_ids contain unknown references:"
                    f" {missing}")
            if snap and unresolved:
                raise errors.InvalidStateValueError(
                    "cannot approve: snapshotted references are not yet"
                    f" APPROVED/VALIDATED: {unresolved}")
        self.conn.execute(
            "UPDATE character_versions SET status=?, updated_at=?"
            " WHERE character_version_id=?",
            (status, utc_now_iso(), character_version_id))
        record_event(self.conn, operation="character_version_status",
                     outcome="SUCCEEDED",
                     detail={"character_version_id": character_version_id,
                             "from_status": current, "to_status": status,
                             "reason": reason})
        log(log_, 20, "character version status", character_version_id=character_version_id,
            status=status)
        return self.get_version(character_version_id)

    def freeze_if_referenced(self, character_version_id: str, *,
                             reason: str) -> dict:
        """DATA_MODEL §3.7 freeze rule: a version referenced by an asset,
        scene or manifest becomes FROZEN (idempotent for already-frozen)."""
        v = self.get_version(character_version_id)
        if v["status"] in ("FROZEN", "ARCHIVED"):
            return v
        if v["status"] == "DRAFT":
            # a referenced draft is frozen directly (it was used in production)
            self.conn.execute(
                "UPDATE character_versions SET status='FROZEN', updated_at=?"
                " WHERE character_version_id=?",
                (utc_now_iso(), character_version_id))
        else:
            self.set_version_status(character_version_id, "FROZEN",
                                    reason=reason)
        record_event(self.conn, operation="character_version_freeze",
                     outcome="SUCCEEDED",
                     detail={"character_version_id": character_version_id,
                             "reason": reason})
        return self.get_version(character_version_id)

    # -- scene/shot associations (exact-version continuity) --------------------
    def associate(self, character_version_id: str, *, job_id: str,
                  scene_id: str | None = None, shot_id: str | None = None,
                  role_in_scene: str | None = None) -> dict:
        v = self.get_version(character_version_id)
        if v["status"] == "ARCHIVED":
            raise errors.InvalidStateValueError(
                "archived character versions cannot be associated with"
                " production scenes")
        crow = self.conn.execute("SELECT * FROM characters WHERE character_id=?",
                                 (v["character_id"],)).fetchone()
        display_name = crow["name"] if crow else v["character_id"]
        row = self.conn.execute("SELECT * FROM production_jobs WHERE job_id=?",
                                (job_id,)).fetchone()
        if row is None:
            raise errors.NotFoundError(f"job {job_id!r} not found")
        if shot_id:
            srow = self.conn.execute("SELECT * FROM shots WHERE shot_id=?",
                                     (shot_id,)).fetchone()
            if srow is None:
                raise errors.NotFoundError(f"shot {shot_id!r} not found")
            if srow["job_id"] != job_id:
                raise errors.InvalidStateValueError(
                    f"shot {shot_id} belongs to job {srow['job_id']}, not"
                    f" {job_id}")
            scene_id = scene_id or srow["scene_id"]
        if scene_id:
            scrow = self.conn.execute("SELECT * FROM scenes WHERE scene_id=?",
                                      (scene_id,)).fetchone()
            if scrow is None:
                raise errors.NotFoundError(f"scene {scene_id!r} not found")
            if scrow["job_id"] != job_id:
                raise errors.InvalidStateValueError(
                    f"scene {scene_id} belongs to job {scrow['job_id']}, not"
                    f" {job_id}")
        if not scene_id and not shot_id:
            raise errors.InvalidStateValueError(
                "association requires a scene_id or a shot_id")

        assoc_id = new_id("assoc")
        self.conn.execute(
            "INSERT INTO character_scene_associations (association_id,"
            " character_version_id, job_id, scene_id, shot_id, role_in_scene,"
            " created_at) VALUES (?,?,?,?,?,?,?)",
            (assoc_id, character_version_id, job_id, scene_id, shot_id,
             role_in_scene, utc_now_iso()))
        # mirror onto the M2 reference surface so manifests carry the EXACT
        # character version (content_references, kind CHARACTER_VERSION)
        ref_id = new_reference_id()
        self.conn.execute(
            "INSERT INTO content_references (reference_id, job_id, scene_id,"
            " shot_id, breakdown_id, reference_kind, ref_mode, asset_id,"
            " character_id, character_version_id, label, description,"
            " created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (ref_id, job_id, scene_id, shot_id, None, "CHARACTER_VERSION",
             "logical", None, v["character_id"], character_version_id,
             f"{display_name}@v{v['version']}",
             f"registry-backed character version reference"
             f" ({v['status']})", utc_now_iso()))
        # freeze rule: an associated version is now used in production
        self.freeze_if_referenced(
            character_version_id,
            reason=f"associated with job {job_id}"
                   f" scene={scene_id or '-'} shot={shot_id or '-'}")
        record_event(self.conn, operation="character_associate",
                     outcome="SUCCEEDED", job_id=job_id, scene_id=scene_id,
                     detail={"association_id": assoc_id,
                             "character_version_id": character_version_id,
                             "reference_id": ref_id,
                             "scene_id": scene_id, "shot_id": shot_id})
        return self.get_association(assoc_id)

    def get_association(self, association_id: str) -> dict:
        row = self.conn.execute(
            "SELECT * FROM character_scene_associations WHERE association_id=?",
            (association_id,)).fetchone()
        if row is None:
            raise errors.NotFoundError(
                f"association {association_id!r} not found")
        return dict(row)

    def list_associations(self, job_id: str) -> list[dict]:
        exists = self.conn.execute("SELECT 1 FROM production_jobs WHERE job_id=?",
                                   (job_id,)).fetchone()
        if exists is None:
            raise errors.NotFoundError(f"job {job_id!r} not found")
        return [dict(r) for r in self.conn.execute(
            "SELECT a.*, cv.character_id, cv.version AS character_version,"
            " c.name AS character_name FROM character_scene_associations a"
            " JOIN character_versions cv ON"
            " cv.character_version_id=a.character_version_id"
            " JOIN characters c ON c.character_id=cv.character_id"
            " WHERE a.job_id=? ORDER BY a.created_at", (job_id,)).fetchall()]
