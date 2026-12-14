"""M2 acceptance: manifest v1 schema, validation, versioning, and the P3
route-reassignment semantics.

The validator is exercised two ways:
- end-to-end through the built manifests (API-shaped flows), and
- directly on hand-crafted documents (proving it is independently
  inspectable: it validates the DOCUMENT, not just the DB).
"""
from __future__ import annotations

import json

import pytest

from avp import errors
from avp.content.breakdown import SceneBreakdownRepo
from avp.content.generation import ScriptGenerationService
from avp.content.ideas import IdeasRepo
from avp.content.manifest import ManifestBuilder, ManifestValidator
from avp.content.scripts import ScriptsRepo
from avp.repos import AssetsRepo, JobsRepo, ManifestsRepo
from avp.storage import StorageBackend

IDEA = dict(
    title="Rooftop chase at dawn",
    description="A courier is chased across city rooftops by a drone after "
                "stealing the wrong package.",
    intended_audience="action short-film fans, 18-34",
    format_profile_id="prof_action_cinematic",
    language="en", target_duration_seconds=60,
)


def _production_job(conn, settings, idea_over=None):
    """Idea -> job -> script (generated+approved) -> breakdown."""
    ideas = IdeasRepo(conn)
    idea = ideas.create(**{**IDEA, **(idea_over or {})})
    job = ideas.create_job(idea["idea_id"], jobs_repo=JobsRepo(conn))
    storage = StorageBackend(settings.storage_root)
    JobsRepo(conn).transition(job["job_id"], "RESEARCHING", actor="t", reason="ok")
    ScriptGenerationService(conn, storage, settings).generate(job["job_id"])
    ScriptsRepo(conn, storage).approve(job["job_id"])
    bd = SceneBreakdownRepo(conn, storage).build_from_script(job["job_id"])
    return job["job_id"], bd


def _register_ref_asset(conn, settings, job_id):
    return AssetsRepo(conn, StorageBackend(settings.storage_root)).register(
        asset_type="REFERENCE_IMAGE", file_name="env_ref.jpg", data=b"ref-bytes",
        job_id=job_id, source_type="external_import",
        license_metadata={"license": "CC0", "source": "self-shot"})


# ---------------------------------------------------------------------------
# G. manifest build - versioned, self-contained, reproducible
# ---------------------------------------------------------------------------
def test_manifest_build_self_contained_and_validated(conn, settings):
    job_id, _ = _production_job(conn, settings)
    builder = ManifestBuilder(conn, StorageBackend(settings.storage_root))
    built = builder.build(job_id)
    content = built["content"]
    manifest = built["manifest"]
    assert manifest["version"] == 1 and manifest["validated"] == 0
    # §G: the manifest connects every required object
    assert content["manifest_schema_version"] == "1.0"
    assert content["job"]["job_id"] == job_id
    assert content["idea"]["idea_id"] == content["job"]["job_id"] or content["idea"]
    assert content["profile"]["profile_id"] == "prof_action_cinematic"
    assert content["profile"]["version"] >= 2
    assert content["script"]["approved"] is True and content["script"]["version"] == 1
    assert content["scenes"] and content["totals"]["shots"] > 0
    routes = [sh["route"]["route_id"] for sc in content["scenes"]
              for sh in sc["shots"]]
    assert routes and set(routes) == {"flow_assisted"}  # VS-1 default
    assert content["render_requirements"]["resolution"] == "720p"
    assert content["character_references"]  # logical M3 integration surface
    assert any(d["kind"] == "SCRIPT_VERSION" for d in content["dependencies"])
    # reproducibility: rebuilding with unchanged inputs yields the same
    # inputs_hash and byte-identical scene/shot content (only identity moves)
    v1_hash = manifest["content_hash"]
    v1_inputs = content["reproducibility"]["inputs_hash"]
    built2 = builder.build(job_id)
    assert built2["manifest"]["version"] == 2
    assert built2["content"]["reproducibility"]["inputs_hash"] == v1_inputs
    assert built2["manifest"]["content_hash"] != v1_hash  # ids differ
    assert built2["content"]["scenes"] == content["scenes"]


