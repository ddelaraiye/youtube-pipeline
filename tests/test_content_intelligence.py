"""M2 acceptance: idea intake, profiles, script generation/versioning,
scene breakdown, references, and the embedded content pipeline.

Boundaries asserted throughout:
- no live provider calls (mock text lane only; no socket usage),
- SQLite remains the sole authoritative production store,
- job state changes flow through the approved state machine with history.
"""
from __future__ import annotations

import json

import pytest

from avp import errors
from avp.content.breakdown import SceneBreakdownRepo
from avp.content.generation import ScriptGenerationService
from avp.content.ideas import IdeasRepo
from avp.content.profiles import M2_PROFILE_IDS, ProfileRegistry
from avp.content.scripts import ScriptsRepo
from avp.orchestration.content_graph import build_content_workflow, run_content_pipeline
from avp.repos import JobsRepo
from avp.storage import StorageBackend

IDEA = dict(
    title="Rooftop chase at dawn",
    description="A courier is chased across city rooftops by a drone after "
                "stealing the wrong package.",
    intended_audience="action short-film fans, 18-34",
    format_profile_id="prof_action_cinematic",
    language="en",
    target_duration_seconds=60,
    creative_direction="High contrast, dawn light, kinetic camera.",
)


def _idea(conn, **over):
    return IdeasRepo(conn).create(**{**IDEA, **over})


def _job_to_researching(conn, job_id):
    JobsRepo(conn).transition(job_id, "RESEARCHING", actor="test", reason="accept")


def _full_flow(conn, settings, job_id):
    storage = StorageBackend(settings.storage_root)
    ScriptGenerationService(conn, storage, settings).generate(job_id)
    ScriptsRepo(conn, storage).approve(job_id)
    return SceneBreakdownRepo(conn, storage).build_from_script(job_id)


# ---------------------------------------------------------------------------
# A. Idea intake
# ---------------------------------------------------------------------------
def test_idea_creation_assigns_unique_id_and_captures_fields(conn):
    idea = _idea(conn)
    assert idea["idea_id"].startswith("idea_")
    assert idea["title"] == IDEA["title"]
    assert idea["description"] == IDEA["description"]
    assert idea["intended_audience"] == IDEA["intended_audience"]
    assert idea["format_profile_id"] == "prof_action_cinematic"
    assert idea["language"] == "en"
    assert idea["target_duration_seconds"] == 60
    assert idea["creative_direction"] == IDEA["creative_direction"]
    assert idea["status"] == "ACTIVE"
    other = _idea(conn)
    assert other["idea_id"] != idea["idea_id"]  # unique IDs, never reused


def test_idea_required_fields_validated_actionably(conn):
    for field in ("title", "description", "intended_audience", "language"):
        with pytest.raises(errors.InvalidStateValueError) as exc:
            _idea(conn, **{field: ""})
        assert field in exc.value.extra["missing"]
    with pytest.raises(errors.NotFoundError):
        _idea(conn, format_profile_id="prof_missing")


def test_idea_target_duration_must_fit_profile_constraints(conn):
    with pytest.raises(errors.InvalidStateValueError) as exc:
        _idea(conn, target_duration_seconds=9999)
    assert exc.value.extra["field"] == "target_duration_seconds"


def test_idea_job_relationship_persisted(conn):
    ideas = IdeasRepo(conn)
    idea = _idea(conn)
    job = ideas.create_job(idea["idea_id"], jobs_repo=JobsRepo(conn))
    assert job["job_id"].startswith("job_")
    assert job["idea"]["idea_id"] == idea["idea_id"]
    assert job["profile_id"] == "prof_action_cinematic"  # job pins idea's format
    assert job["idea"]["language"] == "en"
    assert job["idea"]["intended_audience"] == IDEA["intended_audience"]
    # the relationship survives a plain job fetch (stored on the job row)
    assert JobsRepo(conn).get(job["job_id"])["idea_id"] == idea["idea_id"]


# ---------------------------------------------------------------------------
# B. Production profiles
# ---------------------------------------------------------------------------
def test_five_directive_profiles_ship_valid(conn):
    profiles = {p["profile_id"]: p for p in ProfileRegistry(conn).list()}
    for pid in M2_PROFILE_IDS:
        assert pid in profiles, pid
        defn = profiles[pid]["definition"]
        for key in ("duration_constraints", "narrative_structure",
                    "scene_composition", "visual_requirements",
                    "audio_requirements", "subtitle_requirements",
                    "qa_requirements", "default_route", "allowed_routes"):
            assert key in defn, (pid, key)
    # the five directive content formats are distinct and complete
    assert profiles["prof_action_cinematic"]["definition"]["scene_composition"]["requires_characters"]
    assert not profiles["prof_faceless_narrated"]["definition"]["scene_composition"]["characters_allowed"]
    assert profiles["prof_documentary"]["definition"]["default_route"] == "imported_media"
    assert profiles["prof_animated_explainer"]["definition"]["aspect_ratio"] == "16:9"


