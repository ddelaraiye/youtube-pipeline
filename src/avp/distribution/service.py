"""Distribution lifecycle service (P4): preparation, metadata, preflight,
operator confirmation, upload execution, publication tracking, retries.

Separation guarantees (P4 directive §9):
  1. approving a render          -> P3 ApprovalService (unchanged)
  2. preparing a distribution    -> prepare()   (binds the EXACT approved render)
  3. confirming settings         -> confirm()   (explicit operator action)
  4. initiating the upload       -> initiate_upload() (explicit operator action)

Nothing here changes production job state: the job stays where the approval
flow left it (APPROVED / APPROVAL_VERIFIED). Publishing failures are recorded
on the distribution row and its attempt history - never on the production.
The approved state machine's PUBLISH rows remain reserved for a later
milestone; P4 does not drive them because they lack failure-safe backward
transitions.

The approval gate is enforced at PREPARE and re-verified at PREFLIGHT via the
P3 consumption-time verification (ApprovalService.verify - re-hash of the
actual output bytes). A distribution whose approval is invalidated (e.g. by a
newer render) can never start an upload.

Upload execution runs either synchronously (tests, manual control) or on a
daemon thread with its OWN SQLite connection (progress persists to the
attempt row, so the Studio can poll safely). Retries are explicit operator
actions with four clearly separated situations: never initiated, interrupted
(resume the session), outcome unknown (reconcile first), completed (never
duplicate). """
from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
from pathlib import Path

from avp import errors
from avp.config import Settings
from avp.db import connect, utc_now_iso
from avp.distribution.base import (
    DistributionAdapter,
    PlatformAdapterError,
    PlatformAuthExpired,
    PlatformOutcomeUnknown,
    PlatformUploadInterrupted,
    retry_semantics,
)
from avp.distribution.youtube import YouTubeAdapter, video_url_for
from avp.events import record_event
from avp.ids import new_id
from avp.logging_setup import get_logger, log
from avp.qa.approvals import ApprovalService
from avp.repos import JobsRepo
from avp.storage import StorageBackend

log_ = get_logger("avp.distribution.service")

LIVE_STATUSES = ("READY", "CONFIRMED", "UPLOADING", "PROCESSING")
DISTRIBUTION_STATUSES = ("READY", "CONFIRMED", "UPLOADING", "PROCESSING",
                         "COMPLETED", "FAILED", "CANCELLED")
ATTEMPT_STATES = ("UPLOADING", "INTERRUPTED", "OUTCOME_UNKNOWN",
                  "COMPLETED", "FAILED")
MANUAL_SOURCE = "MANUAL"
ADAPTER_SOURCE = "ADAPTER"
THUMBNAIL_MAX_BYTES = 2 * 1024 * 1024  # YouTube thumbnails.set limit