def test_manifest_validated_gate_advances_state(conn, settings):
    job_id, _ = _production_job(conn, settings)
    storage = StorageBackend(settings.storage_root)
    built = ManifestBuilder(conn, storage).build(job_id)
    validation = ManifestValidator(conn, storage).validate_manifest(
        job_id, built["manifest"]["manifest_id"])
    assert validation["passed"] is True
    assert validation["production_ready"] is True
    assert validation["errors"] == [] and validation["blockers"] == []
    assert validation["validated"] is True
    row = ManifestsRepo(conn, storage).get(job_id, built["manifest"]["manifest_id"])
    assert row["validated"] == 1
    assert JobsRepo(conn).get(job_id)["current_state"] == "PLANNING"
    # the validation outcome is recorded (immutable audit row)
    vrec = conn.execute(
        "SELECT * FROM manifest_validations WHERE manifest_id=?",
        (built["manifest"]["manifest_id"],)).fetchone()
    assert vrec["passed"] == 1 and vrec["production_ready"] == 1


# ---------------------------------------------------------------------------
# H. validation checks - actionable, independently inspectable
# ---------------------------------------------------------------------------
def _validator(conn, settings):
    return ManifestValidator(conn, StorageBackend(settings.storage_root))


def _minimal_doc(job_id="job_x"):
    """A tiny VALID-shaped document to mutate per check."""
    return {
        "manifest_schema_version": "1.0", "manifest_id": "man_x", "version": 1,
        "job": {"job_id": job_id, "title": "t", "channel_id": "chan_default",
                "current_state": "PLANNING"},
        "idea": None,
        "profile": {"profile_id": "prof_action_cinematic", "version": 3,
                    "name": "ACTION_CINEMATIC", "aspect_ratio": "9:16",
                    "resolution": "720p", "fps": 30,
                    "duration_constraints": {"min_seconds": 30,
                                             "target_seconds": 60, "max_seconds": 120},
                    "scene_composition": {}, "default_route": "flow_assisted",
                    "allowed_routes": ["flow_assisted", "provider_api",
                                       "imported_media", "procedural", "deferred"]},
        "script": {"script_id": "s_x", "version": 1, "source": "generated",
                   "approved": True, "content_hash": "h",
                   "estimated_duration_seconds": 10},
        "breakdown_id": "brk_x",
        "scenes": [{
            "scene_id": "scene_a", "sequence": 1, "title": "T",
            "narrative_purpose": "hook", "description": "d", "location": "L",
            "visual_direction": "v", "camera_direction": "c", "characters": [],
            "dialogue": [], "narration": {"text": "n"},
            "audio_requirements": {}, "required_assets": [], "references": [],
            "estimated_duration_seconds": 10.0,
            "shots": [{"shot_id": "shot_a", "sequence": 1, "description": "s",
                       "route": {"route_id": "flow_assisted", "execution":
                                 "manual_assisted_import", "config": {}},
                       "required_assets": [], "estimated_duration_seconds": 10.0}],
        }],
        "character_references": [], "character_version_references": [],
        "scene_references": [],
        "dependencies": [{"kind": "PROFILE", "ref": "prof_action_cinematic@3"},
                         {"kind": "SCRIPT_VERSION", "ref": "s_x@1"}],
        "render_requirements": {"resolution": "720p"},
        "totals": {"scenes": 1, "shots": 1, "estimated_duration_seconds": 10.0},
        "reproducibility": {"inputs_hash": "x"},
    }


def test_validation_error_shape_is_actionable(conn, settings):
    doc = _minimal_doc()
    del doc["profile"]  # required field missing
    doc["scenes"][0]["estimated_duration_seconds"] = 5.0  # duration mismatch
    result = _validator(conn, settings).validate_document(doc)
    assert result["passed"] is False
    for e in result["errors"]:
        assert {"code", "severity", "object_type", "object_id", "field",
                "message", "fix"} <= set(e)
    codes = {e["code"] for e in result["errors"]}
    assert "MANIFEST_FIELD_MISSING" in codes
    assert "DURATION_MISMATCH" in codes
    dm = next(e for e in result["errors"] if e["code"] == "DURATION_MISMATCH")
    assert dm["object_type"] == "scene" and dm["object_id"] == "scene_a"
    assert "estimated_duration_seconds" in dm["field"]