def test_profile_changes_create_new_version_jobs_keep_pin(conn):
    registry = ProfileRegistry(conn)
    latest = registry.latest("prof_animated_explainer")
    definition = dict(latest["definition"])
    definition["duration_constraints"] = {
        "min_seconds": 40, "target_seconds": 100, "max_seconds": 200}
    new = registry.create_version("prof_animated_explainer", definition)
    assert new["version"] == latest["version"] + 1
    # a job created before the bump still pins its exact version
    assert registry.get_pinned("prof_animated_explainer", latest["version"])["version"] \
        == latest["version"]


def test_invalid_profile_definition_rejected(conn):
    registry = ProfileRegistry(conn)
    bad = {"name": "X"}  # missing everything else
    with pytest.raises(errors.ProfileDefinitionError) as exc:
        registry.create_version("prof_educational", bad)
    assert "missing required keys" in exc.value.detail
    # inconsistent constraints rejected too
    d = dict(registry.latest("prof_educational")["definition"])
    d["duration_constraints"] = {"min_seconds": 500, "target_seconds": 10,
                                 "max_seconds": 100}
    with pytest.raises(errors.ProfileDefinitionError):
        registry.create_version("prof_educational", d)


# ---------------------------------------------------------------------------
# C. Script generation + versioning (mock providers only)
# ---------------------------------------------------------------------------
def _gen(conn, settings, job_id, **kw):
    return ScriptGenerationService(conn, StorageBackend(settings.storage_root),
                                   settings).generate(job_id, **kw)


def test_script_generation_produces_structured_script(conn, settings):
    idea = _idea(conn)
    job = IdeasRepo(conn).create_job(idea["idea_id"], jobs_repo=JobsRepo(conn))
    _job_to_researching(conn, job["job_id"])
    script = _gen(conn, settings, job["job_id"])
    c = script["content"]
    for key in ("title", "premise", "opening_hook", "narrative_beats", "scenes",
                "ending", "estimated_duration_seconds"):
        assert key in c, key
    assert c["title"] == idea["title"]
    assert script["source"] == "generated" and script["idea_id"] == idea["idea_id"]
    assert script["job_id"] == job["job_id"]
    # profile-shaped: beats follow the ACTION_CINEMATIC narrative structure
    beats = [b["name"] for b in c["narrative_beats"]]
    assert beats == [b["beat"] for b in ProfileRegistry(conn)
                     .latest("prof_action_cinematic")["definition"]["narrative_structure"]]
    # durations sum exactly to the target
    assert round(sum(s["estimated_duration_seconds"] for s in c["scenes"]), 1) \
        == c["estimated_duration_seconds"] == 60.0


def test_script_generation_is_deterministic_and_provider_abstracted(conn, settings):
    job_ids = []
    hashes = []
    for _ in range(2):
        idea = _idea(conn)
        job = IdeasRepo(conn).create_job(idea["idea_id"], jobs_repo=JobsRepo(conn))
        _job_to_researching(conn, job["job_id"])
        script = _gen(conn, settings, job["job_id"])
        job_ids.append(job["job_id"])
        hashes.append(script["content_hash"])
    assert hashes[0] == hashes[1]  # same inputs -> same content bytes


def test_script_versions_preserved_and_manual_edit_resubmits(conn, settings):
    idea = _idea(conn)
    job = IdeasRepo(conn).create_job(idea["idea_id"], jobs_repo=JobsRepo(conn))
    _job_to_researching(conn, job["job_id"])
    v1 = _gen(conn, settings, job["job_id"])
    edited = dict(v1["content"])
    edited["premise"] = "Revised premise: the courier keeps the package."
    with pytest.raises(errors.InvalidStateValueError):
        ScriptsRepo(conn, StorageBackend(settings.storage_root)).create_version(
            job["job_id"], edited, source="manual_edit")  # change_note required
    v2 = ScriptsRepo(conn, StorageBackend(settings.storage_root)).create_version(
        job["job_id"], edited, source="manual_edit", change_note="premise revision")
    assert v2["version"] == 2 and v2["source"] == "manual_edit"
    repo = ScriptsRepo(conn, StorageBackend(settings.storage_root))
    versions = repo.list(job["job_id"])
    assert [v["version"] for v in versions] == [2, 1]
    assert versions[1]["content"]["premise"] == v1["content"]["premise"]  # v1 intact
    assert versions[0]["content_hash"] != versions[1]["content_hash"]
    # approval: exactly one approved version
    approved = repo.approve(job["job_id"], v2["script_id"])
    assert approved["approved"] is True
    assert repo.approved(job["job_id"])["script_id"] == v2["script_id"]
    assert all(not v["approved"] for v in repo.list(job["job_id"])
               if v["script_id"] != v2["script_id"])


