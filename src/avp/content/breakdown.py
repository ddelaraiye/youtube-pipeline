"""Scene breakdown (M2 directive §D/§E/§F).

Converts an APPROVED script version into structured production rows:

  scenes   DATA_MODEL §3.5 rows extended (migration 0004) with narrative
           purpose, location, visual/camera direction, characters, audio and
           required-asset descriptors
  shots    per-scene shot units carrying the production route assignment
  references  character / environment / visual-style / asset references
           (content_references table)

Deterministic rules:
- one scene row per script scene (sequence preserved);
- shots per scene = clamp(round(scene_seconds / profile shots target),
  shots.min, shots.max), durations split evenly with rounding drift placed
  on the last shot (scene total is preserved exactly);
- every shot starts on the profile's default_route (VS-1: flow_assisted);
- characters appear only when the profile allows/requires them - a faceless
  or explainer breakdown legitimately has none.

Reference modes: `asset` references point at registered M1 assets
(resolved by the manifest validator); `logical` references carry labels for
the deferred Character Registry (M3) - we deliberately do NOT invent
character-management functionality; the integration surface is the
content_references table plus these two modes.
"""
from __future__ import annotations

import json
import sqlite3

from avp import errors
from avp.content.routes import RouteRegistry, new_reference_id, new_shot_id
from avp.content.scripts import ScriptsRepo
from avp.db import utc_now_iso
from avp.events import record_event
from avp.ids import new_id
from avp.logging_setup import get_logger, log
from avp.repos import AssetsRepo
from avp.storage import StorageBackend

log_ = get_logger("avp.content.breakdown")

BREAKDOWN_STATES = {"SCRIPT_READY", "PLANNING"}
REFERENCE_KINDS = {"CHARACTER", "CHARACTER_VERSION", "SCENE_IMAGE",
                   "ENVIRONMENT", "VISUAL_STYLE", "ASSET", "OTHER"}
ASSET_BACKED_KINDS = {"SCENE_IMAGE", "ASSET"}
IMPORTED_SOURCE_TYPES = {"external_import", "flow_manual"}