def _dumps(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def canonical_metadata_sha256(metadata: dict) -> str:
    return hashlib.sha256(
        _dumps(metadata).encode("utf-8")).hexdigest()


def default_adapter_factory(settings: Settings):
    """First destination: YouTube. Future platforms register adapters in
    avp.distribution.base and extend this factory."""
    def factory(platform: str) -> DistributionAdapter:
        if platform == "youtube":
            return YouTubeAdapter(settings)
        raise errors.InvalidStateValueError(
            f"no distribution adapter available for platform {platform!r}",
            allowed=["youtube"])
    return factory


def video_id_from_url(url: str) -> str | None:
    url = (url or "").strip()
    for marker in ("watch?v=", "/shorts/", "youtu.be/", "/embed/"):
        if marker in url:
            tail = url.split(marker, 1)[1]
            for stop in ("&", "?", "#", "/"):
                tail = tail.split(stop, 1)[0]
            if tail:
                return tail
    return None


class DistributionService:
    def __init__(self, conn: sqlite3.Connection, storage: StorageBackend,
                 settings: Settings, adapter_factory=None):
        self.conn = conn
        self.storage = storage
        self.settings = settings
        self.jobs = JobsRepo(conn)
        self._adapter_factory = adapter_factory or \
            default_adapter_factory(settings)

    # -- adapters --------------------------------------------------------------
    def _adapter(self, platform: str) -> DistributionAdapter:
        return self._adapter_factory(platform)

    # -- persistence helpers -----------------------------------------------------
    @staticmethod
    def _row_to_dict(row) -> dict:
        d = dict(row)
        for key in ("preflight_json",):
            if d.get(key):
                d[key.replace("_json", "")] = json.loads(d.pop(key))
            else:
                d.pop(key, None)
        return d

    def _load(self, distribution_id: str) -> dict:
        row = self.conn.execute(
            "SELECT * FROM distribution_jobs WHERE distribution_id=?",
            (distribution_id,)).fetchone()
        if row is None:
            raise errors.NotFoundError(
                f"distribution {distribution_id!r} not found")
        return self._row_to_dict(row)

    def _touch(self, distribution_id: str, **columns) -> None:
        if not columns:
            return
        sets = ", ".join(f"{k}=?" for k in columns)
        self.conn.execute(
            f"UPDATE distribution_jobs SET {sets}, updated_at=?"
            f" WHERE distribution_id=?",
            (*columns.values(), utc_now_iso(), distribution_id))

    def get(self, distribution_id: str) -> dict:
        dist = self._load(distribution_id)
        dist["attempts"] = self.attempts(distribution_id)
        last = dist["attempts"][-1] if dist["attempts"] else None
        dist["last_attempt"] = last
        dist["metadata"] = self.latest_metadata(distribution_id)
        approval_row = self.conn.execute(
            "SELECT approval_id, status, render_identity, output_sha256,"
            " approver, invalidated_reason FROM render_approvals WHERE"
            " approval_id=?", (dist["approval_id"],)).fetchone()
        dist["approval"] = dict(approval_row) if approval_row else None
        return dist

    def list_for_job(self, job_id: str) -> list[dict]:
        self.jobs.get(job_id)
        rows = self.conn.execute(
            "SELECT * FROM distribution_jobs WHERE job_id=?"
            " ORDER BY created_at, rowid", (job_id,)).fetchall()
        return [self._row_to_dict(r) for r in rows]

    def attempts(self, distribution_id: str) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM distribution_upload_attempts WHERE"
            " distribution_id=? ORDER BY attempt_no",
            (distribution_id,)).fetchall()
        return [dict(r) for r in rows]

    def metadata_revisions(self, distribution_id: str) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM distribution_metadata_revisions WHERE"
            " distribution_id=? ORDER BY revision_no",
            (distribution_id,)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["metadata"] = json.loads(d.pop("metadata_json"))
            out.append(d)
        return out

    def latest_metadata(self, distribution_id: str) -> dict:
        row = self.conn.execute(
            "SELECT metadata_json FROM distribution_metadata_revisions WHERE"
            " distribution_id=? ORDER BY revision_no DESC LIMIT 1",
            (distribution_id,)).fetchone()
        return json.loads(row["metadata_json"]) if row else {}

    # -- render eligibility ---------------------------------------------------------
    def _render(self, render_id: str) -> dict:
        row = self.conn.execute("SELECT * FROM renders WHERE render_id=?",
                                (render_id,)).fetchone()
        if row is None:
            raise errors.NotFoundError(f"render {render_id!r} not found")
        return dict(row)

    def _output_path(self, render: dict) -> Path:
        row = self.conn.execute(
            "SELECT storage_uri FROM assets WHERE asset_id=?",
            (render["output_asset_id"],)).fetchone()
        if row is None:
            raise errors.DistributionRenderUnavailableError(
                "the approved render has no registered output asset",
                reason="OUTPUT_FILE_MISSING")
        try:
            path = self.storage.local_path(row["storage_uri"])
        except errors.AVPError as exc:
            raise errors.DistributionRenderUnavailableError(
                f"render output unavailable from storage: {exc}",
                reason="OUTPUT_FILE_MISSING") from exc
        if not path.is_file():
            raise errors.DistributionRenderUnavailableError(
                "render output file is missing from storage",
                reason="OUTPUT_FILE_MISSING")
        return path

    def _active_approval(self, render_id: str) -> dict:
        row = self.conn.execute(
            "SELECT * FROM render_approvals WHERE render_id=? AND"
            " status='ACTIVE' ORDER BY created_at DESC LIMIT 1",
            (render_id,)).fetchone()
        if row is None:
            raise errors.DistributionNotApprovedError(
                "render has no ACTIVE approval; approve it in the Review"
                " workspace first", render_id=render_id)
        return dict(row)

    def _check_binding(self, render: dict, approval: dict) -> None:
        if approval["render_identity"] != render["render_identity"] or \
                approval["output_sha256"] != render["output_sha256"]:
            raise errors.DistributionNotApprovedError(
                "the approval binding no longer matches this render"
                " (identity or checksum mismatch); approve the exact render"
                " again", render_id=render["render_id"],
                approval_id=approval["approval_id"])

    def _verify_render(self, approval_id: str) -> dict:
        """Consumption-time verification through the P3 gate: re-hashes the
        actual output bytes. Refusals map to distribution-specific errors;
        the underlying approval is invalidated by ApprovalService itself."""
        approvals = ApprovalService(self.conn, self.storage)
        try:
            return approvals.verify(approval_id)
        except errors.ApprovalVerificationFailed as exc:
            reason = getattr(exc, "extra", {}).get("expected")
            detail = "output bytes no longer match the approved checksum" \
                if reason else "approved output failed verification"
            raise errors.DistributionRenderUnavailableError(
                detail, approval_id=approval_id,
                reason="CONSUMPTION_CHECKSUM_MISMATCH") from exc
        except errors.ApprovalStateError as exc:
            raise errors.DistributionNotApprovedError(
                "the approval is no longer ACTIVE; distribution refused",
                approval_id=approval_id) from exc

    def eligibility(self, render_id: str) -> dict:
        """No-side-effect eligibility view for the Studio's distribution
        start screen (full verification happens at prepare/preflight)."""
        blockers: list[dict] = []
        render = None
        approval = None
        try:
            render = self._render(render_id)
        except errors.NotFoundError:
            blockers.append({"code": "RENDER_NOT_FOUND",
                             "detail": f"render {render_id} does not exist"})
        if render and render["status"] != "COMPLETED":
            blockers.append({"code": "RENDER_NOT_COMPLETED",
                             "detail": f"render status is"
                                       f" {render['status']}"})
        if render is not None:
            try:
                approval = self._active_approval(render_id)
                self._check_binding(render, approval)
            except errors.AVPError as exc:
                blockers.append({"code": "NO_VALID_APPROVAL",
                                 "detail": exc.detail})
            else:
                path = None
                try:
                    path = self._output_path(render)
                except errors.AVPError as exc:
                    blockers.append({"code": "OUTPUT_UNAVAILABLE",
                                     "detail": exc.detail})
                if path is not None:
                    actual_size = path.stat().st_size
                    if actual_size != (render.get("output_file_size") or -1):
                        blockers.append({
                            "code": "SIZE_MISMATCH",
                            "detail": f"output file size {actual_size} does"
                                      f" not match the render record"
                                      f" {render.get('output_file_size')}"})
        return {
            "render_id": render_id,
            "eligible": not blockers,
            "blockers": blockers,
            "render": render,
            "approval": approval,
        }

    def approved_renders(self, job_id: str) -> list[dict]:
        """Completed renders of the job with their ACTIVE approval binding -
        the Studio's distribution start list."""
        self.jobs.get(job_id)
        rows = self.conn.execute(
            "SELECT r.*, a.approval_id AS approval_id, a.approver,"
            " a.verified_at, a.verified_sha256 FROM renders r"
            " LEFT JOIN render_approvals a ON a.render_id = r.render_id"
            " AND a.status='ACTIVE' WHERE r.job_id=? AND r.status='COMPLETED'"
            " ORDER BY r.created_at, r.rowid", (job_id,)).fetchall()
        out = []
        for row in rows:
            item = dict(row)
            item["eligible"] = item["approval_id"] is not None
            out.append(item)
        return out

    # -- validation -------------------------------------------------------------------
    def _validate_thumbnail(self, job_id: str, metadata: dict) -> None:
        asset_id = (metadata or {}).get("thumbnail_asset_id")
        if not asset_id:
            return
        row = self.conn.execute("SELECT * FROM assets WHERE asset_id=?",
                                (asset_id,)).fetchone()
        if row is None:
            raise errors.DistributionMetadataInvalid(
                "thumbnail asset not found", errors=[f"thumbnail_asset_id:"
                                                     f" {asset_id} not found"])
        asset = dict(row)
        if asset["asset_type"] != "THUMBNAIL":
            raise errors.DistributionMetadataInvalid(
                "thumbnail must be a registered THUMBNAIL asset",
                errors=[f"thumbnail_asset_id: asset {asset_id} is"
                        f" {asset['asset_type']}"])
        if asset.get("job_id") not in (None, job_id):
            raise errors.DistributionMetadataInvalid(
                "thumbnail belongs to a different production",
                errors=[f"thumbnail_asset_id: asset {asset_id} is not part"
                        f" of this production"])
        if (asset.get("file_size") or 0) > THUMBNAIL_MAX_BYTES:
            raise errors.DistributionMetadataInvalid(
                "thumbnail exceeds YouTube's 2 MB limit",
                errors=[f"thumbnail_asset_id: {asset['file_size']} bytes >"
                        f" {THUMBNAIL_MAX_BYTES}"])

    def _validate_metadata(self, platform: str, job_id: str,
                           metadata: dict) -> None:
        adapter = self._adapter(platform)
        errs = adapter.validate_metadata(metadata or {})
        try:
            self._validate_thumbnail(job_id, metadata or {})
        except errors.DistributionMetadataInvalid as exc:
            errs.extend(exc.extra.get("errors", []))
        if errs:
            raise errors.DistributionMetadataInvalid(
                "distribution metadata failed validation", errors=errs)

    def _reject_duplicates(self, render_id: str, platform: str,
                           metadata_sha256: str,
                           *, exclude_distribution_id: str | None = None) -> None:
        row = self.conn.execute(
            "SELECT distribution_id, status, metadata_sha256 FROM"
            " distribution_jobs WHERE render_id=? AND platform=? AND"
            " status NOT IN ('CANCELLED','FAILED') ORDER BY created_at",
            (render_id, platform)).fetchall()
        for item in row:
            if item["distribution_id"] == exclude_distribution_id:
                continue
            if item["status"] in LIVE_STATUSES:
                raise errors.AlreadyExistsError(
                    f"an active distribution ({item['distribution_id']},"
                    f" {item['status']}) already exists for this render;"
                    " continue or cancel it first")
        row = self.conn.execute(
            "SELECT distribution_id FROM distribution_jobs WHERE render_id=?"
            " AND platform=? AND status='COMPLETED' AND metadata_sha256=?"
            " AND distribution_id != ?",
            (render_id, platform, metadata_sha256,
             exclude_distribution_id or "")).fetchone()
        if row:
            raise errors.DistributionAlreadyCompletedError(
                "this exact intended publication (same render, platform and"
                " metadata) already completed;"
                f" distribution {row['distribution_id']}")

    # -- prepare -------------------------------------------------------------------
    def prepare(self, job_id: str, render_id: str, *, platform: str,
                metadata: dict, account_id: str | None = None,
                actor: str = "studio-operator") -> dict:
        job = self.jobs.get(job_id)
        render = self._render(render_id)
        if render["job_id"] != job["job_id"]:
            raise errors.NotFoundError(
                f"render {render_id} does not belong to job {job_id}")
        if render["status"] != "COMPLETED":
            raise errors.RenderStateError(
                "distribution binds to a COMPLETED render;"
                f" render is {render['status']}")
        approval = self._active_approval(render_id)
        self._check_binding(render, approval)
        verified = self._verify_render(approval["approval_id"])
        metadata = dict(metadata or {})
        self._validate_metadata(platform, job_id, metadata)
        metadata_sha = canonical_metadata_sha256(metadata)
        self._reject_duplicates(render_id, platform, metadata_sha)

        distribution_id = new_id("dist")
        now = utc_now_iso()
        self.conn.execute(
            "INSERT INTO distribution_jobs (distribution_id, job_id,"
            " render_id, render_identity, output_sha256, approval_id,"
            " approval_verified_sha256, approval_verified_at, platform,"
            " account_id, metadata_revision, metadata_sha256,"
            " privacy_status, status, preflight_status, created_by,"
            " created_at, updated_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (distribution_id, job_id, render_id, render["render_identity"],
             render["output_sha256"], approval["approval_id"],
             verified.get("verified_sha256"), verified.get("verified_at"),
             platform, account_id, 1, metadata_sha,
             metadata.get("privacy_status"), "READY", "NOT_RUN",
             actor, now, now))
        self.conn.execute(
            "INSERT INTO distribution_metadata_revisions"
            " (distribution_id, revision_no, metadata_json,"
            " metadata_sha256, validation_json, valid, created_by,"
            " created_at) VALUES (?,?,?,?,?,1,?,?)",
            (distribution_id, 1, _dumps(metadata), metadata_sha,
             _dumps({"validated_by": platform, "errors": []}), actor, now))
        record_event(self.conn, operation="distribution_prepare",
                     outcome="SUCCEEDED", job_id=job_id, render_id=render_id,
                     detail={"distribution_id": distribution_id,
                             "platform": platform,
                             "approval_id": approval["approval_id"],
                             "render_identity": render["render_identity"],
                             "output_sha256": render["output_sha256"],
                             "metadata_revision": 1, "actor": actor})
        log(log_, 20, "distribution prepared", job_id=job_id,
            render_id=render_id, platform=platform)
        return self.get(distribution_id)

    # -- metadata revisions ------------------------------------------------------------
    def update_metadata(self, distribution_id: str, metadata: dict,
                        actor: str = "studio-operator") -> dict:
        dist = self._load(distribution_id)
        if dist["status"] != "READY":
            raise errors.DistributionStateError(
                f"metadata is locked once confirmed (status"
                f" {dist['status']}); cancel and prepare a new distribution"
                " instead")
        platform = dist["platform"]
        self._validate_metadata(platform, dist["job_id"], metadata)
        metadata = dict(metadata or {})
        revision_no = dist["metadata_revision"] + 1
        metadata_sha = canonical_metadata_sha256(metadata)
        self._reject_duplicates(dist["render_id"], platform, metadata_sha,
                                exclude_distribution_id=distribution_id)
        now = utc_now_iso()
        self.conn.execute(
            "INSERT INTO distribution_metadata_revisions"
            " (distribution_id, revision_no, metadata_json,"
            " metadata_sha256, validation_json, valid, created_by,"
            " created_at) VALUES (?,?,?,?,?,1,?,?)",
            (distribution_id, revision_no, _dumps(metadata), metadata_sha,
             _dumps({"validated_by": platform, "errors": []}), actor, now))
        self._touch(distribution_id, metadata_revision=revision_no,
                    metadata_sha256=metadata_sha,
                    privacy_status=metadata.get("privacy_status"),
                    preflight_status="STALE")
        record_event(self.conn, operation="distribution_metadata_revise",
                     outcome="SUCCEEDED", job_id=dist["job_id"],
                     render_id=dist["render_id"],
                     detail={"distribution_id": distribution_id,
                             "revision_no": revision_no, "actor": actor})
        return self.get(distribution_id)

    # -- preflight ---------------------------------------------------------------------
    def preflight(self, distribution_id: str,
                  actor: str = "studio-operator") -> dict:
        dist = self._load(distribution_id)
        if dist["status"] not in ("READY", "CONFIRMED"):
            raise errors.DistributionStateError(
                f"preflight applies to READY or CONFIRMED distributions;"
                f" status is {dist['status']}")
        render = self._render(dist["render_id"])
        approval = self._active_approval(dist["render_id"])
        self._check_binding(render, approval)
        self._verify_render(approval["approval_id"])
        metadata = self.latest_metadata(distribution_id)
        self._validate_metadata(dist["platform"], dist["job_id"], metadata)
        output_path = self._output_path(render)
        adapter = self._adapter(dist["platform"])
        adapter_result = adapter.preflight(
            metadata=metadata, output_path=output_path,
            account_id=dist.get("account_id"))
        account = self._account_row(dist.get("account_id"))
        if account and account["status"] in ("EXPIRED", "REVOKED", "REMOVED"):
            adapter_result["blockers"].append(
                f"account {account['label']} is {account['status']};"
                " reconnect it before a live upload")
        status = "PASSED" if not adapter_result["blockers"] else "BLOCKED"
        snapshot = {
            "status": status,
            "blockers": adapter_result["blockers"],
            "warnings": adapter_result["warnings"],
            "metadata_revision": dist["metadata_revision"],
            "render_verified": True,
            "output_sha256": dist["output_sha256"],
            "checked_at": utc_now_iso(),
        }
        self._touch(distribution_id, preflight_status=status,
                    preflight_json=_dumps(snapshot),
                    preflight_at=snapshot["checked_at"])
        record_event(self.conn, operation="distribution_preflight",
                     outcome="SUCCEEDED" if status == "PASSED" else "FAILED",
                     job_id=dist["job_id"], render_id=dist["render_id"],
                     detail={"distribution_id": distribution_id,
                             "status": status,
                             "blockers": adapter_result["blockers"],
                             "actor": actor})
        return snapshot

    # -- confirm --------------------------------------------------------------------------
    def confirm(self, distribution_id: str,
                actor: str = "studio-operator") -> dict:
        dist = self._load(distribution_id)
        if dist["status"] != "READY":
            raise errors.DistributionStateError(
                f"confirmation applies to READY distributions;"
                f" status is {dist['status']}")
        if dist["preflight_status"] not in ("PASSED", "BLOCKED"):
            raise errors.DistributionStateError(
                "run preflight before confirming publishing settings"
                f" (preflight is {dist['preflight_status'] or 'NOT_RUN'})")
        metadata = self.latest_metadata(distribution_id)
        privacy = metadata.get("privacy_status")
        if privacy not in ("private", "public", "unlisted"):
            raise errors.DistributionStateError(
                "the confirmed metadata carries no valid privacy_status;"
                " fix the metadata first")
        self._touch(distribution_id, status="CONFIRMED",
                    confirmed_at=utc_now_iso(), confirmed_by=actor)
        record_event(self.conn, operation="distribution_confirm",
                     outcome="SUCCEEDED", job_id=dist["job_id"],
                     render_id=dist["render_id"],
                     detail={"distribution_id": distribution_id,
                             "privacy_status": privacy,
                             "metadata_revision": dist["metadata_revision"],
                             "actor": actor})
        return self.get(distribution_id)

    # -- upload execution -------------------------------------------------------------------
    def _in_flight_attempt(self, distribution_id: str) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM distribution_upload_attempts WHERE"
            " distribution_id=? AND state IN ('UPLOADING','OUTCOME_UNKNOWN')",
            (distribution_id,)).fetchone()
        return dict(row) if row else None

    def initiate_upload(self, distribution_id: str,
                        actor: str = "studio-operator",
                        *, background: bool = True) -> dict:
        dist = self._load(distribution_id)
        if dist["status"] != "CONFIRMED":
            raise errors.DistributionStateError(
                "uploads start only from CONFIRMED distributions;"
                f" status is {dist['status']}")
        if dist["preflight_status"] != "PASSED":
            raise errors.DistributionUploadRefusedError(
                f"preflight has not passed for the current metadata revision"
                f" (preflight is {dist['preflight_status'] or 'NOT_RUN'});"
                " run preflight before initiating the upload")
        if self._in_flight_attempt(distribution_id):
            raise errors.DistributionUploadRefusedError(
                "an upload attempt is already in flight or unresolved;"
                " reconcile or wait before initiating another")
        adapter = self._adapter(dist["platform"])
        if not adapter.configured():
            raise errors.DistributionUploadRefusedError(
                "no live platform connection is configured; export the"
                " manual package instead or connect the account first")
        attempt_id = new_id("att")
        render = self._render(dist["render_id"])
        total_bytes = self._output_path(render).stat().st_size
        now = utc_now_iso()
        self.conn.execute(
            "INSERT INTO distribution_upload_attempts (attempt_id,"
            " distribution_id, attempt_no, state, bytes_uploaded,"
            " total_bytes, initiated_by, initiated_at)"
            " VALUES (?,?,?,'UPLOADING',0,?,?,?)",
            (attempt_id, distribution_id, dist["retry_count"] + 1,
             total_bytes, actor, now))
        self._touch(distribution_id, status="UPLOADING",
                    retry_count=dist["retry_count"] + 1,
                    upload_initiated_at=now, upload_initiated_by=actor,
                    failure_code=None, failure_detail=None)
        record_event(self.conn, operation="distribution_upload_start",
                     outcome="STARTED", job_id=dist["job_id"],
                     render_id=dist["render_id"],
                     detail={"distribution_id": distribution_id,
                             "attempt_id": attempt_id,
                             "total_bytes": total_bytes, "actor": actor})
        self._run_attempt(dist, attempt_id, adapter, background=background)
        return self.get(distribution_id)

    def retry(self, distribution_id: str, actor: str = "studio-operator",
              *, background: bool = True) -> dict:
        dist = self.get(distribution_id)
        status = dist["status"]
        if status in ("READY", "CONFIRMED"):
            return self.initiate_upload(distribution_id, actor,
                                        background=background)
        if status == "COMPLETED":
            raise errors.DistributionAlreadyCompletedError(
                "this distribution already completed; uploading again would"
                " duplicate the publication")
        if status == "CANCELLED":
            raise errors.DistributionStateError(
                "a cancelled distribution cannot be retried; prepare a new"
                " one instead")
        if status == "PROCESSING":
            raise errors.DistributionUploadRefusedError(
                "the upload completed and the video is processing; use"
                " refresh-publication instead of retrying the upload")
        # UPLOADING or FAILED
        in_flight = self._in_flight_attempt(distribution_id)
        last = dist["last_attempt"]
        if in_flight and in_flight["state"] == "UPLOADING":
            raise errors.DistributionUploadRefusedError(
                "an upload attempt is currently in flight")
        if last and last["state"] == "OUTCOME_UNKNOWN":
            raise errors.DistributionUploadRefusedError(
                "the last attempt's outcome is unknown; reconcile with the"
                " platform before initiating another upload")
        adapter = self._adapter(dist["platform"])
        if not adapter.configured():
            raise errors.DistributionUploadRefusedError(
                "no live platform connection is configured; export the"
                " manual package instead or connect the account first")
        if status == "FAILED":
            semantics = retry_semantics(dist.get("failure_code"))
            if semantics == "manual":
                raise errors.DistributionUploadRefusedError(
                    f"failure {dist.get('failure_code')} requires an operator"
                    " action first (quota, authorization or metadata policy)",
                    failure_code=dist.get("failure_code"))
            if semantics == "reconcile":
                raise errors.DistributionUploadRefusedError(
                    "outcome unknown; run reconcile first")
        # build the new attempt
        attempt_id = new_id("att")
        render = self._render(dist["render_id"])
        total_bytes = self._output_path(render).stat().st_size
        resumed_from = None
        session_uri = None
        start_bytes = 0
        if status == "UPLOADING" and last and last["state"] == "INTERRUPTED" \
                and last.get("session_uri"):
            resumed_from = last["attempt_id"]
            session_uri = last["session_uri"]
            start_bytes = last["bytes_uploaded"] or 0
        now = utc_now_iso()
        self.conn.execute(
            "INSERT INTO distribution_upload_attempts (attempt_id,"
            " distribution_id, attempt_no, resumed_from_attempt, state,"
            " session_uri, bytes_uploaded, total_bytes, initiated_by,"
            " initiated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (attempt_id, distribution_id, dist["retry_count"] + 1,
             resumed_from, "UPLOADING", session_uri, start_bytes,
             total_bytes, actor, now))
        self._touch(distribution_id, status="UPLOADING",
                    retry_count=dist["retry_count"] + 1,
                    failure_code=None, failure_detail=None)
        record_event(self.conn, operation="distribution_retry",
                     outcome="STARTED", job_id=dist["job_id"],
                     render_id=dist["render_id"],
                     detail={"distribution_id": distribution_id,
                             "attempt_id": attempt_id,
                             "resumed_from": resumed_from,
                             "resume_bytes": start_bytes, "actor": actor})
        self._run_attempt(dist, attempt_id, adapter, background=background)
        return self.get(distribution_id)

    def _run_attempt(self, dist: dict, attempt_id: str,
                     adapter: DistributionAdapter, *, background: bool) -> None:
        if background:
            thread = threading.Thread(
                target=_execute_upload,
                args=(self.settings, dist["distribution_id"], attempt_id,
                      adapter),
                daemon=True,
                name=f"dist-upload-{dist['distribution_id'][:12]}")
            thread.start()
        else:
            _execute_upload(self.settings, dist["distribution_id"],
                            attempt_id, adapter)

    def _finish_attempt_failed(self, dist: dict, attempt: dict,
                               error_code: str, detail: str,
                               actor: str) -> None:
        now = utc_now_iso()
        self.conn.execute(
            "UPDATE distribution_upload_attempts SET state='FAILED',"
            " error_code=?, error_detail=?, finished_at=? WHERE attempt_id=?",
            (error_code, detail, now, attempt["attempt_id"]))
        self._touch(dist["distribution_id"], status="FAILED",
                    failure_code=error_code, failure_detail=detail)
        record_event(self.conn, operation="distribution_reconcile",
                     outcome="FAILED", job_id=dist["job_id"],
                     render_id=dist["render_id"],
                     detail={"distribution_id": dist["distribution_id"],
                             "attempt_id": attempt["attempt_id"],
                             "error_code": error_code,
                             "detail": detail, "actor": actor})

    def reconcile(self, distribution_id: str,
                  actor: str = "studio-operator") -> dict:
        dist = self.get(distribution_id)
        attempt = dist["last_attempt"]
        if not attempt or attempt["state"] not in ("OUTCOME_UNKNOWN",
                                                   "INTERRUPTED"):
            raise errors.DistributionStateError(
                "reconcile applies to attempts with an interrupted or"
                f" unknown outcome (last attempt is"
                f" {attempt['state'] if attempt else 'absent'})")
        adapter = self._adapter(dist["platform"])
        try:
            result = adapter.reconcile(
                session_uri=attempt["session_uri"],
                total_bytes=attempt["total_bytes"])
        except PlatformAdapterError as exc:
            record_event(self.conn, operation="distribution_reconcile",
                         outcome="FAILED", job_id=dist["job_id"],
                         render_id=dist["render_id"],
                         detail={"distribution_id": distribution_id,
                                 "error_code": exc.error_code,
                                 "detail": exc.detail})
            raise
        if result.get("session_gone"):
            self._finish_attempt_failed(
                dist, attempt, "SESSION_EXPIRED",
                "the platform no longer knows this upload session; the"
                " upload never completed", actor)
        elif result.get("completed"):
            now = utc_now_iso()
            video_id = result.get("video_id")
            self.conn.execute(
                "UPDATE distribution_upload_attempts SET state='COMPLETED',"
                " bytes_uploaded=?, video_id=?, finished_at=? WHERE"
                " attempt_id=?", (attempt["total_bytes"], video_id, now,
                                  attempt["attempt_id"]))
            self._mark_processing(dist, video_id)
            record_event(self.conn, operation="distribution_reconcile",
                         outcome="SUCCEEDED", job_id=dist["job_id"],
                         render_id=dist["render_id"],
                         detail={"distribution_id": distribution_id,
                                 "attempt_id": attempt["attempt_id"],
                                 "video_id": video_id, "actor": actor})
        else:
            received = result.get("bytes_uploaded") or 0
            self.conn.execute(
                "UPDATE distribution_upload_attempts SET"
                " state='INTERRUPTED', bytes_uploaded=?, error_code=?"
                " WHERE attempt_id=?",
                (received, "UPLOAD_INTERRUPTED", attempt["attempt_id"]))
            record_event(self.conn, operation="distribution_reconcile",
                         outcome="SUCCEEDED", job_id=dist["job_id"],
                         render_id=dist["render_id"],
                         detail={"distribution_id": distribution_id,
                                 "bytes_on_platform": received,
                                 "actor": actor})
        return self.get(distribution_id)

    # -- publication tracking ------------------------------------------------------------
    def refresh_publication(self, distribution_id: str,
                            actor: str = "studio-operator") -> dict:
        dist = self._load(distribution_id)
        if dist.get("publication_source") == MANUAL_SOURCE:
            raise errors.DistributionStateError(
                "this publication was recorded manually; platform status"
                " cannot be verified without live credentials")
        if not dist.get("video_id"):
            raise errors.DistributionStateError(
                "no uploaded video id yet; the upload has not completed")
        if dist["status"] not in ("UPLOADING", "PROCESSING", "COMPLETED"):
            raise errors.DistributionStateError(
                f"publication tracking applies after upload completion;"
                f" status is {dist['status']}")
        adapter = self._adapter(dist["platform"])
        result = adapter.publication_status(
            video_id=dist["video_id"], account_id=dist.get("account_id"))
        dist = self._apply_publication_status(dist, result)
        record_event(self.conn, operation="distribution_publication_refresh",
                     outcome="SUCCEEDED", job_id=dist["job_id"],
                     render_id=dist["render_id"],
                     detail={"distribution_id": distribution_id,
                             "video_id": dist["video_id"],
                             "upload_status": dist.get("upload_status"),
                             "processing_status":
                                 dist.get("processing_status"),
                             "actor": actor})
        return self.get(distribution_id)

    def _apply_publication_status(self, dist: dict, result: dict) -> dict:
        upload_status = result.get("upload_status")
        processing_status = result.get("processing_status")
        updates = {"upload_status": upload_status,
                   "processing_status": processing_status}
        distribution_id = dist["distribution_id"]
        if upload_status in ("rejected", "failed", "deleted"):
            self._touch(distribution_id, status="FAILED",
                        failure_code="PLATFORM_REJECTED",
                        failure_detail=result.get("rejection_reason")
                        or f"platform upload status is {upload_status}",
                        **updates)
        elif upload_status == "processed" and \
                processing_status in ("succeeded", "terminated"):
            self._touch(distribution_id, status="COMPLETED", **updates)
        elif upload_status == "processed":
            self._touch(distribution_id, status="PROCESSING", **updates)
        else:
            self._touch(distribution_id, **updates)
        return self.get(distribution_id)

    def _mark_processing(self, dist: dict, video_id: str | None) -> None:
        updates: dict = {"status": "PROCESSING",
                         "failure_code": None, "failure_detail": None}
        if video_id:
            updates["video_id"] = video_id
            updates["video_url"] = video_url_for(video_id)
        self._touch(dist["distribution_id"], **updates)

    # -- cancellation -----------------------------------------------------------------------
    def cancel(self, distribution_id: str, reason: str,
               actor: str = "studio-operator") -> dict:
        dist = self._load(distribution_id)
        if dist["status"] not in ("READY", "CONFIRMED"):
            raise errors.DistributionStateError(
                "only distributions that never initiated an upload can be"
                f" cancelled (status is {dist['status']}); interrupted or"
                " failed uploads must be reconciled or retried instead")
        if not (reason or "").strip():
            raise errors.InvalidStateValueError("a cancellation reason is required")
        self._touch(distribution_id, status="CANCELLED")
        # (reason lives in the event detail; the row keeps lifecycle columns only)
        record_event(self.conn, operation="distribution_cancel",
                     outcome="CANCELLED", job_id=dist["job_id"],
                     render_id=dist["render_id"],
                     detail={"distribution_id": distribution_id,
                             "reason": reason, "actor": actor})
        return self.get(distribution_id)

    # -- manual mode (no OAuth credentials required) --------------------------------------------
    def export_package(self, distribution_id: str,
                       actor: str = "studio-operator") -> dict:
        dist = self._load(distribution_id)
        if dist["status"] != "CONFIRMED":
            raise errors.DistributionStateError(
                "export applies to CONFIRMED distributions;"
                f" status is {dist['status']}")
        render = self._render(dist["render_id"])
        output_path = self._output_path(render)
        metadata = self.latest_metadata(distribution_id)
        adapter = self._adapter(dist["platform"])
        package = {
            "distribution_id": distribution_id,
            "platform": dist["platform"],
            "render_id": dist["render_id"],
            "render_identity": dist["render_identity"],
            "output_sha256": dist["output_sha256"],
            "output_path": str(output_path),
            "output_file_size": render.get("output_file_size"),
            "approval_id": dist["approval_id"],
            "approval_verified_sha256": dist.get("approval_verified_sha256"),
            "privacy_status": dist.get("privacy_status"),
            "metadata_revision": dist["metadata_revision"],
            "metadata": metadata,
            "platform_payload": adapter.__class__.__name__,
            "manual_instructions": [
                "1. Verify the file checksum: sha256 of the output file must"
                f" equal {dist['output_sha256']}.",
                "2. Open YouTube Studio (https://studio.youtube.com) in the"
                " operator's browser and start an upload of the output file.",
                "3. Enter the metadata exactly as recorded in this package"
                " (title, description, tags, category, privacy status).",
                "4. Keep privacy status as selected here until you decide"
                " otherwise; YouTube only publishes what the operator"
                " publishes in the browser.",
                "5. When the upload exists, copy the resulting video URL and"
                " record it with record-manual-publication so the Studio"
                " history stays complete.",
            ],
            "note": "Manual mode: the service holds no platform credentials;"
                    " this package was prepared by the Studio and the upload"
                    " itself is performed by the operator.",
        }
        target_dir = Path(self.settings.storage_root) / "distribution" / \
            distribution_id
        target_dir.mkdir(parents=True, exist_ok=True)
        package_path = target_dir / "package.json"
        package_path.write_text(_dumps(package), encoding="utf-8")
        record_event(self.conn, operation="distribution_export",
                     outcome="SUCCEEDED", job_id=dist["job_id"],
                     render_id=dist["render_id"],
                     detail={"distribution_id": distribution_id,
                             "package_path": str(package_path),
                             "actor": actor})
        return {"package_path": str(package_path), "package": package}

    def record_manual_publication(self, distribution_id: str, *,
                                  video_url: str, video_id: str | None = None,
                                  note: str | None = None,
                                  actor: str = "studio-operator") -> dict:
        dist = self._load(distribution_id)
        if dist["status"] != "CONFIRMED":
            raise errors.DistributionStateError(
                f"manual publication records apply to CONFIRMED"
                f" distributions; status is {dist['status']}")
        if not video_url or "youtu" not in video_url:
            raise errors.InvalidStateValueError(
                "video_url must be the resulting YouTube watch URL")
        resolved = video_id or video_id_from_url(video_url)
        if not resolved:
            raise errors.InvalidStateValueError(
                "could not derive a video id from the URL; pass video_id"
                " explicitly")
        self._touch(distribution_id, status="COMPLETED",
                    publication_source=MANUAL_SOURCE,
                    video_id=resolved, video_url=video_url_for(resolved),
                    upload_status="UNVERIFIED",
                    processing_status=None)
        record_event(self.conn, operation="distribution_manual_publication",
                     outcome="SUCCEEDED", job_id=dist["job_id"],
                     render_id=dist["render_id"],
                     detail={"distribution_id": distribution_id,
                             "video_id": resolved,
                             "operator_note": note,
                             "note": "operator-recorded; platform status"
                                     " unverified without credentials",
                             "actor": actor})
        return self.get(distribution_id)

    # -- accounts --------------------------------------------------------------------------------
    def _account_row(self, account_id: str | None) -> dict | None:
        if not account_id:
            return None
        row = self.conn.execute(
            "SELECT * FROM distribution_accounts WHERE account_id=?",
            (account_id,)).fetchone()
        return dict(row) if row else None

    def accounts(self) -> list[dict]:
        rows = self.conn.execute(
            "SELECT account_id, platform, label, channel_id, channel_title,"
            " status, oauth_scope, connected_at, last_refresh_at,"
            " last_checked_at, note, created_at, updated_at FROM"
            " distribution_accounts ORDER BY created_at, rowid").fetchall()
        return [dict(r) for r in rows]

    def oauth_start(self, actor: str = "studio-operator") -> dict:
        adapter = self._adapter("youtube")
        url = adapter.authorization_url()
        record_event(self.conn, operation="distribution_oauth_start",
                     outcome="STARTED",
                     detail={"platform": "youtube", "actor": actor})
        return {"authorization_url": url}

    def oauth_complete(self, code: str, *, state: str | None = None,
                       label: str = "primary",
                       actor: str = "studio-operator") -> dict:
        adapter = self._adapter("youtube")
        if state:
            adapter.consume_oauth_state(state)
        profile = adapter.complete_authorization(code, account_label=label)
        now = utc_now_iso()
        self.conn.execute(
            "INSERT INTO distribution_accounts (account_id, platform, label,"
            " channel_id, channel_title, status, oauth_scope, connected_at,"
            " created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (profile["account_id"], "youtube", profile.get("label") or label,
             profile.get("channel_id"), profile.get("channel_title"),
             "CONNECTED", "https://www.googleapis.com/auth/youtube.upload",
             now, now, now))
        record_event(self.conn, operation="distribution_oauth_complete",
                     outcome="SUCCEEDED",
                     detail={"platform": "youtube",
                             "account_id": profile["account_id"],
                             "channel_id": profile.get("channel_id"),
                             "note": "tokens stored in the local credential"
                                     " store, never in the database",
                             "actor": actor})
        return {"account_id": profile["account_id"],
                "channel_id": profile.get("channel_id"),
                "channel_title": profile.get("channel_title"),
                "status": "CONNECTED"}

    def oauth_disconnect(self, account_id: str,
                         actor: str = "studio-operator") -> dict:
        account = self._account_row(account_id)
        if account is None:
            raise errors.NotFoundError(f"account {account_id!r} not found")
        adapter = self._adapter(account["platform"])
        adapter.disconnect(account_id)
        now = utc_now_iso()
        self.conn.execute(
            "UPDATE distribution_accounts SET status='REMOVED', updated_at=?"
            " WHERE account_id=?", (now, account_id))
        record_event(self.conn, operation="distribution_oauth_disconnect",
                     outcome="SUCCEEDED",
                     detail={"platform": account["platform"],
                             "account_id": account_id,
                             "note": "stored tokens deleted; server-side"
                                     " revocation attempted",
                             "actor": actor})
        return {"account_id": account_id, "status": "REMOVED"}

    def destinations(self) -> list[dict]:
        adapter = self._adapter("youtube")
        return [{
            "platform": "youtube",
            "display_name": "YouTube",
            "capabilities": adapter.capabilities(),
            "configured": adapter.configured(),
            "account_status": adapter.account_status(None),
            "accounts": self.accounts(),
        }]


