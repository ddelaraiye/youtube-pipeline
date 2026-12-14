"""M3 Creative Production API - characters, character versions, reference
assets, voice profiles, provider capability declarations, generation-request
lifecycle and rights/provenance.

Contract conventions are unchanged from M1/M2: consistent error envelope
{"error": {code, message, detail}}, same dependency-injection pattern, same
SQLite authority, same asset registry. No endpoint touches a live provider:
the only connected lanes are mocks; declared-but-unconnected lanes reject
during request validation (PROVIDER_NOT_CONNECTED) before any I/O; paid
lanes refuse while paid_ops_enabled=false.
"""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, File, Form, UploadFile

from avp import errors
from avp.creative.characters import CharacterRegistry
from avp.creative.generation import GenerationRequestRepo, GenerationService
from avp.creative.references import ReferenceManager
from avp.creative.rights import RIGHTS_STATUSES, RIGHTS_SUBJECT_TYPES, RightsRepo
from avp.creative.voice import VoiceProfileRegistry
from avp.service.routes import get_conn, get_settings, get_storage
from avp.service.schemas_m3 import (
    ApprovalUpdate, CharacterAssociation, CharacterCreate,
    CharacterRevision, CharacterVersionCreate, CharacterVersionStatus,
    GenerationCancel, GenerationRequestCreate, RightsAssert,
    VoiceProfileCreate,
)
from avp.storage import SOURCE_TYPES, StorageBackend

router = APIRouter()


def _storage(settings=Depends(get_settings)) -> StorageBackend:
    return StorageBackend(settings.storage_root)


def characters_repo(conn=Depends(get_conn)) -> CharacterRegistry:
    return CharacterRegistry(conn)


def voice_repo(conn=Depends(get_conn)) -> VoiceProfileRegistry:
    return VoiceProfileRegistry(conn)


def references_repo(conn=Depends(get_conn),
                    storage=Depends(_storage)) -> ReferenceManager:
    return ReferenceManager(conn, storage)


def rights_repo(conn=Depends(get_conn)) -> RightsRepo:
    return RightsRepo(conn)


def generation_service(conn=Depends(get_conn), storage=Depends(_storage),
                       settings=Depends(get_settings)) -> GenerationService:
    return GenerationService(conn, storage, settings)


# --------------------------------------------------------------------------
# characters (M3 §2: identity, versioning, freeze rule, continuity)
# --------------------------------------------------------------------------
@router.post("/characters", status_code=201)
def create_character(body: CharacterCreate,
                     repo: CharacterRegistry = Depends(characters_repo)):
    return repo.create(name=body.name, description=body.description,
                       narrative_role=body.narrative_role,
                       personality=body.personality,
                       backstory=body.backstory, ownership=body.ownership)


@router.get("/characters")
def list_characters(status: str | None = None,
                    repo: CharacterRegistry = Depends(characters_repo)):
    return repo.list(status=status)


@router.get("/characters/{character_id}")
def get_character(character_id: str,
                  repo: CharacterRegistry = Depends(characters_repo)):
    return repo.get(character_id)


@router.post("/characters/{character_id}/versions", status_code=201)
def create_character_version(character_id: str, body: CharacterVersionCreate,
                             repo: CharacterRegistry = Depends(characters_repo)):
    return repo.create_version(
        character_id, visual_identity=body.visual_identity,
        voice_identity=body.voice_identity,
        voice_profile_id=body.voice_profile_id,
        continuity_rules=body.continuity_rules,
        approved_reference_ids=body.approved_reference_ids,
        change_note=body.change_note)


@router.post("/characters/{character_id}/revise", status_code=201)
def revise_character(character_id: str, body: CharacterRevision,
                     repo: CharacterRegistry = Depends(characters_repo)):
    """A revision creates a NEW version; previously approved versions are
    never silently altered (directive §2)."""
    return repo.revise(character_id, change_note=body.change_note,
                       visual_identity=body.visual_identity,
                       voice_identity=body.voice_identity,
                       voice_profile_id=body.voice_profile_id,
                       continuity_rules=body.continuity_rules,
                       approved_reference_ids=body.approved_reference_ids)


@router.get("/characters/{character_id}/versions")
def list_character_versions(character_id: str,
                            repo: CharacterRegistry = Depends(characters_repo)):
    repo.get(character_id)
    return repo.list_versions(character_id, include_archived=True)


@router.get("/character-versions/{character_version_id}")
def get_character_version(character_version_id: str,
                          repo: CharacterRegistry = Depends(characters_repo)):
    return repo.get_version(character_version_id)


@router.post("/character-versions/{character_version_id}/status")
def set_character_version_status(character_version_id: str,
                                 body: CharacterVersionStatus,
                                 repo: CharacterRegistry = Depends(characters_repo)):
    return repo.set_version_status(character_version_id, body.status,
                                   reason=body.reason)