class SceneBreakdownRepo:
    def __init__(self, conn: sqlite3.Connection, storage: StorageBackend):
        self.conn = conn
        self.storage = storage
        self.scripts = ScriptsRepo(conn, storage)
        from avp.providers.registry import ProviderRegistry
        self.routes = RouteRegistry(providers=ProviderRegistry())
        self.assets = AssetsRepo(conn, storage)

    # -- conversion ----------------------------------------------------------
    def build_from_script(self, job_id: str, script_id: str | None = None) -> dict:
        job = self._job(job_id)
        if job["current_state"] not in BREAKDOWN_STATES:
            raise errors.ContentStateError(
                f"scene breakdown runs in {sorted(BREAKDOWN_STATES)};"
                f" job is in {job['current_state']}",
                job_id=job_id, current_state=job["current_state"])
        script = (self.scripts.get(job_id, script_id) if script_id
                  else self.scripts.approved(job_id))
        if script is None:
            raise errors.InvalidStateValueError(
                "scene breakdown requires an APPROVED script version;"
                " approve a script first",
                job_id=job_id)
        if not script["approved"]:
            raise errors.InvalidStateValueError(
                f"script {script['script_id']} (v{script['version']}) is not"
                " approved; approve it before breakdown",
                object_type="script", object_id=script["script_id"])

        profile = self._profile(job["profile_id"], job["profile_version"])
        definition = profile["definition"]
        sc = definition["scene_composition"]
        sps = sc["shots_per_scene"]

        breakdown_id = new_id("brk")
        now = utc_now_iso()
        created_scenes, created_shots = [], []

        for seq, ssc in enumerate(script["content"]["scenes"], start=1):
            scene_id = new_id("scene")
            scene_seconds = float(ssc["estimated_duration_seconds"] or 0)
            n_shots = self._shot_count(scene_seconds, sps)
            shot_seconds = self._split_evenly(scene_seconds, n_shots)
            dialogue_payload = {"dialogue": ssc.get("dialogue") or [],
                                "narration": ssc.get("narration")}
            self.conn.execute(
                "INSERT INTO scenes (scene_id, job_id, manifest_version, sequence,"
                " description, duration_seconds, dialogue_json, created_at,"
                " updated_at, breakdown_id, script_version_id, title,"
                " narrative_purpose, location, visual_direction, camera_direction,"
                " characters_json, audio_json, required_assets_json)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (scene_id, job_id, None, seq, ssc["description"], scene_seconds,
                 json.dumps(dialogue_payload, ensure_ascii=False), now, now,
                 breakdown_id, script["script_id"],
                 ssc.get("title") or f"Scene {seq}",
                 ssc.get("narrative_purpose"), ssc.get("location"),
                 ssc.get("visual_direction"), ssc.get("camera_direction"),
                 json.dumps(ssc.get("characters") or [], ensure_ascii=False),
                 json.dumps(ssc.get("audio_requirements") or {}, ensure_ascii=False),
                 json.dumps(ssc.get("required_assets") or [], ensure_ascii=False)))
            created_scenes.append(scene_id)

            for k in range(n_shots):
                shot_id = new_shot_id()
                description = (f"{ssc['description']} - shot {k+1}/{n_shots}")
                self.conn.execute(
                    "INSERT INTO shots (shot_id, job_id, scene_id, breakdown_id,"
                    " sequence, description, route_id, route_config_json,"
                    " required_assets_json, estimated_duration_seconds,"
                    " created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (shot_id, job_id, scene_id, breakdown_id, k + 1, description,
                     definition["default_route"], json.dumps({}), json.dumps([]),
                     shot_seconds[k], now, now))
                created_shots.append(shot_id)

            # references (logical): characters (only when the format uses them)
            for char in (ssc.get("characters") or []):
                self.add_reference(job_id, reference_kind="CHARACTER",
                                   scene_id=scene_id, breakdown_id=breakdown_id,
                                   label=char,
                                   description="logical character reference;"
                                               " Character Registry deferred to M3")
            if ssc.get("location"):
                self.add_reference(job_id, reference_kind="ENVIRONMENT",
                                   scene_id=scene_id, breakdown_id=breakdown_id,
                                   label=ssc["location"],
                                   description="environment reference from script")
        # one breakdown-level visual style reference from the profile
        vr = definition.get("visual_requirements") or {}
        if vr.get("style"):
            self.add_reference(job_id, reference_kind="VISUAL_STYLE",
                               breakdown_id=breakdown_id, label=vr["style"],
                               description="visual style from production profile")

        record_event(self.conn, operation="scene_breakdown", outcome="SUCCEEDED",
                     job_id=job_id,
                     detail={"breakdown_id": breakdown_id,
                             "script_id": script["script_id"],
                             "script_version": script["version"],
                             "scenes": len(created_scenes),
                             "shots": len(created_shots)})
        log(log_, 20, "scene breakdown built", job_id=job_id,
            scenes=len(created_scenes), shots=len(created_shots))
        return self.get_latest(job_id)

    # -- retrieval -----------------------------------------------------------
    def latest_breakdown_id(self, job_id: str) -> str | None:
        row = self.conn.execute(
            "SELECT breakdown_id, MAX(created_at) FROM scenes WHERE job_id=?"
            " AND breakdown_id IS NOT NULL", (job_id,)).fetchone()
        return row["breakdown_id"] if row and row["breakdown_id"] else None

    def get_latest(self, job_id: str) -> dict | None:
        """Latest breakdown for the job: scenes with their shots and refs."""
        breakdown_id = self.latest_breakdown_id(job_id)
        if breakdown_id is None:
            return None
        rows = self.conn.execute(
            "SELECT * FROM scenes WHERE job_id=? AND breakdown_id=?"
            " ORDER BY sequence", (job_id, breakdown_id)).fetchall()
        scenes = []
        for r in rows:
            s = dict(r)
            for key in ("dialogue_json", "characters_json", "audio_json",
                        "required_assets_json"):
                s[key] = json.loads(s[key]) if s.get(key) else None
            shots = [self._shot_dict(sr) for sr in self.conn.execute(
                "SELECT * FROM shots WHERE scene_id=? ORDER BY sequence",
                (s["scene_id"],)).fetchall()]
            refs = [dict(rr) for rr in self.conn.execute(
                "SELECT * FROM content_references WHERE scene_id=?",
                (s["scene_id"],)).fetchall()]
            s.update(shots=shots, references=refs)
            scenes.append(s)
        style_refs = [dict(r) for r in self.conn.execute(
            "SELECT * FROM content_references WHERE job_id=? AND breakdown_id=?"
            " AND scene_id IS NULL", (job_id, breakdown_id)).fetchall()]
        return {"breakdown_id": breakdown_id, "job_id": job_id,
                "scenes": scenes, "breakdown_references": style_refs}

    def get_scene(self, scene_id: str) -> dict:
        row = self.conn.execute("SELECT * FROM scenes WHERE scene_id=?",
                                (scene_id,)).fetchone()
        if row is None:
            raise errors.NotFoundError(f"scene {scene_id!r} not found")
        s = dict(row)
        s["shots"] = [self._shot_dict(sr) for sr in self.conn.execute(
            "SELECT * FROM shots WHERE scene_id=? ORDER BY sequence",
            (scene_id,)).fetchall()]
        return s

    def get_shot(self, shot_id: str) -> dict:
        row = self.conn.execute("SELECT * FROM shots WHERE shot_id=?",
                                (shot_id,)).fetchone()
        if row is None:
            raise errors.NotFoundError(f"shot {shot_id!r} not found")
        return self._shot_dict(row)

    # -- route assignment (per-shot, configurable) ----------------------------
    def assign_route(self, shot_id: str, route_id: str,
                     route_config: dict | None = None) -> dict:
        shot = self.get_shot(shot_id)
        job = self._job(shot["job_id"])
        profile = self._profile(job["profile_id"], job["profile_version"])
        assignment = self.routes.validate_assignment(
            route_id, route_config,
            allowed_routes=profile["definition"]["allowed_routes"])
        old = shot["route_id"]
        self.conn.execute(
            "UPDATE shots SET route_id=?, route_config_json=?, updated_at=?"
            " WHERE shot_id=?",
            (route_id, json.dumps(assignment.get("config", {}), ensure_ascii=False),
             utc_now_iso(), shot_id))
        record_event(self.conn, operation="route_assign", outcome="SUCCEEDED",
                     job_id=shot["job_id"], scene_id=shot["scene_id"],
                     detail={"shot_id": shot_id, "from_route": old,
                             "to_route": route_id,
                             "provider_id": assignment.get("provider_id"),
                             "provider_connected": assignment.get("provider_connected"),
                             "note": "existing validated manifests are immutable;"
                                     " rebuild for a new manifest version (P3)"})
        log(log_, 20, "route assigned", job_id=shot["job_id"], shot_id=shot_id,
            route=route_id)
        return self.get_shot(shot_id)

    # -- references -----------------------------------------------------------
    def add_reference(self, job_id: str, *, reference_kind: str,
                      scene_id: str | None = None, shot_id: str | None = None,
                      breakdown_id: str | None = None, asset_id: str | None = None,
                      character_id: str | None = None,
                      character_version_id: str | None = None,
                      label: str | None = None, description: str | None = None) -> dict:
        self._job(job_id)
        if reference_kind not in REFERENCE_KINDS:
            raise errors.InvalidStateValueError(
                f"reference_kind must be one of {sorted(REFERENCE_KINDS)}")
        if scene_id:
            self.get_scene(scene_id)
        if shot_id:
            self.get_shot(shot_id)
        mode = "asset" if asset_id else "logical"
        if mode == "asset":
            asset = self.assets.get(asset_id)  # NotFound if unknown
            if asset.get("job_id") not in (None, job_id):
                raise errors.InvalidStateValueError(
                    f"asset {asset_id} belongs to job {asset.get('job_id')},"
                    f" not {job_id}", object_type="asset", object_id=asset_id)
            if reference_kind in ASSET_BACKED_KINDS and asset.get("superseded_by"):
                raise errors.InvalidStateValueError(
                    f"asset {asset_id} is superseded by {asset['superseded_by']};"
                    " reference the surviving asset",
                    object_type="asset", object_id=asset_id)
        if mode == "logical" and reference_kind in ASSET_BACKED_KINDS:
            raise errors.InvalidStateValueError(
                f"reference_kind {reference_kind} requires asset_id")
        ref_id = new_reference_id()
        self.conn.execute(
            "INSERT INTO content_references (reference_id, job_id, scene_id,"
            " shot_id, breakdown_id, reference_kind, ref_mode, asset_id,"
            " character_id, character_version_id, label, description, created_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (ref_id, job_id, scene_id, shot_id, breakdown_id, reference_kind,
             mode, asset_id, character_id, character_version_id, label,
             description, utc_now_iso()))
        record_event(self.conn, operation="reference_add", outcome="SUCCEEDED",
                     job_id=job_id, scene_id=scene_id, asset_id=asset_id,
                     detail={"reference_id": ref_id, "kind": reference_kind,
                             "mode": mode})
        return dict(self.conn.execute(
            "SELECT * FROM content_references WHERE reference_id=?",
            (ref_id,)).fetchone())

    def list_references(self, job_id: str, reference_kind: str | None = None) -> list[dict]:
        self._job(job_id)
        q = "SELECT * FROM content_references WHERE job_id=?"
        params: list = [job_id]
        if reference_kind:
            if reference_kind not in REFERENCE_KINDS:
                raise errors.InvalidStateValueError(
                    f"reference_kind must be one of {sorted(REFERENCE_KINDS)}")
            q += " AND reference_kind=?"
            params.append(reference_kind)
        return [dict(r) for r in self.conn.execute(
            q + " ORDER BY created_at", params).fetchall()]

    # -- helpers ---------------------------------------------------------------
    def imported_asset_count(self, job_id: str, scene_id: str | None,
                             shot_required_asset_ids: list[str]) -> int:
        """Count IMPORTED assets backing a shot (its explicit required asset
        references plus scene-level imported references)."""
        ids = list(shot_required_asset_ids)
        if scene_id:
            rows = self.conn.execute(
                "SELECT asset_id FROM content_references WHERE scene_id=?"
                " AND reference_kind IN ('SCENE_IMAGE','ASSET')", (scene_id,)).fetchall()
            ids += [r["asset_id"] for r in rows if r["asset_id"]]
        count = 0
        for aid in ids:
            row = self.conn.execute(
                "SELECT source_type, superseded_by FROM assets WHERE asset_id=?",
                (aid,)).fetchone()
            if row and row["source_type"] in IMPORTED_SOURCE_TYPES \
                    and not row["superseded_by"]:
                count += 1
        return count

    @staticmethod
    def _shot_dict(row) -> dict:
        d = dict(row)
        d["route_config"] = json.loads(d.pop("route_config_json") or "{}")
        d["required_assets"] = json.loads(d.pop("required_assets_json") or "[]")
        return d

    def _job(self, job_id: str) -> dict:
        row = self.conn.execute("SELECT * FROM production_jobs WHERE job_id=?",
                                (job_id,)).fetchone()
        if row is None:
            raise errors.NotFoundError(f"job {job_id!r} not found")
        return dict(row)

    def _profile(self, profile_id: str, version: int) -> dict:
        from avp.content.profiles import ProfileRegistry
        return ProfileRegistry(self.conn).get_pinned(profile_id, version)

    @staticmethod
    def _shot_count(scene_seconds: float, sps: dict) -> int:
        target = float(sps.get("target_seconds") or scene_seconds or 1)
        raw = round(scene_seconds / target) if target > 0 else 1
        return max(int(sps.get("min", 1)), min(int(raw or 1), int(sps.get("max", 8))))

    @staticmethod
    def _split_evenly(total: float, n: int) -> list[float]:
        if n <= 0:
            return []
        base = round(total / n, 1)
        out = [base] * n
        out[-1] = round(out[-1] + (round(total, 1) - round(base * n, 1)), 1)
        return out
