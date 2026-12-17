"""P4 distribution API: destinations, accounts/OAuth, distribution lifecycle.

Same contract conventions as M1-M5 (error envelope, dependency injection,
SQLite authority). Every external action is an explicit, operator-initiated
endpoint; nothing uploads automatically. The adapter factory can be
overridden via app.state.distribution_adapter_factory so tests substitute a
mocked platform.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse

from avp import errors
from avp.config import Settings
from avp.distribution.service import DistributionService
from avp.service.routes import get_conn, get_settings, get_storage
from avp.service.schemas_m6 import (
    DistributionCancel, DistributionConfirm, DistributionMetadataUpdate,
    DistributionPrepare, ManualPublication, OAuthComplete, OAuthDisconnect,
)
from avp.storage import StorageBackend

router = APIRouter()


def get_distribution_service(
    conn=Depends(get_conn), storage: StorageBackend = Depends(get_storage),
    settings: Settings = Depends(get_settings),
    request: Request = None,
) -> DistributionService:
    """Buildable per request; tests may override it (dependency_overrides)
    with a service bound to a mocked adapter."""
    override = getattr(request.app.state, "distribution_adapter_factory",
                       None) if request else None
    return DistributionService(conn, storage, settings,
                               adapter_factory=override)


# -- destinations / accounts -----------------------------------------------------
@router.get("/distribution/destinations")
def destinations(service: DistributionService = Depends(get_distribution_service)):
    return {"destinations": service.destinations()}


@router.get("/distribution/accounts")
def accounts(service: DistributionService = Depends(get_distribution_service)):
    return {"accounts": service.accounts()}


@router.post("/distribution/youtube/oauth/start")
def oauth_start(service: DistributionService = Depends(get_distribution_service)):
    return service.oauth_start()


@router.post("/distribution/youtube/oauth/complete")
def oauth_complete(body: OAuthComplete,
                   service: DistributionService = Depends(get_distribution_service)):
    return service.oauth_complete(body.code, state=body.state, label=body.label,
                                  actor=body.actor)


@router.get("/distribution/youtube/oauth/callback")
def oauth_callback(code: str, state: str | None = None,
                   service: DistributionService = Depends(get_distribution_service)):
    """The loopback redirect target: completes the operator's authorization
    and returns to the Studio. Tokens land in the credential store only."""
    try:
        result = service.oauth_complete(code, state=state)
    except errors.AVPError as exc:
        return RedirectResponse(
            url=f"/studio/#distribution-oauth-error:{exc.code}")
    return RedirectResponse(
        url="/studio/#distribution-oauth-connected:"
            f"{result.get('channel_title') or 'account'}")


@router.post("/distribution/accounts/{account_id}/disconnect")
def disconnect_account(account_id: str, body: OAuthDisconnect,
                       service: DistributionService = Depends(get_distribution_service)):
    return service.oauth_disconnect(account_id, actor=body.actor)


# -- eligibility --------------------------------------------------------------------
@router.get("/renders/{render_id}/distribution-eligibility")
def distribution_eligibility(render_id: str,
                             service: DistributionService = Depends(get_distribution_service)):
    return service.eligibility(render_id)


@router.get("/jobs/{job_id}/approved-renders")
def approved_renders(job_id: str,
                     service: DistributionService = Depends(get_distribution_service)):
    return {"job_id": job_id, "renders": service.approved_renders(job_id)}


# -- distribution lifecycle ------------------------------------------------------------
@router.post("/jobs/{job_id}/distributions", status_code=201)
def prepare_distribution(job_id: str, body: DistributionPrepare,
                         service: DistributionService = Depends(get_distribution_service)):
    return service.prepare(job_id, body.render_id, platform=body.platform,
                           metadata=body.metadata.model_dump(),
                           account_id=body.account_id)


@router.get("/jobs/{job_id}/distributions")
def list_distributions(job_id: str,
                       service: DistributionService = Depends(get_distribution_service)):
    return {"job_id": job_id, "distributions": service.list_for_job(job_id)}


@router.get("/distributions/{distribution_id}")
def get_distribution(distribution_id: str,
                     service: DistributionService = Depends(get_distribution_service)):
    return service.get(distribution_id)


@router.get("/distributions/{distribution_id}/attempts")
def distribution_attempts(distribution_id: str,
                          service: DistributionService = Depends(get_distribution_service)):
    return {"distribution_id": distribution_id,
            "attempts": service.attempts(distribution_id)}


@router.get("/distributions/{distribution_id}/metadata-revisions")
def distribution_metadata_revisions(
        distribution_id: str,
        service: DistributionService = Depends(get_distribution_service)):
    return {"distribution_id": distribution_id,
            "metadata_revisions": service.metadata_revisions(distribution_id)}


@router.post("/distributions/{distribution_id}/metadata")
def update_distribution_metadata(distribution_id: str,
                                 body: DistributionMetadataUpdate,
                                 service: DistributionService = Depends(get_distribution_service)):
    return service.update_metadata(distribution_id,
                                   body.metadata.model_dump())


@router.post("/distributions/{distribution_id}/preflight")
def distribution_preflight(distribution_id: str,
                           service: DistributionService = Depends(get_distribution_service)):
    return service.preflight(distribution_id)


@router.post("/distributions/{distribution_id}/confirm")
def distribution_confirm(distribution_id: str, body: DistributionConfirm,
                         service: DistributionService = Depends(get_distribution_service)):
    return service.confirm(distribution_id, body.actor)


@router.post("/distributions/{distribution_id}/initiate-upload")
def distribution_initiate(distribution_id: str, request: Request,
                          service: DistributionService = Depends(get_distribution_service)):
    background = getattr(request.app.state,
                         "distribution_background_uploads", True)
    return service.initiate_upload(distribution_id,
                                   background=background)


@router.post("/distributions/{distribution_id}/retry")
def distribution_retry(distribution_id: str, request: Request,
                       service: DistributionService = Depends(get_distribution_service)):
    background = getattr(request.app.state,
                         "distribution_background_uploads", True)
    return service.retry(distribution_id, background=background)


@router.post("/distributions/{distribution_id}/reconcile")
def distribution_reconcile(distribution_id: str,
                           service: DistributionService = Depends(get_distribution_service)):
    return service.reconcile(distribution_id)


@router.post("/distributions/{distribution_id}/refresh-publication")
def distribution_refresh(distribution_id: str,
                         service: DistributionService = Depends(get_distribution_service)):
    return service.refresh_publication(distribution_id)


@router.post("/distributions/{distribution_id}/cancel")
def distribution_cancel(distribution_id: str, body: DistributionCancel,
                        service: DistributionService = Depends(get_distribution_service)):
    return service.cancel(distribution_id, body.reason, body.actor)


# -- manual mode ---------------------------------------------------------------------------
@router.post("/distributions/{distribution_id}/export-package")
def distribution_export(distribution_id: str,
                        service: DistributionService = Depends(get_distribution_service)):
    return service.export_package(distribution_id)


@router.post("/distributions/{distribution_id}/record-manual-publication")
def distribution_manual(distribution_id: str, body: ManualPublication,
                        service: DistributionService = Depends(get_distribution_service)):
    return service.record_manual_publication(
        distribution_id, video_url=body.video_url, video_id=body.video_id,
        note=body.note, actor=body.actor)
