"""M1 service API - job / asset / manifest / allowance / health endpoints
(IMPLEMENTATION_ROADMAP M1) with consistent error responses.
"""
from __future__ import annotations

import hashlib
import json

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse

from avp import __version__, db, errors
from avp.config import Settings
from avp.events import list_events
from avp.ledger import AllowanceLedger
from avp.ledger import ALLOWANCE_CLASSES, UNIT_TYPES, WINDOW_TYPES
from avp.operations import Operations, build_key
from avp.providers.mock import MockFreeProvider, MockPaidProvider
from avp.repos import AssetsRepo, JobsRepo, ManifestsRepo
from avp.service.schemas import (
    AllowanceWindowCreate, ApprovalUpdate, CheckpointCreate, ConsumeRequest,
    DependencyCreate, FailureCreate, JobCreate, ManifestCreate, OperationRun,
    ProviderExecute, TransitionCreate,
)
from avp.storage import SOURCE_TYPES, StorageBackend

router = APIRouter()


# --------------------------------------------------------------------------
# dependencies
# --------------------------------------------------------------------------
def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_conn(settings: Settings = Depends(get_settings)):
    conn = db.connect(settings.db_path)
    try:
        yield conn
    finally:
        conn.close()


def get_storage(settings: Settings = Depends(get_settings)) -> StorageBackend:
    return StorageBackend(settings.storage_root)


def jobs_repo(conn=Depends(get_conn)) -> JobsRepo:
    return JobsRepo(conn)


# --------------------------------------------------------------------------
# health
# --------------------------------------------------------------------------
@router.get("/health")
def health(conn=Depends(get_conn), settings: Settings = Depends(get_settings)):
    mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
    return {
        "status": "ok",
        "app_version": __version__,
        "env": settings.env_name,
        "db_path": str(settings.db_path),
        "wal_mode": mode == "wal",
        "schema_migrations": db.migration_version(conn),
        "paid_ops_enabled": settings.paid_ops_enabled,
        "storage_root": str(settings.storage_root),
    }


# --------------------------------------------------------------------------
# production jobs
# --------------------------------------------------------------------------
@router.post("/jobs", status_code=201)
def create_job(body: JobCreate, repo: JobsRepo = Depends(jobs_repo)):
    return repo.create(
        title=body.title, idea_text=body.idea_text, channel_id=body.channel_id,
        profile_id=body.profile_id, profile_version=body.profile_version,
        budget_cap_minor=body.budget_cap_minor, budget_currency=body.budget_currency,
    )


@router.get("/jobs")
def list_jobs(state: str | None = None, limit: int = 50, offset: int = 0,
              repo: JobsRepo = Depends(jobs_repo)):
    return repo.list(state=state, limit=limit, offset=offset)


@router.get("/jobs/{job_id}")
def get_job(job_id: str, repo: JobsRepo = Depends(jobs_repo)):
    return repo.get(job_id)


@router.post("/jobs/{job_id}/transitions", status_code=201)
def transition(job_id: str, body: TransitionCreate, repo: JobsRepo = Depends(jobs_repo)):
    return repo.transition(job_id, body.to_state, actor=body.actor, reason=body.reason)


@router.get("/jobs/{job_id}/transitions")
def transitions(job_id: str, repo: JobsRepo = Depends(jobs_repo)):
    return repo.transitions(job_id)


@router.get("/jobs/{job_id}/events")
def job_events(job_id: str, limit: int = 100, offset: int = 0,
               repo: JobsRepo = Depends(jobs_repo), conn=Depends(get_conn)):
    repo.get(job_id)
    return list_events(conn, job_id, limit=limit, offset=offset)


@router.post("/jobs/{job_id}/failures")
def record_failure(job_id: str, body: FailureCreate, repo: JobsRepo = Depends(jobs_repo)):
    return repo.record_failure(job_id, error_class=body.error_class,
                               detail=body.detail, actor=body.actor,
                               operation=body.operation)


@router.post("/jobs/{job_id}/checkpoints", status_code=201)
def write_checkpoint(job_id: str, body: CheckpointCreate,
                     repo: JobsRepo = Depends(jobs_repo)):
    return repo.write_checkpoint(job_id, body.stage,
                                 manifest_version=body.manifest_version,
                                 payload_uri=body.payload_uri)


@router.get("/jobs/{job_id}/resume")
def resume_plan(job_id: str, repo: JobsRepo = Depends(jobs_repo)):
    return repo.resume_plan(job_id)