@router.post("/character-versions/{character_version_id}/associations",
             status_code=201)
def associate_character_version(character_version_id: str,
                                body: CharacterAssociation,
                                repo: CharacterRegistry = Depends(characters_repo)):
    """Exact-version scene/shot association; freezes the version (DATA_MODEL
    §3.7) and mirrors a CHARACTER_VERSION reference onto the M2 surface."""
    return repo.associate(character_version_id, job_id=body.job_id,
                          scene_id=body.scene_id, shot_id=body.shot_id,
                          role_in_scene=body.role_in_scene)


@router.get("/jobs/{job_id}/character-associations")
def list_character_associations(job_id: str,
                                repo: CharacterRegistry = Depends(characters_repo)):
    return repo.list_associations(job_id)


# --------------------------------------------------------------------------
# voice profiles (M3 §4: provider-independent voice identities)
# --------------------------------------------------------------------------
@router.post("/voice-profiles", status_code=201)
def create_voice_profile(body: VoiceProfileCreate,
                         repo: VoiceProfileRegistry = Depends(voice_repo)):
    return repo.create(name=body.name, intended_role=body.intended_role,
                       language=body.language,
                       accent_description=body.accent_description,
                       voice_characteristics=body.voice_characteristics,
                       delivery_instructions=body.delivery_instructions,
                       speaking_pace=body.speaking_pace,
                       emotional_range=body.emotional_range,
                       provider_preference=body.provider_preference,
                       provider_config=body.provider_config,
                       rights_consent=body.rights_consent)


@router.get("/voice-profiles")
def list_voice_profiles(intended_role: str | None = None,
                        repo: VoiceProfileRegistry = Depends(voice_repo)):
    return repo.list(intended_role=intended_role)


@router.get("/voice-profiles/{voice_profile_id}")
def get_voice_profile(voice_profile_id: str,
                      repo: VoiceProfileRegistry = Depends(voice_repo)):
    return repo.get(voice_profile_id)


@router.post("/voice-profiles/{voice_profile_id}/archive")
def archive_voice_profile(voice_profile_id: str,
                          repo: VoiceProfileRegistry = Depends(voice_repo)):
    return repo.archive(voice_profile_id)


# --------------------------------------------------------------------------
# reference assets (M3 §3: registered assets, never untracked files)
# --------------------------------------------------------------------------
@router.post("/references", status_code=201)
def register_reference(
        file: UploadFile = File(...),
        reference_category: str = Form(...),
        character_id: str | None = Form(None),
        character_version_id: str | None = Form(None),
        environment_label: str | None = Form(None),
        asset_type: str | None = Form(None),
        mime_type: str | None = Form(None),
        job_id: str | None = Form(None),
        source_type: str = Form("external_import"),
        license_metadata: str | None = Form(None),
        repo: ReferenceManager = Depends(references_repo)):
    if source_type not in SOURCE_TYPES:
        raise errors.InvalidStateValueError(
            f"source_type must be one of {sorted(SOURCE_TYPES)}")
    lic = json.loads(license_metadata) if license_metadata else None
    data = file.file.read()
    return repo.register(
        data=data, file_name=file.filename or "reference.bin",
        reference_category=reference_category, character_id=character_id,
        character_version_id=character_version_id,
        environment_label=environment_label, asset_type=asset_type,
        mime_type=mime_type, job_id=job_id, source_type=source_type,
        license_metadata=lic)


@router.get("/references")
def list_references(reference_category: str | None = None,
                    character_id: str | None = None,
                    character_version_id: str | None = None,
                    environment_label: str | None = None,
                    include_superseded: bool = False,
                    job_id: str | None = None,
                    repo: ReferenceManager = Depends(references_repo)):
    return repo.list(reference_category=reference_category,
                     character_id=character_id,
                     character_version_id=character_version_id,
                     environment_label=environment_label,
                     include_superseded=include_superseded, job_id=job_id)


@router.get("/references/{reference_id}")
def get_reference(reference_id: str,
                  repo: ReferenceManager = Depends(references_repo)):
    return repo.get(reference_id)


@router.post("/references/{reference_id}/approval")
def approve_reference(reference_id: str, body: ApprovalUpdate,
                      repo: ReferenceManager = Depends(references_repo)):
    return repo.set_approval(reference_id, body.status,
                             license_metadata=body.license_metadata)


@router.post("/references/{reference_id}/supersede", status_code=201)
def supersede_reference(reference_id: str,
                        file: UploadFile = File(...),
                        source_type: str = Form("external_import"),
                        license_metadata: str | None = Form(None),
                        repo: ReferenceManager = Depends(references_repo)):
    if source_type not in SOURCE_TYPES:
        raise errors.InvalidStateValueError(
            f"source_type must be one of {sorted(SOURCE_TYPES)}")
    lic = json.loads(license_metadata) if license_metadata else None
    data = file.file.read()
    return repo.supersede(reference_id, data=data,
                          file_name=file.filename,
                          source_type=source_type,
                          license_metadata=lic)