# -- background upload executor -------------------------------------------------------
def _execute_upload(settings: Settings, distribution_id: str,
                    attempt_id: str, adapter: DistributionAdapter) -> None:
    """Drive one upload attempt with its own SQLite connection (the request
    that initiated it has already returned). Every outcome is classified and
    persisted; nothing is left 'in the air'."""
    conn = connect(settings.db_path)
    storage = StorageBackend(settings.storage_root)
    try:
        service = DistributionService(conn, storage, settings)
        dist = service._load(distribution_id)
        attempt = dict(conn.execute(
            "SELECT * FROM distribution_upload_attempts WHERE attempt_id=?",
            (attempt_id,)).fetchone())
        render = service._render(dist["render_id"])
        output_path = service._output_path(render)
        metadata = service.latest_metadata(distribution_id)
        job_id = dist["job_id"]
        render_id = dist["render_id"]

        def on_progress(bytes_uploaded: int) -> None:
            conn.execute(
                "UPDATE distribution_upload_attempts SET bytes_uploaded=?"
                " WHERE attempt_id=?", (bytes_uploaded, attempt_id))

        started = utc_now_iso()
        try:
            if attempt.get("session_uri") and (attempt.get("bytes_uploaded") or 0) > 0:
                result = adapter.resume_upload(
                    session_uri=attempt["session_uri"],
                    output_path=output_path,
                    bytes_already_uploaded=attempt["bytes_uploaded"],
                    metadata=metadata, account_id=dist.get("account_id"),
                    on_progress=on_progress)
            else:
                result = adapter.start_upload(
                    output_path=output_path, metadata=metadata,
                    account_id=dist.get("account_id"),
                    on_progress=on_progress)
        except PlatformUploadInterrupted as exc:
            conn.execute(
                "UPDATE distribution_upload_attempts SET state='INTERRUPTED',"
                " session_uri=?, bytes_uploaded=?, error_code=?,"
                " error_detail=?, finished_at=? WHERE attempt_id=?",
                (exc.extra.get("session_uri"), exc.extra.get("bytes_uploaded"),
                 "UPLOAD_INTERRUPTED", exc.detail, utc_now_iso(), attempt_id))
            record_event(conn, operation="distribution_upload_interrupted",
                         outcome="FAILED", job_id=job_id, render_id=render_id,
                         detail={"distribution_id": distribution_id,
                                 "attempt_id": attempt_id,
                                 "bytes_uploaded":
                                     exc.extra.get("bytes_uploaded"),
                                 "detail": exc.detail})
            log(log_, 20, "upload interrupted (resumable session kept)",
                distribution_id=distribution_id)
            return
        except PlatformOutcomeUnknown as exc:
            conn.execute(
                "UPDATE distribution_upload_attempts SET"
                " state='OUTCOME_UNKNOWN', session_uri=?, bytes_uploaded=?,"
                " error_code=?, error_detail=?, finished_at=? WHERE"
                " attempt_id=?",
                (exc.extra.get("session_uri"), exc.extra.get("bytes_uploaded"),
                 "OUTCOME_UNKNOWN", exc.detail, utc_now_iso(), attempt_id))
            record_event(conn, operation="distribution_upload_unknown",
                         outcome="FAILED", job_id=job_id, render_id=render_id,
                         detail={"distribution_id": distribution_id,
                                 "attempt_id": attempt_id,
                                 "detail": exc.detail,
                                 "note": "reconcile with the platform before"
                                         " any further upload"})
            log(log_, 30, "upload outcome unknown; reconciliation required",
                distribution_id=distribution_id)
            return
        except PlatformAuthExpired as exc:
            conn.execute(
                "UPDATE distribution_upload_attempts SET state='FAILED',"
                " error_code='AUTH_EXPIRED', error_detail=?, finished_at=?"
                " WHERE attempt_id=?", (exc.detail, utc_now_iso(), attempt_id))
            service._touch(distribution_id, status="FAILED",
                           failure_code="AUTH_EXPIRED",
                           failure_detail=exc.detail)
            if dist.get("account_id"):
                conn.execute(
                    "UPDATE distribution_accounts SET status='EXPIRED',"
                    " updated_at=? WHERE account_id=?",
                    (utc_now_iso(), dist["account_id"]))
            record_event(conn, operation="distribution_upload_failed",
                         outcome="FAILED", job_id=job_id, render_id=render_id,
                         detail={"distribution_id": distribution_id,
                                 "attempt_id": attempt_id,
                                 "error_code": "AUTH_EXPIRED",
                                 "detail": exc.detail})
            return
        except PlatformAdapterError as exc:
            conn.execute(
                "UPDATE distribution_upload_attempts SET state='FAILED',"
                " error_code=?, error_detail=?, finished_at=? WHERE"
                " attempt_id=?", (exc.error_code, exc.detail, utc_now_iso(),
                                  attempt_id))
            service._touch(distribution_id, status="FAILED",
                           failure_code=exc.error_code,
                           failure_detail=exc.detail)
            record_event(conn, operation="distribution_upload_failed",
                         outcome="FAILED", job_id=job_id, render_id=render_id,
                         detail={"distribution_id": distribution_id,
                                 "attempt_id": attempt_id,
                                 "error_code": exc.error_code,
                                 "detail": exc.detail})
            return
        except Exception as exc:  # unexpected: still classified, never silent
            conn.execute(
                "UPDATE distribution_upload_attempts SET state='FAILED',"
                " error_code='ADAPTER_ERROR', error_detail=?, finished_at=?"
                " WHERE attempt_id=?",
                (repr(exc), utc_now_iso(), attempt_id))
            service._touch(distribution_id, status="FAILED",
                           failure_code="ADAPTER_ERROR",
                           failure_detail=repr(exc))
            record_event(conn, operation="distribution_upload_failed",
                         outcome="FAILED", job_id=job_id, render_id=render_id,
                         detail={"distribution_id": distribution_id,
                                 "attempt_id": attempt_id,
                                 "error_code": "ADAPTER_ERROR"})
            log(log_, 40, "upload failed with an unexpected error",
                distribution_id=distribution_id, error=repr(exc))
            return

        # success path
        now = utc_now_iso()
        video_id = result.get("video_id")
        conn.execute(
            "UPDATE distribution_upload_attempts SET state='COMPLETED',"
            " bytes_uploaded=?, video_id=?, finished_at=? WHERE attempt_id=?",
            (attempt["total_bytes"], video_id, now, attempt_id))
        service._mark_processing(dist, video_id)
        record_event(conn, operation="distribution_upload_complete",
                     outcome="SUCCEEDED", job_id=job_id, render_id=render_id,
                     detail={"distribution_id": distribution_id,
                             "attempt_id": attempt_id,
                             "video_id": video_id,
                             "bytes_uploaded": attempt["total_bytes"]})
        log(log_, 20, "upload completed", distribution_id=distribution_id,
            video_id=video_id)

        # thumbnail (best effort; never fails the publication)
        thumb_asset_id = metadata.get("thumbnail_asset_id")
        if thumb_asset_id and video_id:
            try:
                asset = dict(conn.execute(
                    "SELECT storage_uri FROM assets WHERE asset_id=?",
                    (thumb_asset_id,)).fetchone())
                thumb_path = storage.local_path(asset["storage_uri"])
                adapter.set_thumbnail(video_id=video_id,
                                      thumbnail_path=thumb_path,
                                      account_id=dist.get("account_id"))
                record_event(conn, operation="distribution_thumbnail",
                             outcome="SUCCEEDED", job_id=job_id,
                             render_id=render_id,
                             detail={"distribution_id": distribution_id,
                                     "video_id": video_id})
            except Exception as exc:
                record_event(conn, operation="distribution_thumbnail",
                             outcome="FAILED", job_id=job_id,
                             render_id=render_id,
                             detail={"distribution_id": distribution_id,
                                     "detail": repr(exc)})

        # publication status pull (best effort; stays PROCESSING when the
        # platform has not finished processing)
        if video_id:
            try:
                status = adapter.publication_status(
                    video_id=video_id, account_id=dist.get("account_id"))
                service._apply_publication_status(
                    service._load(distribution_id), status)
            except PlatformAdapterError as exc:
                record_event(conn,
                             operation="distribution_publication_refresh",
                             outcome="FAILED", job_id=job_id,
                             render_id=render_id,
                             detail={"distribution_id": distribution_id,
                                     "error_code": exc.error_code,
                                     "detail": exc.detail})
    finally:
        conn.close()