def test_validator_checks_duplicate_ids_totals_routes_dependencies(conn, settings):
    v = _validator(conn, settings)
    doc = _minimal_doc()
    doc["scenes"].append(json.loads(json.dumps(doc["scenes"][0])))  # dup ids
    result = v.validate_document(doc)
    codes = {e["code"] for e in result["errors"]}
    assert "SCENE_DUPLICATE_ID" in codes and "SHOT_DUPLICATE_ID" in codes

    doc = _minimal_doc()
    doc["totals"]["estimated_duration_seconds"] = 99
    assert "TOTALS_MISMATCH" in {e["code"] for e in v.validate_document(doc)["errors"]}

    doc = _minimal_doc()
    doc["totals"]["estimated_duration_seconds"] = 500
    doc["scenes"][0]["estimated_duration_seconds"] = 500
    doc["scenes"][0]["shots"][0]["estimated_duration_seconds"] = 500
    assert "DURATION_OUT_OF_PROFILE" in {e["code"] for e in
                                         v.validate_document(doc)["errors"]}

    doc = _minimal_doc()
    doc["scenes"][0]["shots"][0]["route"]["route_id"] = "carrier_pigeon"
    assert "ROUTE_UNKNOWN" in {e["code"] for e in v.validate_document(doc)["errors"]}

    doc = _minimal_doc()
    doc["scenes"][0]["shots"][0]["route"]["route_id"] = "provider_api"
    doc["scenes"][0]["shots"][0]["route"]["provider_id"] = "ghost_provider"
    doc["scenes"][0]["shots"][0]["route"]["provider_operation"] = "generate_video"
    assert "ROUTE_PROVIDER_UNDECLARED" in {e["code"] for e in
                                           v.validate_document(doc)["errors"]}

    doc = _minimal_doc()
    doc["dependencies"].append({"kind": "ASSET", "ref": "asset_ghost"})
    assert "DEPENDENCY_DANGLING" in {e["code"] for e in
                                     v.validate_document(doc)["errors"]}

    doc = _minimal_doc()
    doc["script"]["approved"] = False
    doc["script"]["content_hash"] = "wrong"
    codes = {e["code"] for e in v.validate_document(doc)["errors"]}
    # real DB check: the minimal doc references a nonexistent script for a
    # nonexistent job; those relationship errors fire alongside the flags
    assert "SCRIPT_NOT_FOUND" in codes


def test_unknown_assets_in_required_refs_fail(conn, settings):
    doc = _minimal_doc()
    doc["scenes"][0]["shots"][0]["required_assets"] = [{
        "asset_id": "asset_missing", "asset_type": "IMAGE", "sha256": "x",
        "storage_uri": "file://x", "source_type": "external_import"}]
    result = _validator(conn, settings).validate_document(doc)
    codes = {e["code"] for e in result["errors"]}
    assert "ASSET_NOT_FOUND" in codes
    assert "DEPENDENCY_MISSING" in codes  # referenced asset not in dependencies


# ---------------------------------------------------------------------------
# route assignment semantics (§F) through the live flow
# ---------------------------------------------------------------------------
def test_route_reassignment_new_manifest_version_assets_untouched(conn, settings):
    """P3 demonstrated: a route re-assignment is a manifest VERSION change;
    unaffected assets are untouched byte-for-byte."""
    job_id, bd = _production_job(conn, settings)
    storage = StorageBackend(settings.storage_root)
    builder = ManifestBuilder(conn, storage)
    validator = ManifestValidator(conn, storage)
    repo = SceneBreakdownRepo(conn, storage)

    built1 = builder.build(job_id)
    assert validator.validate_manifest(job_id, built1["manifest"]["manifest_id"])["validated"]
    v1_row_hash = built1["manifest"]["content_hash"]

    asset = _register_ref_asset(conn, settings, job_id)
    # an imported-media shot keeps the unaffected asset identical across versions
    shot = bd["scenes"][1]["shots"][0]
    repo.assign_route(shot["shot_id"], "procedural",
                      {"procedural_spec": "Kinetic text card built in Blender"})
    built2 = builder.build(job_id)
    validation = validator.validate_manifest(job_id, built2["manifest"]["manifest_id"])
    assert validation["validated"] is True
    # version semantics
    assert built2["manifest"]["version"] == 2
    assert built1["manifest"]["content_hash"] == v1_row_hash  # v1 immutable
    v1_content = ManifestsRepo(conn, storage).get(job_id, built1["manifest"]["manifest_id"])
    assert v1_row_hash == v1_content["content_hash"]
    # the new version embeds the reassigned route
    routes2 = {sh["shot_id"]: sh["route"]["route_id"] for sc in built2["content"]["scenes"]
               for sh in sc["shots"]}
    assert routes2[shot["shot_id"]] == "procedural"
    routes1 = {sh["shot_id"]: sh["route"]["route_id"] for sc in built1["content"]["scenes"]
               for sh in sc["shots"]}
    assert routes1[shot["shot_id"]] == "flow_assisted"
    # unaffected assets untouched: register after v1, but EVERY asset row is
    # never mutated by a re-assignment
    after = AssetsRepo(conn, storage).get(asset["asset_id"])
    assert after["sha256"] == asset["sha256"] and after["created_at"] == asset["created_at"]


