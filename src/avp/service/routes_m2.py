"""M2 Content Intelligence API - ideas, profiles, scripts, scenes/shots,
references, routes, manifests (build + gated validation), content pipeline.

Contract conventions are unchanged from M1: consistent error envelope
{"error": {code, message, detail}}, same dependency-injection pattern, same
SQLite authority. Content operations never touch live providers: the only
text lane wired to an adapter is the mock; declared-but-unconnected lanes
raise PROVIDER_NOT_CONNECTED before any I/O.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends

from avp.content.breakdown import SceneBreakdownRepo
from avp.content.generation import ScriptGenerationService
from avp.content.ideas import IdeasRepo
from avp.content.manifest import ManifestBuilder, ManifestValidator
from avp.content.profiles import ProfileRegistry
from avp.content.scripts import ScriptsRepo
from avp.orchestration.content_graph import run_content_pipeline
from avp.providers.registry import ProviderRegistry
from avp.repos import JobsRepo
from avp.service.routes import get_conn, get_settings, get_storage
from avp.service.schemas_m2 import (
    ContentPipelineRun, IdeaCreate, IdeaJobCreate, ProfileVersionCreate,
    ReferenceCreate, RouteAssign, ScriptApprove, ScriptGenerate,
    ScriptManualEdit,
)
from avp.storage import StorageBackend

router = APIRouter()


def _storage(settings=Depends(get_settings)) -> StorageBackend:
    return StorageBackend(settings.storage_root)


def ideas_repo(conn=Depends(get_conn)) -> IdeasRepo:
    return IdeasRepo(conn)


def scripts_repo(conn=Depends(get_conn), storage=Depends(_storage)) -> ScriptsRepo:
    return ScriptsRepo(conn, storage)


def breakdown_repo(conn=Depends(get_conn), storage=Depends(_storage)) -> SceneBreakdownRepo:
    return SceneBreakdownRepo(conn, storage)


def profiles_repo(conn=Depends(get_conn)) -> ProfileRegistry:
    return ProfileRegistry(conn)


def manifest_builder(conn=Depends(get_conn), storage=Depends(_storage)) -> ManifestBuilder:
    return ManifestBuilder(conn, storage)


def manifest_validator(conn=Depends(get_conn), storage=Depends(_storage)) -> ManifestValidator:
    return ManifestValidator(conn, storage)


# --------------------------------------------------------------------------
# ideas (M2 §A: intake, unique IDs, required fields, job relationship)
# --------------------------------------------------------------------------
@router.post("/ideas", status_code=201)
def create_idea(body: IdeaCreate, repo: IdeasRepo = Depends(ideas_repo)):
    return repo.create(
        title=body.title, description=body.description,
        intended_audience=body.intended_audience, format_profile_id=body.format,
        language=body.language,
        target_duration_seconds=body.target_duration_seconds,
        creative_direction=body.creative_direction)


@router.get("/ideas")
def list_ideas(status: str | None = None, limit: int = 50, offset: int = 0,
               repo: IdeasRepo = Depends(ideas_repo)):
    return repo.list(status=status, limit=limit, offset=offset)


@router.get("/ideas/{idea_id}")
def get_idea(idea_id: str, repo: IdeasRepo = Depends(ideas_repo)):
    return repo.get(idea_id)


@router.post("/ideas/{idea_id}/jobs", status_code=201)
def create_job_from_idea(idea_id: str, body: IdeaJobCreate,
                         repo: IdeasRepo = Depends(ideas_repo),
                         conn=Depends(get_conn)):
    return repo.create_job(idea_id, jobs_repo=JobsRepo(conn),
                           channel_id=body.channel_id,
                           budget_cap_minor=body.budget_cap_minor,
                           budget_currency=body.budget_currency)


@router.get("/jobs/{job_id}/idea")
def job_idea(job_id: str, repo: IdeasRepo = Depends(ideas_repo)):
    return repo.job_with_idea(job_id)


# --------------------------------------------------------------------------
# production profiles (M2 §B: configurable, versioned, validated)
# --------------------------------------------------------------------------
@router.get("/profiles")
def list_profiles(repo: ProfileRegistry = Depends(profiles_repo)):
    return repo.list()


@router.get("/profiles/{profile_id}")
def get_profile(profile_id: str, version: int | None = None,
                repo: ProfileRegistry = Depends(profiles_repo)):
    return repo.get(profile_id, version)


@router.post("/profiles/{profile_id}/versions", status_code=201)
def create_profile_version(profile_id: str, body: ProfileVersionCreate,
                           repo: ProfileRegistry = Depends(profiles_repo)):
    return repo.create_version(profile_id, body.definition)


# --------------------------------------------------------------------------
# provider lanes (capability declarations; mock-only adapters)
# --------------------------------------------------------------------------
@router.get("/providers")
def list_providers():
    from avp.providers.registry import list_declarations
    return {"declarations": list_declarations(),
            "note": "connected lanes are MOCK only; declared-but-unconnected"
                    " lanes have no adapter and cannot execute; each"
                    " declaration states its formats, reference/character"
                    " support, constraints, auth, allowance and licensing"
                    " status exactly (M3 §5: never advertise unsupported"
                    " capabilities)"}


# --------------------------------------------------------------------------
# scripts (M2 §C: provider-abstracted generation + versioning)
# --------------------------------------------------------------------------
@router.post("/jobs/{job_id}/scripts/generate", status_code=201)
def generate_script(job_id: str, body: ScriptGenerate,
                    conn=Depends(get_conn), storage=Depends(_storage),
                    settings=Depends(get_settings)):
    service = ScriptGenerationService(conn, storage, settings)
    script = service.generate(job_id, provider_id=body.provider_id,
                              change_note=body.change_note)
    script.pop("content", None)
    return script


@router.get("/jobs/{job_id}/scripts")
def list_scripts(job_id: str, repo: ScriptsRepo = Depends(scripts_repo)):
    return [{k: v for k, v in s.items() if k != "content"}
            for s in repo.list(job_id)]


@router.get("/jobs/{job_id}/scripts/{script_id}")
def get_script(job_id: str, script_id: str,
               repo: ScriptsRepo = Depends(scripts_repo)):
    return repo.get(job_id, script_id)


@router.get("/jobs/{job_id}/scripts/{script_id}/content")
def get_script_content(job_id: str, script_id: str,
                       repo: ScriptsRepo = Depends(scripts_repo)):
    return repo.get(job_id, script_id)["content"]


@router.post("/jobs/{job_id}/scripts/{script_id}/manual-edit", status_code=201)
def manual_edit_script(job_id: str, script_id: str, body: ScriptManualEdit,
                       repo: ScriptsRepo = Depends(scripts_repo)):
    """Manual edit + resubmission: a NEW version (previous versions are
    preserved); the edit is validated like any generated script."""
    current = repo.get(job_id, script_id)
    return repo.create_version(
        job_id, body.content, source="manual_edit",
        change_note=body.change_note,
        idea_id=current.get("idea_id"))


@router.post("/jobs/{job_id}/scripts/approve", status_code=200)
def approve_script(job_id: str, body: ScriptApprove,
                   repo: ScriptsRepo = Depends(scripts_repo)):
    script = repo.approve(job_id, body.script_id)
    script.pop("content", None)
    return script


# --------------------------------------------------------------------------
# scene breakdown (M2 §D) + shots + routes (M2 §F) + references (M2 §E)
# --------------------------------------------------------------------------
@router.post("/jobs/{job_id}/scene-breakdown", status_code=201)
def build_breakdown(job_id: str, script_id: str | None = None,
                    repo: SceneBreakdownRepo = Depends(breakdown_repo)):
    return repo.build_from_script(job_id, script_id)


@router.get("/jobs/{job_id}/scenes")
def get_breakdown(job_id: str, repo: SceneBreakdownRepo = Depends(breakdown_repo)):
    bd = repo.get_latest(job_id)
    if bd is None:
        raise errors.NotFoundError(f"job {job_id!r} has no scene breakdown")
    return bd


@router.get("/scenes/{scene_id}")
def get_scene(scene_id: str, repo: SceneBreakdownRepo = Depends(breakdown_repo)):
    return repo.get_scene(scene_id)


@router.get("/shots/{shot_id}")
def get_shot(shot_id: str, repo: SceneBreakdownRepo = Depends(breakdown_repo)):
    return repo.get_shot(shot_id)


@router.post("/shots/{shot_id}/route", status_code=200)
def assign_route(shot_id: str, body: RouteAssign,
                 repo: SceneBreakdownRepo = Depends(breakdown_repo)):
    config = {}
    if body.provider_id:
        config["provider_id"] = body.provider_id
    if body.operation:
        config["operation"] = body.operation
    if body.procedural_spec:
        config["procedural_spec"] = body.procedural_spec
    return repo.assign_route(shot_id, body.route_id, config)


@router.post("/jobs/{job_id}/references", status_code=201)
def add_reference(job_id: str, body: ReferenceCreate,
                  repo: SceneBreakdownRepo = Depends(breakdown_repo)):
    return repo.add_reference(
        job_id, reference_kind=body.reference_kind, scene_id=body.scene_id,
        shot_id=body.shot_id, asset_id=body.asset_id,
        character_id=body.character_id,
        character_version_id=body.character_version_id,
        label=body.label, description=body.description)


@router.get("/jobs/{job_id}/references")
def list_references(job_id: str, reference_kind: str | None = None,
                    repo: SceneBreakdownRepo = Depends(breakdown_repo)):
    return repo.list_references(job_id, reference_kind)


# --------------------------------------------------------------------------
# manifests (M2 §G/§H: versioned build + gated validation)
# --------------------------------------------------------------------------
@router.post("/jobs/{job_id}/manifest/build", status_code=201)
def build_manifest(job_id: str, builder: ManifestBuilder = Depends(manifest_builder),
                   validator: ManifestValidator = Depends(manifest_validator)):
    """Build a NEW manifest version from the approved script + latest
    breakdown, then validate it. A production-ready manifest advances the
    job SCRIPT_READY -> PLANNING inside validate_manifest (state-machine
    recorded, with history)."""
    built = builder.build(job_id)
    validation = validator.validate_manifest(job_id, built["manifest"]["manifest_id"])
    # re-read the row: the validator may have set validated=1 (the gate)
    manifest = validator.manifests_for_job(job_id, built["manifest"]["manifest_id"])
    return {"manifest": manifest,
            "validation": validation,
            "content": built["content"]}


@router.post("/jobs/{job_id}/manifests/{manifest_id}/validate")
def validate_manifest(job_id: str, manifest_id: str,
                      validator: ManifestValidator = Depends(manifest_validator)):
    """Run all §H checks against the stored manifest. THE GATE: `validated`
    is set only when validation passes AND no production blockers remain -
    an invalid manifest can never proceed as production-ready."""
    result = validator.validate_manifest(job_id, manifest_id)
    return result


# --------------------------------------------------------------------------
# content pipeline (embedded LangGraph; checkpoint/resume; mock lanes only)
# --------------------------------------------------------------------------
@router.post("/jobs/{job_id}/content-pipeline")
def run_pipeline(job_id: str, body: ContentPipelineRun | None = None,
                 settings=Depends(get_settings)):
    body = body or ContentPipelineRun()
    return run_content_pipeline(settings, job_id, resume=body.resume)