def test_script_operations_respect_job_state(conn, settings):
    idea = _idea(conn)
    job = IdeasRepo(conn).create_job(idea["idea_id"], jobs_repo=JobsRepo(conn))
    # generation before RESEARCHING is rejected (STATE_MACHINE-aligned guard)
    with pytest.raises(errors.ContentStateError):
        _gen(conn, settings, job["job_id"])
    _job_to_researching(conn, job["job_id"])
    _gen(conn, settings, job["job_id"])
    # breakdown before approval is rejected
    with pytest.raises(errors.InvalidStateValueError) as exc:
        SceneBreakdownRepo(conn, StorageBackend(settings.storage_root)) \
            .build_from_script(job["job_id"])
    assert "APPROVED" in exc.value.detail


# ---------------------------------------------------------------------------
# D. Scene breakdown
# ---------------------------------------------------------------------------
def test_breakdown_covers_all_directive_scene_fields(conn, settings):
    idea = _idea(conn)
    job = IdeasRepo(conn).create_job(idea["idea_id"], jobs_repo=JobsRepo(conn))
    _job_to_researching(conn, job["job_id"])
    bd = _full_flow(conn, settings, job["job_id"])
    sc = bd["scenes"][0]
    for key in ("scene_id", "sequence", "narrative_purpose", "description",
                "characters_json", "location", "visual_direction",
                "camera_direction", "dialogue_json", "audio_json",
                "duration_seconds", "shots"):
        assert sc.get(key) is not None, key
    # shots sum to the scene duration (tolerance for rounding)
    shot_sum = round(sum(sh["estimated_duration_seconds"] for sh in sc["shots"]), 1)
    assert abs(shot_sum - sc["duration_seconds"]) <= 1.0
    assert all(sh["route_id"] == "flow_assisted" for sc2 in bd["scenes"]
               for sh in sc2["shots"])  # VS-1 default route


def test_breakdown_format_differences_characters_and_dialogue(conn, settings):
    # faceless profile: no characters, no dialogue - legitimately empty
    idea = IdeasRepo(conn).create(
        title="The lighthouse keeper's secret",
        description="A narrated mystery story set on a remote island.",
        intended_audience="story listeners", format_profile_id="prof_faceless_narrated",
        language="en")
    job = IdeasRepo(conn).create_job(idea["idea_id"], jobs_repo=JobsRepo(conn))
    _job_to_researching(conn, job["job_id"])
    bd = _full_flow(conn, settings, job["job_id"])
    assert all(sc["characters_json"] == [] for sc in bd["scenes"])
    dialogue_blocks = [sc["dialogue_json"] for sc in bd["scenes"]]
    assert all((d or {}).get("dialogue") in (None, []) for d in dialogue_blocks)
    assert all(sc["dialogue_json"]["narration"] for sc in bd["scenes"])
    # cinematic profile DOES carry character references
    idea2 = _idea(conn)
    job2 = IdeasRepo(conn).create_job(idea2["idea_id"], jobs_repo=JobsRepo(conn))
    _job_to_researching(conn, job2["job_id"])
    bd2 = _full_flow(conn, settings, job2["job_id"])
    char_refs = SceneBreakdownRepo(conn, StorageBackend(settings.storage_root)) \
        .list_references(job2["job_id"], "CHARACTER")
    assert len(char_refs) > 0
    assert all(r["ref_mode"] == "logical" for r in char_refs)  # registry deferred (M3)


