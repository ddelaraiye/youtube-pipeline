"""Production manifest v1: builder + validator (M2 directive §G/§H).

The manifest is the central assembly contract: a versioned, machine-readable,
SELF-CONTAINED document connecting production job, idea, production profile,
script version, scenes/shots, character + scene references, per-shot
production routes, required assets, dependencies and render requirements.

Properties delivered here:
- versioned + immutable (ManifestsRepo versions; sha256 content hash);
- reproducible (content carries `reproducibility.inputs_hash`; the same
  inputs produce the same bytes - no volatile timestamps inside content);
- independently inspectable (the validator works on the document itself,
  resolving asset/profile/script references through the M1 repos);
- gating (directive §H): an invalid manifest can never be marked validated /
  production-ready. Validation errors are actionable - code, severity,
  object_type, object_id, field, message, fix.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3

from avp import errors
from avp.content.breakdown import IMPORTED_SOURCE_TYPES, SceneBreakdownRepo
from avp.content.ideas import IdeasRepo
from avp.content.profiles import ProfileRegistry
from avp.content.routes import RouteRegistry
from avp.content.scripts import ScriptsRepo
from avp.db import utc_now_iso
from avp.events import record_event
from avp.ids import new_id
from avp.logging_setup import get_logger, log
from avp.providers.registry import ProviderRegistry
from avp.repos import AssetsRepo, JobsRepo, ManifestsRepo
from avp.storage import StorageBackend

log_ = get_logger("avp.content.manifest")

MANIFEST_SCHEMA_VERSION = "1.0"
MANIFEST_BUILD_STATES = {"SCRIPT_READY", "PLANNING"}
DURATION_TOLERANCE_SECONDS = 1.0
SCRIPT_DURATION_DIVERGENCE = 0.20


def _canonical(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"))


class ManifestBuilder:
    def __init__(self, conn: sqlite3.Connection, storage: StorageBackend):
        self.conn = conn
        self.storage = storage
        self.jobs = JobsRepo(conn)
        self.ideas = IdeasRepo(conn)
        self.profiles = ProfileRegistry(conn)
        self.scripts = ScriptsRepo(conn, storage)
        self.breakdown = SceneBreakdownRepo(conn, storage)
        self.assets = AssetsRepo(conn, storage)
        self.manifests = ManifestsRepo(conn, storage)
        self.routes = RouteRegistry(providers=ProviderRegistry())
        # M3: registry-backed character references resolve against the
        # Character Registry (exact versions, freeze rule honoured)
        from avp.creative.characters import CharacterRegistry
        self.characters = CharacterRegistry(conn)

    # -- build ---------------------------------------------------------------
    def build(self, job_id: str) -> dict:
        job = self.jobs.get(job_id)
        if job["current_state"] not in MANIFEST_BUILD_STATES:
            raise errors.ContentStateError(
                f"manifests are built in {sorted(MANIFEST_BUILD_STATES)};"
                f" job is in {job['current_state']}",
                job_id=job_id, current_state=job["current_state"])
        script = self.scripts.approved(job_id)
        if script is None:
            raise errors.InvalidStateValueError(
                "manifest build requires an approved script version",
                job_id=job_id)
        bd = self.breakdown.get_latest(job_id)
        if bd is None:
            raise errors.InvalidStateValueError(
                "manifest build requires a scene breakdown", job_id=job_id)

        idea = (self.ideas.get(job["idea_id"]) if job.get("idea_id") else None)
        profile = self.profiles.get_pinned(job["profile_id"], job["profile_version"])
        definition = profile["definition"]

        # M3 freeze rule (DATA_MODEL §3.7): registry-backed character
        # versions referenced by this job freeze BEFORE assembly so the
        # resolved blocks are stable across rebuilds (byte-reproducible)
        self._freeze_job_character_versions(job_id)

        # precompute identity so the document can carry it (reproducible)
        row = self.conn.execute(
            "SELECT COALESCE(MAX(version),0)+1 AS v FROM manifests WHERE job_id=?",
            (job_id,)).fetchone()
        version = row["v"]
        manifest_id = new_id("man")

        inputs_hash = self._inputs_hash(job, idea, profile, script, bd)
        content = self._assemble(job_id, job, idea, profile, script, bd,
                                 manifest_id, version, inputs_hash)

        record = self.manifests.create(job_id, content, manifest_id=manifest_id)
        # link the normalized breakdown rows to this manifest version
        self.conn.execute(
            "UPDATE scenes SET manifest_version=?, updated_at=? WHERE job_id=?"
            " AND breakdown_id=?",
            (version, utc_now_iso(), job_id, bd["breakdown_id"]))
        record_event(self.conn, operation="manifest_build", outcome="SUCCEEDED",
                     job_id=job_id,
                     detail={"manifest_id": manifest_id, "version": version,
                             "breakdown_id": bd["breakdown_id"],
                             "script_version": script["version"],
                             "inputs_hash": inputs_hash})
        return {"manifest": record, "content": content}

    def _freeze_job_character_versions(self, job_id: str) -> None:
        """Freeze every registry-backed CHARACTER_VERSION reference of the
        job before assembly (deterministic resolved blocks)."""
        rows = self.conn.execute(
            "SELECT DISTINCT character_version_id FROM content_references"
            " WHERE job_id=? AND reference_kind='CHARACTER_VERSION'"
            " AND character_version_id IS NOT NULL", (job_id,)).fetchall()
        for r in rows:
            try:
                self.characters.freeze_if_referenced(
                    r["character_version_id"],
                    reason=f"referenced by job {job_id} manifest build")
            except errors.NotFoundError:
                continue  # unknown version -> surfaced by the validator

    def _assemble(self, job_id, job, idea, profile, script, bd,
                  manifest_id, version, inputs_hash) -> dict:
        definition = profile["definition"]
        scenes_out = []
        for scene in bd["scenes"]:
            shots_out = []
            for shot in scene["shots"]:
                assignment = self.routes.validate_assignment(
                    shot["route_id"], shot["route_config"],
                    allowed_routes=definition["allowed_routes"])
                route_block = {
                    "route_id": shot["route_id"],
                    "execution": assignment["execution"],
                    "config": assignment.get("config", {}),
                }
                if assignment.get("provider_id"):
                    route_block.update(
                        provider_id=assignment["provider_id"],
                        provider_operation=assignment["provider_operation"],
                        provider_connected=assignment.get("provider_connected"),
                        provider_paid=assignment.get("provider_paid"))
                shots_out.append({
                    "shot_id": shot["shot_id"],
                    "sequence": shot["sequence"],
                    "description": shot["description"],
                    "route": route_block,
                    "required_assets": self._resolve_assets(job_id, shot["required_assets"]),
                    "estimated_duration_seconds": shot["estimated_duration_seconds"],
                })
            scene_refs = [self._reference_block(r) for r in scene["references"]]
            dialogue = scene.get("dialogue_json") or {}
            scenes_out.append({
                "scene_id": scene["scene_id"],
                "sequence": scene["sequence"],
                "title": scene.get("title"),
                "narrative_purpose": scene.get("narrative_purpose"),
                "description": scene["description"],
                "location": scene.get("location"),
                "visual_direction": scene.get("visual_direction"),
                "camera_direction": scene.get("camera_direction"),
                "characters": scene.get("characters_json") or [],
                "dialogue": dialogue.get("dialogue") or [],
                "narration": dialogue.get("narration"),
                "audio_requirements": scene.get("audio_json") or {},
                "required_assets": self._resolve_assets(
                    job_id, scene.get("required_assets_json") or []),
                "references": scene_refs,
                "estimated_duration_seconds": scene["duration_seconds"],
                "shots": shots_out,
            })

        # character/version references used anywhere (registry integration surface)
        character_refs = [self._reference_block(r) for r in
                          self.breakdown.list_references(job_id, "CHARACTER")]
        character_version_refs = [self._reference_block(r) for r in
                                  self.breakdown.list_references(job_id, "CHARACTER_VERSION")]
        scene_image_refs = [self._reference_block(r) for r in
                            self.breakdown.list_references(job_id, "SCENE_IMAGE")]

        total = round(sum(s["estimated_duration_seconds"] for s in scenes_out), 1)
        asset_dep_rows = []
        for s in scenes_out:
            for ra in s["required_assets"]:
                asset_dep_rows += self._asset_dependency_rows(ra["asset_id"])
        dependencies = [
            {"kind": "PROFILE", "ref": f"{profile['profile_id']}@{profile['version']}"},
            {"kind": "SCRIPT_VERSION", "ref": f"{script['script_id']}@{script['version']}",
             "content_hash": script["content_hash"]},
            {"kind": "BREAKDOWN", "ref": bd["breakdown_id"]},
        ]
        if idea:
            dependencies.append({"kind": "IDEA", "ref": idea["idea_id"]})
        for s in scenes_out:
            for ra in s["required_assets"]:
                dependencies.append({"kind": "ASSET", "ref": ra["asset_id"],
                                     "sha256": ra["sha256"]})
        dependencies += asset_dep_rows

        return {
            "manifest_schema_version": MANIFEST_SCHEMA_VERSION,
            "manifest_id": manifest_id,
            "version": version,
            "job": {"job_id": job_id, "title": job["title"],
                    "channel_id": job["channel_id"],
                    "current_state": job["current_state"]},
            "idea": (None if idea is None else {
                "idea_id": idea["idea_id"], "title": idea["title"],
                "intended_audience": idea["intended_audience"],
                "language": idea["language"],
                "target_duration_seconds": idea["target_duration_seconds"],
            }),
            "profile": {
                "profile_id": profile["profile_id"],
                "version": profile["version"],
                "name": profile["name"],
                "aspect_ratio": definition["aspect_ratio"],
                "resolution": definition["resolution"],
                "fps": definition["fps"],
                "duration_constraints": definition["duration_constraints"],
                "scene_composition": definition["scene_composition"],
                "default_route": definition["default_route"],
                "allowed_routes": definition["allowed_routes"],
            },
            "script": {
                "script_id": script["script_id"],
                "version": script["version"],
                "source": script["source"],
                "approved": bool(script["approved"]),
                "content_hash": script["content_hash"],
                "estimated_duration_seconds":
                    script["content"]["estimated_duration_seconds"],
            },
            "breakdown_id": bd["breakdown_id"],
            "scenes": scenes_out,
            "character_references": character_refs,
            "character_version_references": character_version_refs,
            "scene_references": scene_image_refs,
            "dependencies": dependencies,
            "render_requirements": {
                "aspect_ratio": definition["aspect_ratio"],
                "resolution": definition["resolution"],
                "fps": definition["fps"],
                "subtitle_requirements": definition["subtitle_requirements"],
                "audio_requirements": definition["audio_requirements"],
                "qa_requirements": definition["qa_requirements"],
            },
            "totals": {"scenes": len(scenes_out),
                       "shots": sum(len(s["shots"]) for s in scenes_out),
                       "estimated_duration_seconds": total},
            "reproducibility": {"inputs_hash": inputs_hash,
                                "builder": "m2_manifest_builder",
                                "built_at_state": job["current_state"]},
        }

    def _resolve_assets(self, job_id: str, required: list) -> list[dict]:
        out = []
        for item in required or []:
            asset_id = item.get("asset_id") if isinstance(item, dict) else item
            if not asset_id:
                continue
            asset = self.assets.get(asset_id)  # raises NotFound -> surfaced by validator
            out.append({"asset_id": asset["asset_id"], "asset_type": asset["asset_type"],
                        "sha256": asset["sha256"], "storage_uri": asset["storage_uri"],
                        "source_type": asset["source_type"],
                        "superseded_by": asset.get("superseded_by")})
        return out

    def _reference_block(self, ref_row: dict) -> dict:
        block = {k: ref_row.get(k) for k in
                 ("reference_id", "reference_kind", "ref_mode", "asset_id",
                  "character_id", "character_version_id", "label", "description")}
        # M3: resolve registry-backed character-version references to the
        # EXACT version row (directive §8: manifests pin exact versions and
        # never silently inherit later revisions - the resolved block is a
        # frozen snapshot inside the immutable manifest document)
        cv_id = block.get("character_version_id")
        if cv_id and ref_row.get("reference_kind") in ("CHARACTER_VERSION",):
            try:
                v = self.characters.get_version(cv_id)
            except errors.NotFoundError:
                return block
            block["resolved"] = {
                "character_id": v["character_id"],
                "character_version": v["version"],
                "status": v["status"],
                "voice_profile_id": v.get("voice_profile_id"),
                "visual_identity": v.get("visual_identity"),
                "continuity_rules": v.get("continuity_rules"),
                "approved_reference_ids": v.get("approved_reference_ids") or [],
            }
            block["character_name"] = self._character_name(v["character_id"])
            # freeze rule (DATA_MODEL §3.7): a version referenced by a
            # manifest becomes frozen - later revisions are new versions
            self.characters.freeze_if_referenced(
                cv_id, reason=f"referenced by manifest {ref_row.get('reference_id')}")
        return block

    def _character_name(self, character_id: str) -> str | None:
        row = self.conn.execute("SELECT name FROM characters WHERE character_id=?",
                                (character_id,)).fetchone()
        return row["name"] if row else None

    def _asset_dependency_rows(self, asset_id: str) -> list[dict]:
        rows = self.conn.execute(
            "SELECT depends_on_kind, depends_on_ref FROM asset_dependencies"
            " WHERE asset_id=?", (asset_id,)).fetchall()
        return [{"kind": r["depends_on_kind"], "ref": r["depends_on_ref"],
                 "via_asset": asset_id} for r in rows]

    def _inputs_hash(self, job, idea, profile, script, bd) -> str:
        basis = {
            "job_id": job["job_id"],
            "idea_id": job.get("idea_id"),
            "profile": f"{profile['profile_id']}@{profile['version']}",
            "script": f"{script['script_id']}@{script['version']}",
            "script_hash": script["content_hash"],
            "breakdown_id": bd["breakdown_id"],
            "shots": [
                {"scene_id": s["scene_id"], "sequence": sh["sequence"],
                 "route_id": sh["route_id"],
                 "route_config": sh["route_config"],
                 "required_assets": sh["required_assets"],
                 "seconds": sh["estimated_duration_seconds"]}
                for s in bd["scenes"] for sh in s["shots"]
            ],
        }
        return hashlib.sha256(_canonical(basis).encode()).hexdigest()


class ManifestValidator:
    """Directive §H checks. Errors are actionable dicts:
    {code, severity, object_type, object_id, field, message, fix}."""

    def __init__(self, conn: sqlite3.Connection, storage: StorageBackend):
        self.conn = conn
        self.storage = storage
        self.jobs = JobsRepo(conn)
        self.ideas = IdeasRepo(conn)
        self.profiles = ProfileRegistry(conn)
        self.scripts = ScriptsRepo(conn, storage)
        self.assets = AssetsRepo(conn, storage)
        self.routes = RouteRegistry(providers=ProviderRegistry())

    # -- helpers ---------------------------------------------------------------
    @staticmethod
    def _err(code: str, *, object_type: str, object_id, field: str,
             message: str, fix: str, severity: str = "error") -> dict:
        return {"code": code, "severity": severity, "object_type": object_type,
                "object_id": object_id, "field": field, "message": message,
                "fix": fix}

    def validate_document(self, content: dict) -> dict:
        errs: list[dict] = []
        warn: list[dict] = []
        blockers: list[dict] = []

        # 1) required fields ---------------------------------------------------
        for key in ("manifest_schema_version", "manifest_id", "version", "job",
                    "profile", "script", "scenes", "totals",
                    "render_requirements", "dependencies"):
            if content.get(key) in (None, "", [], {}):
                errs.append(self._err(
                    "MANIFEST_FIELD_MISSING", object_type="manifest",
                    object_id=content.get("manifest_id"), field=key,
                    message=f"manifest field {key!r} is required",
                    fix="rebuild the manifest via POST /jobs/{id}/manifest/build"))
        if content.get("manifest_schema_version") != MANIFEST_SCHEMA_VERSION:
            errs.append(self._err(
                "VERSION_INCONSISTENT", object_type="manifest",
                object_id=content.get("manifest_id"),
                field="manifest_schema_version",
                message=f"manifest_schema_version must be {MANIFEST_SCHEMA_VERSION!r}",
                fix="rebuild with the current builder"))

        job_id = (content.get("job") or {}).get("job_id")
        scenes = content.get("scenes") or []

        # 2) job / idea / profile / script relationships ------------------------
        job = None
        if job_id:
            try:
                job = self.jobs.get(job_id)
            except errors.NotFoundError:
                errs.append(self._err(
                    "JOB_NOT_FOUND", object_type="manifest",
                    object_id=content.get("manifest_id"), field="job.job_id",
                    message=f"job {job_id!r} does not exist",
                    fix="reference an existing production job"))
        if job and job.get("idea_id"):
            try:
                self.ideas.get(job["idea_id"])
            except errors.NotFoundError:
                errs.append(self._err(
                    "IDEA_NOT_FOUND", object_type="job", object_id=job_id,
                    field="idea_id", message=f"idea {job['idea_id']!r} missing",
                    fix="re-register the idea or clear the job's idea link"))

        prof_block = content.get("profile") or {}
        if prof_block:
            try:
                profile = self.profiles.get_pinned(
                    prof_block.get("profile_id"), prof_block.get("version"))
                if job and (job["profile_id"] != prof_block.get("profile_id")
                            or job["profile_version"] != prof_block.get("version")):
                    errs.append(self._err(
                        "PROFILE_JOB_MISMATCH", object_type="manifest",
                        object_id=content.get("manifest_id"),
                        field="profile.profile_id",
                        message="manifest profile does not match the job's"
                                " pinned profile version",
                        fix="rebuild the manifest"))
            except errors.NotFoundError:
                errs.append(self._err(
                    "PROFILE_NOT_FOUND", object_type="manifest",
                    object_id=content.get("manifest_id"), field="profile.profile_id",
                    message=f"profile {prof_block.get('profile_id')!r}@"
                            f"{prof_block.get('version')} does not exist",
                    fix="pin an existing profile version"))
                profile = None
        else:
            profile = None

        script_block = content.get("script") or {}
        script_row = None
        if job_id and script_block.get("script_id"):
            try:
                script_row = self.scripts.get(job_id, script_block["script_id"])
                if script_row["version"] != script_block.get("version"):
                    errs.append(self._err(
                        "SCRIPT_VERSION_MISMATCH", object_type="script",
                        object_id=script_block["script_id"], field="script.version",
                        message=f"manifest pins script v{script_block.get('version')}"
                                f" but the stored row is v{script_row['version']}",
                        fix="rebuild the manifest"))
                if script_row["content_hash"] != script_block.get("content_hash"):
                    errs.append(self._err(
                        "SCRIPT_HASH_MISMATCH", object_type="script",
                        object_id=script_block["script_id"], field="script.content_hash",
                        message="pinned script content hash does not match storage",
                        fix="rebuild the manifest"))
                if not script_row["approved"]:
                    errs.append(self._err(
                        "SCRIPT_NOT_APPROVED", object_type="script",
                        object_id=script_block["script_id"], field="script.approved",
                        message="the pinned script version is not approved",
                        fix="approve the script, then rebuild"))
            except errors.NotFoundError:
                errs.append(self._err(
                    "SCRIPT_NOT_FOUND", object_type="manifest",
                    object_id=content.get("manifest_id"), field="script.script_id",
                    message=f"script {script_block.get('script_id')!r} not found"
                            f" for job {job_id!r}",
                    fix="pin an existing script version"))
        elif job_id:
            errs.append(self._err(
                "MANIFEST_FIELD_MISSING", object_type="manifest",
                object_id=content.get("manifest_id"), field="script.script_id",
                message="manifest must pin a script version",
                fix="rebuild the manifest"))

        # 3) unique scene / shot identifiers + sequence -------------------------
        scene_ids, shot_ids = set(), set()
        for sc in scenes:
            sid = sc.get("scene_id")
            if sid in scene_ids:
                errs.append(self._err(
                    "SCENE_DUPLICATE_ID", object_type="scene", object_id=sid,
                    field="scene_id", message=f"scene_id {sid!r} is not unique",
                    fix="rebuild the breakdown"))
            scene_ids.add(sid)
            if not sc.get("scene_id") or sc.get("estimated_duration_seconds") is None:
                errs.append(self._err(
                    "SCENE_FIELD_MISSING", object_type="scene", object_id=sid,
                    field="scene_id/estimated_duration_seconds",
                    message="every scene needs scene_id and estimated_duration_seconds",
                    fix="rebuild the breakdown"))
            for shot in sc.get("shots") or []:
                shid = shot.get("shot_id")
                if shid in shot_ids:
                    errs.append(self._err(
                        "SHOT_DUPLICATE_ID", object_type="shot", object_id=shid,
                        field="shot_id", message=f"shot_id {shid!r} is not unique",
                        fix="rebuild the breakdown"))
                shot_ids.add(shid)
        seqs = [sc.get("sequence") for sc in scenes]
        if seqs and sorted(filter(None, seqs)) != list(range(1, len(seqs) + 1)):
            warn.append(self._err(
                "SCENE_SEQUENCE_GAP", object_type="manifest",
                object_id=content.get("manifest_id"), field="scenes[].sequence",
                message="scene sequences are not contiguous from 1",
                fix="rebuild the breakdown", severity="warning"))

        # 4) duration consistency ----------------------------------------------
        for sc in scenes:
            shot_total = round(sum(float(sh.get("estimated_duration_seconds") or 0)
                                   for sh in sc.get("shots") or []), 1)
            scene_total = round(float(sc.get("estimated_duration_seconds") or 0), 1)
            if abs(shot_total - scene_total) > DURATION_TOLERANCE_SECONDS:
                errs.append(self._err(
                    "DURATION_MISMATCH", object_type="scene",
                    object_id=sc.get("scene_id"), field="estimated_duration_seconds",
                    message=f"shots sum to {shot_total}s but the scene targets"
                            f" {scene_total}s",
                    fix="re-shoot the breakdown durations (rebuild)"))
        totals = content.get("totals") or {}
        scene_sum = round(sum(float(sc.get("estimated_duration_seconds") or 0)
                              for sc in scenes), 1)
        if abs(float(totals.get("estimated_duration_seconds") or -1) - scene_sum) \
                > DURATION_TOLERANCE_SECONDS:
            errs.append(self._err(
                "TOTALS_MISMATCH", object_type="manifest",
                object_id=content.get("manifest_id"), field="totals",
                message=f"totals.estimated_duration_seconds="
                        f"{totals.get('estimated_duration_seconds')} but scenes"
                        f" sum to {scene_sum}s",
                fix="rebuild the manifest"))
        if profile and scenes:
            dc = profile["definition"]["duration_constraints"]
            if not (dc["min_seconds"] <= scene_sum <= dc["max_seconds"]):
                errs.append(self._err(
                    "DURATION_OUT_OF_PROFILE", object_type="manifest",
                    object_id=content.get("manifest_id"), field="totals",
                    message=f"total duration {scene_sum}s is outside profile"
                            f" constraints {dc['min_seconds']}-{dc['max_seconds']}s",
                    fix="adjust the idea target duration or the profile version"))
        if script_row and scenes and totals.get("estimated_duration_seconds"):
            est = float(script_row["content"].get("estimated_duration_seconds")
                        or 0)
            if est and abs(est - scene_sum) / max(est, 1) > SCRIPT_DURATION_DIVERGENCE:
                warn.append(self._err(
                    "SCRIPT_DURATION_DIVERGENCE", object_type="manifest",
                    object_id=content.get("manifest_id"), field="totals",
                    message=f"script estimate {est}s diverges >20% from"
                            f" breakdown total {scene_sum}s",
                    fix="review the script or the breakdown", severity="warning"))

        # 5) required asset references ------------------------------------------
        referenced_assets: list[str] = []
        for sc in scenes:
            for ra in (sc.get("required_assets") or []):
                referenced_assets.append(ra.get("asset_id"))
            for shot in sc.get("shots") or []:
                for ra in (shot.get("required_assets") or []):
                    referenced_assets.append(ra.get("asset_id"))
        for aid in filter(None, referenced_assets):
            try:
                asset = self.assets.get(aid)
                if asset.get("superseded_by"):
                    errs.append(self._err(
                        "ASSET_SUPERSEDED", object_type="asset", object_id=aid,
                        field="required_assets.asset_id",
                        message=f"asset {aid} was superseded by"
                                f" {asset['superseded_by']}",
                        fix="reference the surviving asset and rebuild"))
                if job and asset.get("job_id") not in (None, job_id):
                    errs.append(self._err(
                        "ASSET_JOB_MISMATCH", object_type="asset", object_id=aid,
                        field="required_assets.asset_id",
                        message=f"asset {aid} belongs to another job",
                        fix="remove the reference or move the asset"))
            except errors.NotFoundError:
                errs.append(self._err(
                    "ASSET_NOT_FOUND", object_type="asset", object_id=aid,
                    field="required_assets.asset_id",
                    message=f"asset {aid!r} is not registered",
                    fix="register the asset or drop the reference"))

        # 5b) character-version references resolve EXACTLY (M3 directive §8):
        # a registry-backed CHARACTER_VERSION reference must name an existing
        # character version - manifests never silently inherit revisions
        cv_blocks = [r for r in (content.get("character_version_references")
                                 or [])
                     if r.get("character_version_id")]
        for sc in scenes:
            cv_blocks += [r for r in (sc.get("references") or [])
                          if r.get("reference_kind") == "CHARACTER_VERSION"
                          and r.get("character_version_id")]
        for block in cv_blocks:
            cv_id = block["character_version_id"]
            row = self.conn.execute(
                "SELECT status FROM character_versions WHERE"
                " character_version_id=?", (cv_id,)).fetchone()
            if row is None:
                errs.append(self._err(
                    "CHARACTER_VERSION_NOT_FOUND",
                    object_type="character_version", object_id=cv_id,
                    field="character_version_id",
                    message=f"character version {cv_id!r} does not exist in"
                            " the Character Registry",
                    fix="associate an existing character version or rebuild"
                        " the breakdown"))

        # 6) route assignments vs capability declarations ------------------------
        # imported-media backing is counted PER SCENE: one archival clip can
        # legitimately back every shot of its scene
        providers = ProviderRegistry()
        for sc in scenes:
            scene_imported = self._imported_asset_count(sc)
            for shot in sc.get("shots") or []:
                route = shot.get("route") or {}
                rid = route.get("route_id")
                object_id = shot.get("shot_id")
                try:
                    definition = self.routes.get(rid)
                except errors.InvalidStateValueError:
                    errs.append(self._err(
                        "ROUTE_UNKNOWN", object_type="shot", object_id=object_id,
                        field="route.route_id",
                        message=f"route {rid!r} is not a registered production route",
                        fix="assign a registered route"))
                    continue
                if profile and rid not in profile["definition"]["allowed_routes"]:
                    errs.append(self._err(
                        "ROUTE_NOT_ALLOWED_BY_PROFILE", object_type="shot",
                        object_id=object_id, field="route.route_id",
                        message=f"route {rid!r} is not allowed by profile"
                                f" {profile['profile_id']}@{profile['version']}",
                        fix="assign an allowed route or bump the profile"))
                if definition.get("requires_capability_declaration"):
                    pid = route.get("provider_id")
                    op = route.get("provider_operation")
                    decl = providers.get(pid) if pid else None
                    if decl is None:
                        errs.append(self._err(
                            "ROUTE_PROVIDER_UNDECLARED", object_type="shot",
                            object_id=object_id, field="route.provider_id",
                            message=f"provider {pid!r} is not declared in the"
                                    " provider capability registry",
                            fix="assign a declared provider lane"))
                    elif op not in decl.operations:
                        errs.append(self._err(
                            "ROUTE_OPERATION_UNDECLARED", object_type="shot",
                            object_id=object_id, field="route.provider_operation",
                            message=f"provider {pid!r} does not declare {op!r}",
                            fix="assign an operation the provider declares"))
                # production blockers (separate from schema errors)
                blockers += self.routes.production_blockers(
                    {"route_id": rid,
                     "config": route.get("config") or {},
                     "provider_id": route.get("provider_id"),
                     "provider_connected": route.get("provider_connected")},
                    imported_asset_count=scene_imported) if rid else []

        # 7) dependency integrity -----------------------------------------------
        deps = content.get("dependencies") or []
        dep_refs = {(d.get("kind"), d.get("ref")) for d in deps}
        for need_kind, need_ref in (("PROFILE", None), ("SCRIPT_VERSION", None)):
            if not any(k == need_kind for k, _ in dep_refs):
                errs.append(self._err(
                    "DEPENDENCY_MISSING", object_type="manifest",
                    object_id=content.get("manifest_id"), field="dependencies",
                    message=f"dependencies must include the {need_kind}",
                    fix="rebuild the manifest"))
        for aid in filter(None, referenced_assets):
            if not any(k == "ASSET" and r == aid for k, r in dep_refs):
                errs.append(self._err(
                    "DEPENDENCY_MISSING", object_type="manifest",
                    object_id=content.get("manifest_id"), field="dependencies",
                    message=f"referenced asset {aid} is not listed in dependencies",
                    fix="rebuild the manifest"))
        for d in deps:
            if d.get("kind") == "ASSET" and d.get("ref"):
                try:
                    self.assets.get(d["ref"])
                except errors.NotFoundError:
                    errs.append(self._err(
                        "DEPENDENCY_DANGLING", object_type="dependency",
                        object_id=d.get("ref"), field="dependencies[].ref",
                        message=f"dependency references missing asset {d['ref']!r}",
                        fix="rebuild the manifest"))

        passed = not any(e["severity"] == "error" for e in errs)
        return {"passed": passed,
                "production_ready": bool(passed and not blockers),
                "errors": errs, "warnings": warn, "blockers": blockers,
                "totals_checked": {"scenes": len(scenes),
                                   "shots": len(shot_ids),
                                   "estimated_duration_seconds": scene_sum}}

    # -- persisted-manifest entry point ---------------------------------------
    def validate_manifest(self, job_id: str, manifest_id: str) -> dict:
        record = self.manifests_for_job(job_id, manifest_id)
        raw = self.storage.read_bytes(record["content_uri"]).decode("utf-8")
        content = json.loads(raw)
        result = self.validate_document(content)
        vid = new_id("mval")
        self.conn.execute(
            "INSERT INTO manifest_validations (validation_id, job_id, manifest_id,"
            " manifest_version, passed, production_ready, errors_json,"
            " warnings_json, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (vid, job_id, manifest_id, record["version"],
             int(result["passed"]), int(result["production_ready"]),
             json.dumps(result["errors"] + result["blockers"], ensure_ascii=False),
             json.dumps(result["warnings"], ensure_ascii=False), utc_now_iso()))
        result["validation_id"] = vid
        # THE GATE: only a valid AND production-ready manifest may be marked
        # validated (directive §H: invalid manifests never become production-ready)
        if result["passed"] and result["production_ready"]:
            self.conn.execute(
                "UPDATE manifests SET validated=1 WHERE manifest_id=?",
                (manifest_id,))
            # STATE_MACHINE §3: a validated production-ready manifest completes
            # planning intake -> SCRIPT_READY -> PLANNING (recorded, like every
            # transition, with actor + reason). Rebuilds from PLANNING stay.
            job = self.jobs.get(job_id)
            if job["current_state"] == "SCRIPT_READY":
                self.jobs.transition(job_id, "PLANNING",
                                     actor="content_intelligence",
                                     reason=f"manifest {manifest_id} (v"
                                            f"{record['version']}) validated"
                                            " production-ready")
            record_event(self.conn, operation="manifest_validate",
                         outcome="SUCCEEDED", job_id=job_id,
                         detail={"manifest_id": manifest_id,
                                 "version": record["version"],
                                 "validation_id": vid})
        else:
            outcome = "FAILED" if not result["passed"] else "BYPASS_BLOCKED"
            record_event(self.conn, operation="manifest_validate",
                         outcome=outcome, job_id=job_id,
                         detail={"manifest_id": manifest_id,
                                 "version": record["version"],
                                 "validation_id": vid,
                                 "blockers": result["blockers"]})
        return result | {"manifest_id": manifest_id,
                         "manifest_version": record["version"],
                         "validated": bool(
                             result["passed"] and result["production_ready"])}

    def _imported_asset_count(self, scene: dict) -> int:
        """Count IMPORTED assets backing a SCENE: its asset-backed references
        plus every required-assets entry of the scene and its shots."""
        ids = [ra.get("asset_id") for ra in (scene.get("required_assets") or [])]
        ids += [r.get("asset_id") for r in (scene.get("references") or [])
                if r.get("reference_kind") in ("SCENE_IMAGE", "ASSET")
                and r.get("ref_mode") == "asset"]
        for shot in scene.get("shots") or []:
            ids += [ra.get("asset_id") for ra in (shot.get("required_assets") or [])]
        count = 0
        for aid in filter(None, set(ids)):
            row = self.conn.execute(
                "SELECT source_type, superseded_by FROM assets WHERE asset_id=?",
                (aid,)).fetchone()
            if row and row["source_type"] in IMPORTED_SOURCE_TYPES \
                    and not row["superseded_by"]:
                count += 1
        return count

    def manifests_for_job(self, job_id: str, manifest_id: str) -> dict:
        row = self.conn.execute(
            "SELECT * FROM manifests WHERE job_id=? AND manifest_id=?",
            (job_id, manifest_id)).fetchone()
        if row is None:
            raise errors.NotFoundError(
                f"manifest {manifest_id!r} not found for job {job_id!r}")
        return dict(row)