# --------------------------------------------------------------------------
# generation requests (M3 §6: provider-independent lifecycle)
# --------------------------------------------------------------------------
@router.post("/jobs/{job_id}/generation-requests", status_code=201)
def create_generation_request(job_id: str, body: GenerationRequestCreate,
                              service: GenerationService = Depends(generation_service)):
    return service.repos.create(
        job_id, provider_id=body.provider_id, operation=body.operation,
        prompt=body.prompt, parameters=body.parameters,
        scene_id=body.scene_id, shot_id=body.shot_id,
        character_version_ids=body.character_version_ids,
        reference_asset_ids=body.reference_asset_ids,
        voice_profile_id=body.voice_profile_id,
        manifest_id=body.manifest_id, manifest_version=body.manifest_version,
        route_id=body.route_id)


@router.get("/jobs/{job_id}/generation-requests")
def list_generation_requests(job_id: str, status: str | None = None,
                             service: GenerationService = Depends(generation_service)):
    return service.repos.list(job_id, status=status)


@router.get("/generation-requests/{request_id}")
def get_generation_request(request_id: str,
                           service: GenerationService = Depends(generation_service)):
    return service.repos.get(request_id)


@router.get("/generation-requests/{request_id}/attempts")
def generation_request_attempts(request_id: str,
                                conn=Depends(get_conn),
                                service: GenerationService = Depends(generation_service)):
    req = service.repos.get(request_id)
    rows = conn.execute(
        "SELECT * FROM generation_jobs WHERE job_id=? AND operation_key LIKE"
        " ? ORDER BY attempt", (req["job_id"],
                                f"%:{request_id}:%")).fetchall()
    return [dict(r) for r in rows]


@router.post("/generation-requests/{request_id}/validate")
def validate_generation_request(request_id: str,
                                service: GenerationService = Depends(generation_service)):
    """Capability + rights validation (directive §5/§7). Ready requests are
    idempotent; invalid requests REJECT with actionable reasons."""
    return service.validate(request_id)


@router.post("/generation-requests/{request_id}/execute")
def execute_generation_request(request_id: str,
                               service: GenerationService = Depends(generation_service)):
    """Mock-lane execution; in-flight/lost-success states are reconciled
    (DATA_MODEL §6), never blind-retried."""
    return service.execute(request_id)


@router.post("/generation-requests/{request_id}/retry")
def retry_generation_request(request_id: str,
                             service: GenerationService = Depends(generation_service)):
    return service.retry(request_id)


@router.post("/generation-requests/{request_id}/cancel")
def cancel_generation_request(request_id: str, body: GenerationCancel,
                              service: GenerationService = Depends(generation_service)):
    return service.cancel(request_id, reason=body.reason)


@router.post("/generation-requests/{request_id}/expire")
def expire_generation_request(request_id: str,
                              service: GenerationService = Depends(generation_service)):
    return service.expire(request_id)


@router.post("/generation-requests/{request_id}/import", status_code=201)
def complete_import(request_id: str,
                    file: UploadFile = File(...),
                    source_type: str = Form("external_import"),
                    license_metadata: str = Form(...),
                    notes: str | None = Form(None),
                    service: GenerationService = Depends(generation_service)):
    """IMPORT_REQUIRED → COMPLETED: register human-produced media into the
    SAME asset registry with provenance + rights."""
    if source_type not in SOURCE_TYPES:
        raise errors.InvalidStateValueError(
            f"source_type must be one of {sorted(SOURCE_TYPES)}")
    lic = json.loads(license_metadata)
    data = file.file.read()
    return service.complete_import(
        request_id, data=data, file_name=file.filename or "import.bin",
        mime_type=None, license_metadata=lic, source_type=source_type,
        notes=notes)


# --------------------------------------------------------------------------
# rights & provenance (M3 §7)
# --------------------------------------------------------------------------
@router.post("/rights", status_code=201)
def assert_rights(body: RightsAssert,
                  repo: RightsRepo = Depends(rights_repo)):
    return repo.assert_status(
        subject_type=body.subject_type, subject_id=body.subject_id,
        rights_status=body.rights_status, evidence=body.evidence,
        conditions=body.conditions, evaluator=body.evaluator,
        notes=body.notes)


@router.get("/rights")
def list_rights(subject_type: str | None = None,
                subject_id: str | None = None,
                repo: RightsRepo = Depends(rights_repo)):
    return repo.list(subject_type=subject_type, subject_id=subject_id)


@router.get("/rights/{rights_id}")
def get_rights(rights_id: str, repo: RightsRepo = Depends(rights_repo)):
    return repo.get(rights_id)