# ---------------------------------------------------------------------------
# E. References
# ---------------------------------------------------------------------------
def test_asset_backed_references_resolve_to_m1_assets(conn, settings):
    idea = _idea(conn)
    job = IdeasRepo(conn).create_job(idea["idea_id"], jobs_repo=JobsRepo(conn))
    _job_to_researching(conn, job["job_id"])
    bd = _full_flow(conn, settings, job["job_id"])
    repo = SceneBreakdownRepo(conn, StorageBackend(settings.storage_root))
    from avp.repos import AssetsRepo
    asset = AssetsRepo(conn, StorageBackend(settings.storage_root)).register(
        asset_type="REFERENCE_IMAGE", file_name="ref.jpg", data=b"img",
        job_id=job["job_id"], source_type="external_import",
        license_metadata={"license": "CC0"})
    ref = repo.add_reference(job["job_id"], reference_kind="SCENE_IMAGE",
                             scene_id=bd["scenes"][0]["scene_id"],
                             asset_id=asset["asset_id"], label="rooftop")
    assert ref["ref_mode"] == "asset" and ref["asset_id"] == asset["asset_id"]
    with pytest.raises(errors.NotFoundError):
        repo.add_reference(job["job_id"], reference_kind="SCENE_IMAGE",
                           asset_id="asset_missing")
    # foreign-job asset rejected
    other_job = IdeasRepo(conn).create_job(_idea(conn)["idea_id"],
                                           jobs_repo=JobsRepo(conn))
    with pytest.raises(errors.InvalidStateValueError):
        repo.add_reference(other_job["job_id"], reference_kind="SCENE_IMAGE",
                           asset_id=asset["asset_id"])


def test_character_version_references_are_logical_deferred_surface(conn, settings):
    idea = _idea(conn)
    job = IdeasRepo(conn).create_job(idea["idea_id"], jobs_repo=JobsRepo(conn))
    repo = SceneBreakdownRepo(conn, StorageBackend(settings.storage_root))
    ref = repo.add_reference(job["job_id"], reference_kind="CHARACTER_VERSION",
                             character_id="char_deferred_m3",
                             character_version_id="cv_deferred_m3",
                             label="Courier",
                             description="will freeze via Character Registry at M3")
    assert ref["ref_mode"] == "logical"
    assert ref["character_version_id"] == "cv_deferred_m3"


# ---------------------------------------------------------------------------
# Content pipeline (embedded LangGraph, checkpoint/resume, mock lanes only)
# ---------------------------------------------------------------------------
def test_content_pipeline_runs_to_production_ready(conn, settings):
    idea = _idea(conn)
    job = IdeasRepo(conn).create_job(idea["idea_id"], jobs_repo=JobsRepo(conn))
    # phase 1: runs until the designed interrupt before build_manifest
    first = run_content_pipeline(settings, job["job_id"])
    assert first["status"] == "SUCCEEDED"
    steps = [n.split(":")[0] for n in first["result"]["notes"]]
    assert steps == ["intake", "generate_script", "approve_script", "breakdown"]
    assert JobsRepo(conn).get(job["job_id"])["current_state"] == "SCRIPT_READY"
    # phase 2: resume from the LangGraph checkpoint -> manifest built+validated
    second = run_content_pipeline(settings, job["job_id"], resume=True)
    notes = second["result"]["notes"]
    assert "build_manifest: manifest=" in notes[-1]
    assert "production_ready=True" in notes[-1]
    job_row = JobsRepo(conn).get(job["job_id"])
    assert job_row["current_state"] == "PLANNING"  # validated manifest advances
    # the pipeline recorded descriptive workflow executions
    rows = conn.execute(
        "SELECT workflow_name, status FROM workflow_executions WHERE job_id=?"
        " ORDER BY started_at", (job["job_id"],)).fetchall()
    assert [r["workflow_name"] for r in rows] == ["m2_content_pipeline"] * 2
    assert all(r["status"] == "SUCCEEDED" for r in rows)


def test_content_pipeline_resume_is_idempotent(conn, settings):
    idea = _idea(conn)
    job = IdeasRepo(conn).create_job(idea["idea_id"], jobs_repo=JobsRepo(conn))
    graph = build_content_workflow(settings)
    cfg = {"configurable": {"thread_id": f"content_{job['job_id']}"}}
    # run until the interrupt before build_manifest
    graph.invoke({"job_id": job["job_id"], "notes": [], "error": None}, cfg)
    state = graph.get_state(cfg)
    assert state.next == ("build_manifest",)  # interrupted as designed
    # resume from the LangGraph checkpoint
    graph.invoke(None, cfg)
    repo = ScriptsRepo(conn, StorageBackend(settings.storage_root))
    versions = repo.list(job["job_id"])
    assert len(versions) == 1  # resumed run did NOT duplicate the script version
    assert versions[0]["source"] == "generated"
    assert JobsRepo(conn).get(job["job_id"])["current_state"] == "PLANNING"