# --------------------------------------------------------------------------
# manifests
# --------------------------------------------------------------------------
@router.post("/jobs/{job_id}/manifests", status_code=201)
def create_manifest(job_id: str, body: ManifestCreate, conn=Depends(get_conn),
                    storage: StorageBackend = Depends(get_storage)):
    return ManifestsRepo(conn, storage).create(job_id, body.content)


@router.get("/jobs/{job_id}/manifests")
def list_manifests(job_id: str, conn=Depends(get_conn),
                   storage: StorageBackend = Depends(get_storage)):
    return ManifestsRepo(conn, storage).list(job_id)


@router.get("/jobs/{job_id}/manifests/{manifest_id}")
def get_manifest(job_id: str, manifest_id: str, conn=Depends(get_conn),
                 storage: StorageBackend = Depends(get_storage)):
    return ManifestsRepo(conn, storage).get(job_id, manifest_id)


@router.get("/jobs/{job_id}/manifests/{manifest_id}/content")
def manifest_content(job_id: str, manifest_id: str, conn=Depends(get_conn),
                     storage: StorageBackend = Depends(get_storage)):
    m = ManifestsRepo(conn, storage).get(job_id, manifest_id)
    raw = storage.read_bytes(m["content_uri"]).decode("utf-8")
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {"raw": raw}


# NOTE: POST /jobs/{job_id}/manifests/{manifest_id}/validate moved to the M2
# router (routes_m2.py), where validation is GATED (M2 directive §H): the
# manifest is marked validated only when the validator passes and no
# production blockers remain. The old unconditional mark is gone by design.


# --------------------------------------------------------------------------
# assets
# --------------------------------------------------------------------------
@router.post("/jobs/{job_id}/assets", status_code=201)
def register_asset(job_id: str,
                   file: UploadFile = File(...),
                   asset_type: str = Form(...),
                   source_type: str = Form("system_generated"),
                   mime_type: str | None = Form(None),
                   provider_id: str | None = Form(None),
                   provider_job_id: str | None = Form(None),
                   model_id: str | None = Form(None),
                   generation_prompt: str | None = Form(None),
                   license_metadata: str | None = Form(None),
                   conn=Depends(get_conn),
                   storage: StorageBackend = Depends(get_storage)):
    if source_type not in SOURCE_TYPES:
        raise errors.InvalidStateValueError(
            f"source_type must be one of {sorted(SOURCE_TYPES)}")
    lic = json.loads(license_metadata) if license_metadata else None
    data = file.file.read()
    return AssetsRepo(conn, storage).register(
        asset_type=asset_type, file_name=file.filename or "asset.bin", data=data,
        job_id=job_id, mime_type=mime_type, source_type=source_type,
        provider_id=provider_id, provider_job_id=provider_job_id, model_id=model_id,
        generation_prompt=generation_prompt, license_metadata=lic)


@router.get("/jobs/{job_id}/assets")
def list_assets(job_id: str, asset_type: str | None = None, conn=Depends(get_conn),
                storage: StorageBackend = Depends(get_storage)):
    return AssetsRepo(conn, storage).list(job_id, asset_type)


@router.get("/assets/{asset_id}")
def get_asset(asset_id: str, conn=Depends(get_conn),
              storage: StorageBackend = Depends(get_storage)):
    return AssetsRepo(conn, storage).get(asset_id)


@router.post("/assets/{asset_id}/approval")
def set_approval(asset_id: str, body: ApprovalUpdate, conn=Depends(get_conn),
                 storage: StorageBackend = Depends(get_storage)):
    return AssetsRepo(conn, storage).set_approval_status(
        asset_id, body.approval_status, license_metadata=body.license_metadata)


@router.post("/assets/{asset_id}/supersede", status_code=201)
def supersede_asset(asset_id: str,
                    file: UploadFile = File(...),
                    source_type: str = Form("system_generated"),
                    license_metadata: str | None = Form(None),
                    conn=Depends(get_conn),
                    storage: StorageBackend = Depends(get_storage)):
    lic = json.loads(license_metadata) if license_metadata else None
    return AssetsRepo(conn, storage).supersede(
        asset_id, data=file.file.read(), file_name=file.filename,
        source_type=source_type, license_metadata=lic)


@router.post("/assets/{asset_id}/dependencies", status_code=201)
def add_dependency(asset_id: str, body: DependencyCreate, conn=Depends(get_conn),
                   storage: StorageBackend = Depends(get_storage)):
    return AssetsRepo(conn, storage).add_dependency(
        asset_id, depends_on_asset_id=body.depends_on_asset_id,
        depends_on_kind=body.depends_on_kind, depends_on_ref=body.depends_on_ref,
        component=body.component)