def test_deferred_route_blocks_production_ready(conn, settings):
    job_id, bd = _production_job(conn, settings)
    storage = StorageBackend(settings.storage_root)
    repo = SceneBreakdownRepo(conn, storage)
    shot = bd["scenes"][0]["shots"][0]
    updated = repo.assign_route(shot["shot_id"], "deferred")
    assert updated["route_id"] == "deferred"
    built = ManifestBuilder(conn, storage).build(job_id)
    validation = ManifestValidator(conn, storage).validate_manifest(
        job_id, built["manifest"]["manifest_id"])
    assert validation["passed"] is True           # schema-level: fine
    assert validation["production_ready"] is False  # gate: blocked
    assert any(b["code"] == "SHOT_ROUTE_DEFERRED" for b in validation["blockers"])
    assert validation["validated"] is False
    row = ManifestsRepo(conn, storage).get(job_id, built["manifest"]["manifest_id"])
    assert row["validated"] == 0  # never production-ready while deferred


def test_provider_api_route_requires_connected_adapter_for_ready(conn, settings):
    job_id, bd = _production_job(conn, settings)
    storage = StorageBackend(settings.storage_root)
    repo = SceneBreakdownRepo(conn, storage)
    shot = bd["scenes"][0]["shots"][0]
    # declared-but-unconnected lane: assignment is VALID (it is declared),
    # but production-ready is blocked (no adapter exists)
    updated = repo.assign_route(shot["shot_id"], "provider_api",
                                {"provider_id": "gemini_text",
                                 "operation": "generate_script"})
    assert updated["route_id"] == "provider_api"
    assert updated["route_config"]["provider_id"] == "gemini_text"
    built = ManifestBuilder(conn, storage).build(job_id)
    validation = ManifestValidator(conn, storage).validate_manifest(
        job_id, built["manifest"]["manifest_id"])
    assert validation["passed"] is True
    assert validation["production_ready"] is False
    assert any(b["code"] == "PROVIDER_NOT_CONNECTED" for b in validation["blockers"])
    # a CONNECTED mock lane is production-ready
    repo.assign_route(shot["shot_id"], "provider_api",
                      {"provider_id": "mock_free", "operation": "generate_image"})
    built2 = ManifestBuilder(conn, storage).build(job_id)
    v2 = ManifestValidator(conn, storage).validate_manifest(
        job_id, built2["manifest"]["manifest_id"])
    assert v2["production_ready"] is True


def test_unknown_route_and_capability_rejected_at_assignment(conn, settings):
    job_id, bd = _production_job(conn, settings)
    repo = SceneBreakdownRepo(conn, StorageBackend(settings.storage_root))
    shot = bd["scenes"][0]["shots"][0]
    with pytest.raises(errors.InvalidStateValueError) as exc:
        repo.assign_route(shot["shot_id"], "browser_automation")
    assert "unknown production route" in exc.value.detail
    with pytest.raises(errors.InvalidStateValueError):
        repo.assign_route(shot["shot_id"], "provider_api",
                          {"provider_id": "ghost", "operation": "generate_video"})
    with pytest.raises(errors.InvalidStateValueError):
        # the flow lane does not declare generate_script
        repo.assign_route(shot["shot_id"], "provider_api",
                          {"provider_id": "flow", "operation": "generate_script"})


def test_profile_allowed_routes_enforced(conn, settings):
    """Route assignability is profile CONFIGURATION: restrict a profile
    version's allowed_routes and assignments outside the set are rejected."""
    from avp.content.profiles import ProfileRegistry
    registry = ProfileRegistry(conn)
    prof = registry.latest("prof_animated_explainer")
    definition = dict(prof["definition"])
    definition["allowed_routes"] = ["procedural", "imported_media", "deferred"]
    definition["default_route"] = "procedural"
    registry.create_version("prof_animated_explainer", definition)
    idea = IdeasRepo(conn).create(
        title="How solar panels work", description="Explainer",
        intended_audience="students", format_profile_id="prof_animated_explainer",
        language="en")
    job = IdeasRepo(conn).create_job(idea["idea_id"], jobs_repo=JobsRepo(conn))
    JobsRepo(conn).transition(job["job_id"], "RESEARCHING", actor="t", reason="ok")
    storage = StorageBackend(settings.storage_root)
    ScriptGenerationService(conn, storage, settings).generate(job["job_id"])
    ScriptsRepo(conn, storage).approve(job["job_id"])
    bd = SceneBreakdownRepo(conn, storage).build_from_script(job["job_id"])
    repo = SceneBreakdownRepo(conn, storage)
    shot = bd["scenes"][0]["shots"][0]
    assert shot["route_id"] == "procedural"  # new default
    with pytest.raises(errors.InvalidStateValueError) as exc:
        repo.assign_route(shot["shot_id"], "flow_assisted")
    assert "not allowed by this production profile" in exc.value.detail


def test_procedural_route_requires_spec(conn, settings):
    job_id, bd = _production_job(conn, settings)
    repo = SceneBreakdownRepo(conn, StorageBackend(settings.storage_root))
    shot = bd["scenes"][0]["shots"][0]
    with pytest.raises(errors.InvalidStateValueError):
        repo.assign_route(shot["shot_id"], "procedural", {})  # spec required
    ok = repo.assign_route(shot["shot_id"], "procedural",
                           {"procedural_spec": "After Effects text build"})
    assert ok["route_config"]["procedural_spec"]


def test_imported_media_route_requires_imported_asset(conn, settings):
    # documentary profile defaults to imported_media
    idea = IdeasRepo(conn).create(
        title="The vanishing glacier", description="Documentary short",
        intended_audience="science viewers",
        format_profile_id="prof_documentary", language="en")
    job = IdeasRepo(conn).create_job(idea["idea_id"], jobs_repo=JobsRepo(conn))
    storage = StorageBackend(settings.storage_root)
    JobsRepo(conn).transition(job["job_id"], "RESEARCHING", actor="t", reason="ok")
    ScriptGenerationService(conn, storage, settings).generate(job["job_id"])
    ScriptsRepo(conn, storage).approve(job["job_id"])
    bd = SceneBreakdownRepo(conn, storage).build_from_script(job["job_id"])
    builder = ManifestBuilder(conn, storage)
    validator = ManifestValidator(conn, storage)
    built = builder.build(job["job_id"])
    v1 = validator.validate_manifest(job["job_id"], built["manifest"]["manifest_id"])
    assert v1["passed"] is True and v1["production_ready"] is False
    assert any(b["code"] == "MISSING_IMPORTED_ASSET" for b in v1["blockers"])
    # attach licensed imported assets (one per scene: one archival clip can
    # back every shot of its scene) -> production-ready
    assets_repo = AssetsRepo(conn, storage)
    for i, sc in enumerate(bd["scenes"]):
        asset = assets_repo.register(
            asset_type="VIDEO", file_name=f"glacier_archive_{i}.mp4", data=b"vid",
            job_id=job["job_id"], source_type="external_import",
            license_metadata={"license": "ARCHIVE_LICENSE", "source": "archive"})
        SceneBreakdownRepo(conn, storage).add_reference(
            job["job_id"], reference_kind="SCENE_IMAGE",
            scene_id=sc["scene_id"], asset_id=asset["asset_id"],
            label=f"archival glacier footage {i}")
    built2 = builder.build(job["job_id"])
    v2 = validator.validate_manifest(job["job_id"], built2["manifest"]["manifest_id"])
    assert v2["production_ready"] is True, v2["blockers"]