@router.get("/assets/{asset_id}/content")
def asset_content(asset_id: str, conn=Depends(get_conn),
                  storage: StorageBackend = Depends(get_storage)):
    asset = AssetsRepo(conn, storage).get(asset_id)
    data = storage.read_bytes(asset["storage_uri"])
    return JSONResponse(content={
        "asset_id": asset_id, "sha256": asset["sha256"],
        "computed_sha256": hashlib.sha256(data).hexdigest(),
        "file_size": len(data), "base64_urlsafe": False,
        "content_bytes_preview": data[:32].decode("utf-8", errors="replace"),
    })


@router.get("/assets/{asset_id}/file")
def asset_file(asset_id: str, conn=Depends(get_conn),
               storage: StorageBackend = Depends(get_storage)):
    """Serve the registered asset's stored bytes so the Studio can inspect
    and play back images, audio and video in the browser. Read-only view
    over the SAME StorageBackend - no second media store is introduced.
    The metadata + checksum endpoint above remains the integrity reference."""
    asset = AssetsRepo(conn, storage).get(asset_id)
    path = storage.local_path(asset["storage_uri"])
    return FileResponse(str(path), media_type=asset.get("mime_type")
                        or "application/octet-stream")


# --------------------------------------------------------------------------
# allowance
# --------------------------------------------------------------------------
@router.get("/allowance/status")
def allowance_status(provider_id: str | None = None, conn=Depends(get_conn)):
    return {"windows": AllowanceLedger(conn).status(provider_id)}


@router.post("/allowance/windows", status_code=201)
def ensure_window(body: AllowanceWindowCreate, conn=Depends(get_conn)):
    if body.allowance_class not in ALLOWANCE_CLASSES:
        raise errors.InvalidStateValueError(
            f"allowance_class must be one of {sorted(ALLOWANCE_CLASSES)}")
    if body.window_type not in WINDOW_TYPES:
        raise errors.InvalidStateValueError(
            f"window_type must be one of {sorted(WINDOW_TYPES)}")
    if body.units_type not in UNIT_TYPES:
        raise errors.InvalidStateValueError(
            f"units_type must be one of {sorted(UNIT_TYPES)}")
    return AllowanceLedger(conn).ensure_window(
        body.provider_id, body.allowance_class, body.window_type,
        body.units_granted, body.units_type)


@router.post("/allowance/consume")
def consume(body: ConsumeRequest, conn=Depends(get_conn)):
    ledger = AllowanceLedger(conn)
    result = ledger.consume(body.provider_id, body.units, job_id=body.job_id,
                            operation=body.operation, model_id=body.model_id)
    if body.job_id:
        JobsRepo(conn).refresh_spent(body.job_id)
    return result


# --------------------------------------------------------------------------
# operation-key mechanics (idempotency + recovery)
# --------------------------------------------------------------------------
@router.post("/operations/run")
def run_operation(body: OperationRun, conn=Depends(get_conn)):
    ops = Operations(conn)
    key = build_key(body.job_id, body.stage, body.target_id, body.operation,
                    body.attempt_intent)
    outcome = ops.run_idempotent(
        key=key, job_id=body.job_id, stage=body.stage, operation=body.operation,
        target_id=body.target_id, attempt_intent=body.attempt_intent,
        execute=lambda: {
            "echo": body.payload,
            "digest": hashlib.sha256(
                json.dumps(body.payload, sort_keys=True, default=str).encode()
            ).hexdigest(),
        },
    )
    return {"operation_key": key, **outcome}


@router.get("/operations/{operation_key}")
def get_operation(operation_key: str, conn=Depends(get_conn)):
    rec = Operations(conn).lookup(operation_key)
    if rec is None:
        raise errors.NotFoundError(f"operation key {operation_key!r} not found")
    return rec


# --------------------------------------------------------------------------
# mock providers (no network, deterministic; demonstrate the paid gate)
# --------------------------------------------------------------------------
@router.post("/providers/mock_free/execute")
def mock_free_execute(body: ProviderExecute, conn=Depends(get_conn),
                      settings: Settings = Depends(get_settings)):
    adapter = MockFreeProvider(conn, settings, job_id=body.job_id)
    return adapter.execute(body.operation, body.payload)


@router.post("/providers/mock_paid/execute")
def mock_paid_execute(body: ProviderExecute, conn=Depends(get_conn),
                      settings: Settings = Depends(get_settings)):
    adapter = MockPaidProvider(conn, settings, job_id=body.job_id)
    return adapter.execute(body.operation, body.payload)
