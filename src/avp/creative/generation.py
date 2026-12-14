"""Provider-independent generation-request lifecycle (M3 directive §6).

Request states (directive §6):

    REQUESTED → VALIDATING → READY → SUBMITTED → PROCESSING → COMPLETED
    plus FAILED, CANCELLED, REJECTED, IMPORT_REQUIRED, EXPIRED

    REQUESTED    → VALIDATING | CANCELLED
    VALIDATING   → READY | REJECTED | IMPORT_REQUIRED | CANCELLED
    READY        → SUBMITTED | CANCELLED | EXPIRED
    SUBMITTED    → PROCESSING | FAILED | CANCELLED
    PROCESSING   → COMPLETED | FAILED | CANCELLED
    FAILED       → READY            (explicit retry)
    IMPORT_REQUIRED → COMPLETED | CANCELLED   (human import registered)

Every request captures: generation ID, production job, manifest version,
scene/shot references, character versions, reference asset IDs, provider and
route, prompt and parameters, input dependencies, output asset IDs,
execution timestamps, failure details and rights metadata.

Retries NEVER duplicate successful asset registrations - two independent
guards (DATA_MODEL §4/§6):
  1. reconciliation: a prior SUCCEEDED operation record for the request is
     reused (the response was lost, not the work);
  2. input_fingerprint: an existing live asset with the same fingerprint is
     reused instead of generating again.

Execution attempts live in the approved `generation_jobs` table (DATA_MODEL
§3.11) with per-attempt UNIQUE operation keys, so complete generation
history and idempotency use the M1 mechanics unchanged. The lane connected
for execution is the MOCK only; declared-but-unconnected providers reject
during validation (ProviderNotConnected semantics) and paid lanes reject
while paid_ops_enabled=false.
"""
from __future__ import annotations

import json
import sqlite3
from typing import TYPE_CHECKING

from avp import errors
from avp.creative.rights import RightsRepo
from avp.db import utc_now_iso
from avp.events import record_bypass_blocked, record_event
from avp.ids import new_id
from avp.logging_setup import get_logger, log
from avp.operations import Operations, build_key
from avp.providers.registry import REGISTRY, ProviderRegistry
from avp.repos import AssetsRepo, JobsRepo

if TYPE_CHECKING:  # pragma: no cover
    from avp.storage import StorageBackend

log_ = get_logger("avp.creative.generation")

REQUEST_STATES = {"REQUESTED", "VALIDATING", "READY", "SUBMITTED",
                  "PROCESSING", "COMPLETED", "FAILED", "CANCELLED",
                  "REJECTED", "IMPORT_REQUIRED", "EXPIRED"}
TRANSITIONS = {
    ("REQUESTED", "VALIDATING"), ("REQUESTED", "CANCELLED"),
    ("VALIDATING", "READY"), ("VALIDATING", "REJECTED"),
    ("VALIDATING", "IMPORT_REQUIRED"), ("VALIDATING", "CANCELLED"),
    ("READY", "SUBMITTED"), ("READY", "CANCELLED"), ("READY", "EXPIRED"),
    ("SUBMITTED", "PROCESSING"), ("SUBMITTED", "FAILED"),
    ("SUBMITTED", "CANCELLED"), ("SUBMITTED", "COMPLETED"),
    ("PROCESSING", "COMPLETED"), ("PROCESSING", "FAILED"),
    ("PROCESSING", "CANCELLED"),
    ("FAILED", "READY"),
    ("IMPORT_REQUIRED", "COMPLETED"), ("IMPORT_REQUIRED", "CANCELLED"),
}
# SUBMITTED/PROCESSING -> COMPLETED are the RECONCILIATION transitions: the
# work already succeeded but the completion was lost (DATA_MODEL §6 recovery:
# reconcile, never blind-retry).
TERMINAL_STATES = {"COMPLETED", "REJECTED", "CANCELLED", "EXPIRED"}
# states from which generation requests may be created/executed
REQUEST_JOB_STATES = {"PLANNING", "ASSET_PRODUCTION"}

OPERATION_MEDIA = {"generate_image": "IMAGE", "generate_video": "VIDEO",
                   "synthesize_speech": "AUDIO"}
OPERATION_OUTPUT_FORMAT = {"generate_image": "png", "generate_video": "mp4",
                           "synthesize_speech": "wav"}
IMPORT_OPERATIONS = {"import_image": "IMAGE", "import_video": "VIDEO",
                     "import_audio": "AUDIO", "import_reference": "OTHER"}
MANUAL_LANES = {"asset_import", "flow"}   # human-assisted -> IMPORT_REQUIRED


class GenerationRequestRepo:
    def __init__(self, conn: sqlite3.Connection, storage: "StorageBackend"):
        self.conn = conn
        self.storage = storage
        self.jobs = JobsRepo(conn)
        self.assets = AssetsRepo(conn, storage)
        self.providers = ProviderRegistry()
        self.rights = RightsRepo(conn)
        self.ops = Operations(conn)

    # -- creation --------------------------------------------------------------
    def create(self, job_id: str, *, provider_id: str, operation: str,
               prompt: str | None = None, parameters: dict | None = None,
               scene_id: str | None = None, shot_id: str | None = None,
               character_version_ids: list[str] | None = None,
               reference_asset_ids: list[str] | None = None,
               voice_profile_id: str | None = None,
               manifest_id: str | None = None,
               manifest_version: int | None = None,
               route_id: str | None = None) -> dict:
        job = self.jobs.get(job_id)
        if job["current_state"] not in REQUEST_JOB_STATES:
            raise errors.ContentStateError(
                f"generation requests are created in"
                f" {sorted(REQUEST_JOB_STATES)}; job is in"
                f" {job['current_state']}",
                job_id=job_id, current_state=job["current_state"])
        if self.providers.get(provider_id) is None:
            raise errors.InvalidStateValueError(
                f"provider {provider_id!r} is not declared in the provider"
                " capability registry", allowed=sorted(REGISTRY))
        if operation not in OPERATION_MEDIA and operation not in IMPORT_OPERATIONS:
            raise errors.InvalidStateValueError(
                f"operation {operation!r} is not a supported generation or"
                f" import operation",
                allowed=sorted(OPERATION_MEDIA) + sorted(IMPORT_OPERATIONS))
        if scene_id:
            self._scene(job_id, scene_id)
        if shot_id:
            self._shot(job_id, shot_id)
        char_ids = list(dict.fromkeys(character_version_ids or []))
        for cv_id in char_ids:
            self._character_version(cv_id)
        ref_ids = list(dict.fromkeys(reference_asset_ids or []))
        for rid in ref_ids:
            self._reference(rid)
        if manifest_id:
            row = self.conn.execute(
                "SELECT 1 FROM manifests WHERE job_id=? AND manifest_id=?",
                (job_id, manifest_id)).fetchone()
            if row is None:
                raise errors.NotFoundError(
                    f"manifest {manifest_id!r} not found for job {job_id!r}")
        request_id = new_id("genreq")
        now = utc_now_iso()
        self.conn.execute(
            "INSERT INTO generation_requests (request_id, job_id, manifest_id,"
            " manifest_version, scene_id, shot_id, character_version_ids_json,"
            " reference_asset_ids_json, voice_profile_id, provider_id,"
            " model_id, operation, route_id, prompt, parameters_json,"
            " status, state_history_json, created_at, updated_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (request_id, job_id, manifest_id, manifest_version, scene_id,
             shot_id, json.dumps(char_ids), json.dumps(ref_ids),
             voice_profile_id, provider_id, None, operation, route_id,
             prompt, json.dumps(parameters or {}, ensure_ascii=False,
                                sort_keys=True),
             "REQUESTED", json.dumps([{"from": None, "to": "REQUESTED",
                                       "at": now}]), now, now))
        record_event(self.conn, operation="generation_request_create",
                     outcome="SUCCEEDED", job_id=job_id,
                     detail={"request_id": request_id,
                             "provider_id": provider_id,
                             "operation": operation,
                             "scene_id": scene_id, "shot_id": shot_id,
                             "character_version_ids": char_ids,
                             "reference_asset_ids": ref_ids})
        log(log_, 20, "generation request created", request_id=request_id,
            provider=provider_id, operation=operation)
        return self.get(request_id)

    # -- retrieval ---------------------------------------------------------------
    def get(self, request_id: str) -> dict:
        row = self.conn.execute(
            "SELECT * FROM generation_requests WHERE request_id=?",
            (request_id,)).fetchone()
        if row is None:
            raise errors.NotFoundError(
                f"generation request {request_id!r} not found")
        return self._dict(row)

    def list(self, job_id: str, status: str | None = None) -> list[dict]:
        self.jobs.get(job_id)
        q = "SELECT * FROM generation_requests WHERE job_id=?"
        params: list = [job_id]
        if status:
            if status not in REQUEST_STATES:
                raise errors.InvalidStateValueError(
                    f"status must be one of {sorted(REQUEST_STATES)}")
            q += " AND status=?"
            params.append(status)
        q += " ORDER BY created_at DESC"
        return [self._dict(r) for r in self.conn.execute(q, params).fetchall()]

    @staticmethod
    def _dict(row) -> dict:
        d = dict(row)
        for key in ("character_version_ids_json", "reference_asset_ids_json",
                    "parameters_json", "dependencies_json",
                    "output_asset_ids_json", "failure_json",
                    "state_history_json"):
            raw = d.pop(key, None)
            if raw:
                try:
                    d[key[:-5]] = json.loads(raw)
                except (json.JSONDecodeError, TypeError):
                    d[key[:-5]] = raw
        return d

    # -- lifecycle ---------------------------------------------------------------
    def transition(self, request_id: str, to_state: str, *,
                   detail: dict | None = None) -> dict:
        req = self.get(request_id)
        from_state = req["status"]
        if to_state not in REQUEST_STATES:
            raise errors.GenerationStateError(
                f"{to_state!r} is not a generation-request state",
                request_id=request_id, from_state=from_state, to_state=to_state)
        if (from_state, to_state) not in TRANSITIONS:
            record_bypass_blocked(
                self.conn, operation="generation_request_transition",
                job_id=req["job_id"],
                detail={"request_id": request_id, "from_state": from_state,
                        "to_state": to_state,
                        "reason": "transition not in the approved lifecycle"})
            raise errors.GenerationStateError(
                f"{from_state} -> {to_state} is not an approved generation"
                " request transition",
                request_id=request_id, from_state=from_state, to_state=to_state)
        now = utc_now_iso()
        history = list(req.get("state_history") or [])
        history.append({"from": from_state, "to": to_state, "at": now,
                        **(detail or {})})
        self.conn.execute(
            "UPDATE generation_requests SET status=?, state_history_json=?,"
            " updated_at=? WHERE request_id=?",
            (to_state, json.dumps(history, ensure_ascii=False), now,
             request_id))
        record_event(self.conn, operation="generation_request_transition",
                     outcome="SUCCEEDED" if to_state not in ("FAILED", "REJECTED")
                     else "FAILED",
                     job_id=req["job_id"],
                     detail={"request_id": request_id,
                             "from_state": from_state, "to_state": to_state,
                             **(detail or {})})
        log(log_, 20, "generation request transition", request_id=request_id,
            transition=f"{from_state}->{to_state}")
        return self.get(request_id)

    def _fail(self, request_id: str, failure: dict) -> dict:
        req = self.get(request_id)
        self.conn.execute(
            "UPDATE generation_requests SET failure_json=? WHERE request_id=?",
            (json.dumps(failure, ensure_ascii=False), request_id))
        return req

    # -- references to related rows (validators) ---------------------------------
    def _scene(self, job_id: str, scene_id: str) -> dict:
        row = self.conn.execute("SELECT * FROM scenes WHERE scene_id=?",
                                (scene_id,)).fetchone()
        if row is None:
            raise errors.NotFoundError(f"scene {scene_id!r} not found")
        if row["job_id"] != job_id:
            raise errors.InvalidStateValueError(
                f"scene {scene_id} belongs to job {row['job_id']}, not"
                f" {job_id}")
        return dict(row)

    def _shot(self, job_id: str, shot_id: str) -> dict:
        row = self.conn.execute("SELECT * FROM shots WHERE shot_id=?",
                                (shot_id,)).fetchone()
        if row is None:
            raise errors.NotFoundError(f"shot {shot_id!r} not found")
        if row["job_id"] != job_id:
            raise errors.InvalidStateValueError(
                f"shot {shot_id} belongs to job {row['job_id']}, not"
                f" {job_id}")
        return dict(row)

    def _character_version(self, cv_id: str) -> dict:
        row = self.conn.execute(
            "SELECT * FROM character_versions WHERE character_version_id=?",
            (cv_id,)).fetchone()
        if row is None:
            raise errors.NotFoundError(
                f"character version {cv_id!r} not found")
        return dict(row)

    def _reference(self, ref_id: str) -> dict:
        row = self.conn.execute(
            "SELECT ra.*, a.sha256, a.superseded_by FROM reference_assets ra"
            " JOIN assets a ON a.asset_id=ra.asset_id WHERE ra.reference_id=?",
            (ref_id,)).fetchone()
        if row is None:
            raise errors.NotFoundError(f"reference {ref_id!r} not found")
        if row["superseded_by"]:
            raise errors.InvalidStateValueError(
                f"reference {ref_id} is superseded by {row['superseded_by']};"
                " reference the surviving version")
        return dict(row)


class GenerationService:
    """Validation + execution of generation requests (mock lanes only)."""

    def __init__(self, conn: sqlite3.Connection, storage: "StorageBackend",
                 settings):
        self.conn = conn
        self.storage = storage
        self.settings = settings
        self.repos = GenerationRequestRepo(conn, storage)
        self.providers = ProviderRegistry()
        self.rights = RightsRepo(conn)
        self.assets = AssetsRepo(conn, storage)
        self.ops = Operations(conn)
        self.jobs = JobsRepo(conn)
        from avp.creative.characters import CharacterRegistry
        from avp.creative.voice import VoiceProfileRegistry
        self.characters = CharacterRegistry(conn)
        self.voices = VoiceProfileRegistry(conn)

    # ------------------------------------------------------------------ validate
    def validate(self, request_id: str) -> dict:
        """VALIDATING: capability + rights checks (directive §5/§7). On
        success -> READY (automated lane) or IMPORT_REQUIRED (manual lane).
        On failure -> REJECTED with actionable reasons."""
        req = self.repos.get(request_id)
        if req["status"] == "READY":     # idempotent re-validation
            return {"request_id": request_id, "status": "READY",
                    "revalidated": True}
        self.repos.transition(request_id, "VALIDATING")
        reasons = self._validation_reasons(req)
        if reasons:
            failure = {"stage": "VALIDATING", "reasons": reasons,
                       "failed_at": utc_now_iso()}
            self.repos._fail(request_id, failure)
            self.repos.transition(request_id, "REJECTED",
                                  detail={"reasons": reasons})
            return {"request_id": request_id, "status": "REJECTED",
                    "reasons": reasons}
        declaration = self.providers.require(req["provider_id"])
        if declaration.lane == "manual_assisted":
            self.repos.transition(request_id, "IMPORT_REQUIRED",
                                  detail={"reason": "human-assisted lane;"
                                                    " import/register the"
                                                    " produced media"})
            return {"request_id": request_id, "status": "IMPORT_REQUIRED"}
        self._mark_ready(request_id, req)
        self.repos.transition(request_id, "READY",
                              detail={"fingerprint":
                                      self.repos.get(request_id)[
                                          "input_fingerprint"]})
        return {"request_id": request_id, "status": "READY"}

    def _validation_reasons(self, req: dict) -> list[dict]:
        reasons: list[dict] = []
        declaration = self.providers.get(req["provider_id"])
        if declaration is None:
            return [{"code": "PROVIDER_UNDECLARED", "field": "provider_id",
                     "message": f"provider {req['provider_id']!r} is not"
                                " declared in the capability registry"}]
        if not declaration.connected and declaration.lane == "declared_not_connected":
            # manual-assisted lanes (flow, asset_import) are expected to be
            # unconnected - they route to IMPORT_REQUIRED instead
            reasons.append({"code": "PROVIDER_NOT_CONNECTED",
                            "field": "provider_id",
                            "message": f"provider {req['provider_id']!r} is"
                                       " declared but not connected; no"
                                       " adapter exists (owner validation +"
                                       " authorization required)"})
        if req["operation"] not in declaration.operations:
            reasons.append({"code": "OPERATION_UNDECLARED",
                            "field": "operation",
                            "message": f"provider {req['provider_id']!r} does"
                                       f" not declare {req['operation']!r};"
                                       " declared:"
                                       f" {sorted(declaration.operations)}"})
        expected_format = OPERATION_OUTPUT_FORMAT.get(req["operation"])
        if expected_format and expected_format not in declaration.output_formats:
            reasons.append({"code": "OUTPUT_FORMAT_UNSUPPORTED",
                            "field": "operation",
                            "message": f"provider output formats"
                                       f" {sorted(declaration.output_formats)}"
                                       f" do not include the required"
                                       f" {expected_format!r}"})
        if declaration.paid and not self.settings.paid_ops_enabled:
            reasons.append({"code": "PAID_LANE_UNAUTHORIZED",
                            "field": "provider_id",
                            "message": "paid lanes refuse while"
                                       " paid_ops_enabled=false"})
        refs = req.get("reference_asset_ids") or []
        if refs and not declaration.supports_reference_images:
            reasons.append({"code": "REFERENCE_SUPPORT_MISSING",
                            "field": "reference_asset_ids",
                            "message": f"provider {req['provider_id']!r} does"
                                       " not advertise reference-image"
                                       " support"})
        chars = req.get("character_version_ids") or []
        if chars and not declaration.supports_character_references:
            reasons.append({"code": "CHARACTER_SUPPORT_MISSING",
                            "field": "character_version_ids",
                            "message": f"provider {req['provider_id']!r} does"
                                       " not advertise character-reference"
                                       " support"})
        params = req.get("parameters") or {}
        duration = params.get("duration_seconds")
        if (duration is not None and declaration.max_duration_seconds
                and float(duration) > declaration.max_duration_seconds):
            reasons.append({"code": "DURATION_CONSTRAINT_EXCEEDED",
                            "field": "parameters.duration_seconds",
                            "message": f"requested {duration}s exceeds the"
                                       f" declared maximum"
                                       f" {declaration.max_duration_seconds}s"})
        resolution = params.get("resolution")
        if (resolution and declaration.max_resolution
                and resolution != declaration.max_resolution):
            reasons.append({"code": "RESOLUTION_CONSTRAINT_EXCEEDED",
                            "field": "parameters.resolution",
                            "message": f"requested {resolution!r} exceeds the"
                                       f" declared maximum"
                                       f" {declaration.max_resolution!r}"})
        if req["operation"] == "synthesize_speech":
            if not req.get("voice_profile_id"):
                reasons.append({"code": "VOICE_PROFILE_REQUIRED",
                                "field": "voice_profile_id",
                                "message": "speech synthesis requires a"
                                           " voice profile"})
            else:
                try:
                    self.voices.get(req["voice_profile_id"])
                except errors.NotFoundError:
                    reasons.append({"code": "VOICE_PROFILE_NOT_FOUND",
                                    "field": "voice_profile_id",
                                    "message": "voice profile"
                                               f" {req['voice_profile_id']!r}"
                                               " does not exist"})
        # rights: PROHIBITED inputs block the request (directive §7)
        subjects: list[tuple[str, str]] = [("PROVIDER", req["provider_id"])]
        subjects += [("REFERENCE", rid) for rid in refs]
        subjects += [("CHARACTER_VERSION", cv) for cv in chars]
        if req.get("voice_profile_id"):
            subjects.append(("VOICE_PROFILE", req["voice_profile_id"]))
        aggregate = self.rights.aggregate(subjects)
        if aggregate["rights_status"] == "PROHIBITED":
            blocked = [f"{t}:{s}" for t, s in subjects
                       if self.rights.status_for(t, s)["rights_status"]
                       == "PROHIBITED"]
            reasons.append({"code": "RIGHTS_PROHIBITED", "field": "inputs",
                            "message": "referenced subjects are PROHIBITED:"
                                       f" {blocked}"})
        return reasons

    def _mark_ready(self, request_id: str, req: dict) -> dict:
        """Compute the DATA_MODEL §4 input fingerprint + dependency list."""
        fingerprint = self.compute_fingerprint(req)
        dependencies = self._dependency_list(req)
        subjects = [("REFERENCE", rid) for rid in
                    (req.get("reference_asset_ids") or [])]
        subjects += [("CHARACTER_VERSION", cv) for cv in
                     (req.get("character_version_ids") or [])]
        if req.get("voice_profile_id"):
            subjects.append(("VOICE_PROFILE", req["voice_profile_id"]))
        rights = self.rights.aggregate(subjects)
        now = utc_now_iso()
        self.conn.execute(
            "UPDATE generation_requests SET input_fingerprint=?,"
            " dependencies_json=?, updated_at=? WHERE request_id=?",
            (fingerprint, json.dumps(dependencies, ensure_ascii=False), now,
             request_id))
        return {"fingerprint": fingerprint, "dependencies": dependencies,
                "rights": rights["rights_status"]}

    def compute_fingerprint(self, req: dict) -> str:
        """DATA_MODEL §4 asset input fingerprint (deterministic)."""
        import hashlib
        ref_rows = []
        for rid in req.get("reference_asset_ids") or []:
            r = self.repos._reference(rid)
            ref_rows.append({"reference_id": rid, "sha256": r["sha256"]})
        basis = {
            "operation": req["operation"],
            "scene_id": req.get("scene_id"),
            "shot_id": req.get("shot_id"),
            "manifest_version": req.get("manifest_version"),
            "character_version_ids": req.get("character_version_ids") or [],
            "voice_profile_id": req.get("voice_profile_id"),
            "references": sorted(ref_rows, key=lambda r: r["reference_id"]),
            "prompt_text": req.get("prompt") or "",
            "provider_id": req["provider_id"],
            "parameters": req.get("parameters") or {},
        }
        canonical = json.dumps(basis, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(canonical.encode()).hexdigest()

    def _dependency_list(self, req: dict) -> list[dict]:
        deps = []
        for rid in req.get("reference_asset_ids") or []:
            r = self.repos._reference(rid)
            deps.append({"kind": "ASSET", "ref": r["asset_id"],
                         "component": f"reference:{r['reference_category']}"})
        for cv in req.get("character_version_ids") or []:
            deps.append({"kind": "CHARACTER_VERSION", "ref": cv,
                         "component": "character_visual_identity"})
        if req.get("voice_profile_id"):
            deps.append({"kind": "VOICE_PROFILE",
                         "ref": req["voice_profile_id"],
                         "component": "voice_identity"})
        if req.get("manifest_id"):
            deps.append({"kind": "MANIFEST", "ref":
                         f"{req['manifest_id']}@{req.get('manifest_version')}",
                         "component": "manifest_binding"})
        return deps

    # ------------------------------------------------------------------ execute
    def execute(self, request_id: str) -> dict:
        """READY → SUBMITTED → PROCESSING → COMPLETED on the connected mock
        lane; registers the output asset with full provenance. In-flight and
        lost-success states are RECONCILED (DATA_MODEL §6), never blind-
        retried; retries after FAILED go through retry()."""
        req = self.repos.get(request_id)
        job_id = req["job_id"]
        status = req["status"]
        if status == "COMPLETED":
            return {"request_id": request_id, "status": "COMPLETED",
                    "reused": True,
                    "output_asset_ids": req.get("output_asset_ids") or []}
        if status == "IMPORT_REQUIRED":
            raise errors.InvalidStateValueError(
                "this request is on a human-assisted lane; register the"
                " produced media via complete_import")
        if status == "FAILED":
            raise errors.GenerationStateError(
                "request is FAILED; retry() re-enters READY and executes",
                request_id=request_id, from_state=status)

        if status in ("SUBMITTED", "PROCESSING"):
            # recovery: reconcile in-flight/lost-success states
            prior = self._succeeded_attempt(req)
            if prior:
                asset_ids = (prior.get("result_json") or {}).get(
                    "output_asset_ids") or []
                self.repos.transition(request_id, "COMPLETED",
                                      detail={"reconciled": True,
                                              "operation_key":
                                              prior["operation_key"]})
                return {"request_id": request_id, "status": "COMPLETED",
                        "reused": True, "output_asset_ids": asset_ids,
                        "reconciled_from": prior["operation_key"]}
            current = self._attempt_record(req)
            if current and current["status"] == "FAILED":
                self.repos.transition(request_id, "FAILED",
                                      detail={"reconciled_failure": True,
                                              "operation_key":
                                              current["operation_key"]})
                return {"request_id": request_id, "status": "FAILED",
                        "reused": False,
                        "operation_key": current["operation_key"]}
            raise errors.OperationInFlightError(
                f"request {request_id} is in flight ({status}); reconcile"
                " instead of blind retry", request_id=request_id)
        if status != "READY":
            raise errors.GenerationStateError(
                f"execution requires a READY request; request is {status}",
                request_id=request_id, from_state=status)
        declaration = self.providers.require(req["provider_id"])
        if declaration.lane == "manual_assisted":
            self.repos.transition(request_id, "IMPORT_REQUIRED",
                                  detail={"reason": "human-assisted lane"})
            raise errors.InvalidStateValueError(
                f"provider {req['provider_id']!r} is a manual-assisted lane;"
                " register the produced media via complete_import")
        if req.get("operation") in IMPORT_OPERATIONS:
            raise errors.InvalidStateValueError(
                "import operations are completed via complete_import")

        # GUARD 1 - reconcile a lost success (never re-execute completed work)
        prior = self._succeeded_attempt(req)
        if prior:
            asset_ids = (prior.get("result_json") or {}).get(
                "output_asset_ids") or []
            self.repos.transition(request_id, "COMPLETED",
                                  detail={"reconciled": True,
                                          "operation_key": prior["operation_key"]})
            return {"request_id": request_id, "status": "COMPLETED",
                    "reused": True, "output_asset_ids": asset_ids,
                    "reconciled_from": prior["operation_key"]}

        attempt = int(req.get("attempt") or 0) + 1
        key = build_key(job_id, "ASSET_PRODUCTION", request_id,
                        req["operation"], attempt)
        self.repos.transition(request_id, "SUBMITTED",
                              detail={"attempt": attempt,
                                      "operation_key": key})
        # generation_jobs row (DATA_MODEL §3.11) - one row per attempt
        gen_job_id = new_id("genjob")
        primary_cv = (req.get("character_version_ids") or [None])[0]
        self.conn.execute(
            "INSERT INTO generation_jobs (generation_job_id, job_id, scene_id,"
            " character_version_id, voice_profile_id, provider_id, model_id,"
            " operation, status, attempt, operation_key, started_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (gen_job_id, job_id, req.get("scene_id"), primary_cv,
             req.get("voice_profile_id"), req["provider_id"],
             declaration.model_id, req["operation"], "PENDING", attempt, key,
             utc_now_iso()))
        self.conn.execute(
            "UPDATE generation_requests SET attempt=?, operation_key=?,"
            " updated_at=? WHERE request_id=?",
            (attempt, key, utc_now_iso(), request_id))
        self.repos.transition(request_id, "PROCESSING")
        self.conn.execute(
            "UPDATE generation_jobs SET status='RUNNING' WHERE"
            " generation_job_id=?", (gen_job_id,))

        payload = self._build_payload(req, declaration)
        try:
            runner = self.ops.run_idempotent(
                key=key, job_id=job_id, stage="ASSET_PRODUCTION",
                operation=req["operation"], target_id=request_id,
                attempt_intent=attempt,
                execute=lambda: self._run_attempt(req, declaration, payload))
        except Exception as exc:
            self.conn.execute(
                "UPDATE generation_jobs SET status='FAILED',"
                " error_class=?, error_detail=?, finished_at=? WHERE"
                " generation_job_id=?",
                (getattr(exc, "code", "TRANSIENT"), str(exc), utc_now_iso(),
                 gen_job_id))
            failure = {"stage": "PROCESSING", "attempt": attempt,
                       "operation_key": key,
                       "error_class": getattr(exc, "code", "TRANSIENT"),
                       "error_detail": str(exc)[:500],
                       "failed_at": utc_now_iso()}
            self.repos._fail(request_id, failure)
            self.repos.transition(request_id, "FAILED",
                                  detail={"error": str(exc)[:200],
                                          "attempt": attempt})
            raise
        result = runner["result"]
        if runner["status"] == "SKIPPED":
            # same key already succeeded (response previously lost)
            asset_ids = result.get("output_asset_ids") or []
            self.repos.transition(request_id, "COMPLETED",
                                  detail={"skipped_duplicate": True,
                                          "operation_key": key})
            return {"request_id": request_id, "status": "COMPLETED",
                    "reused": True, "output_asset_ids": asset_ids,
                    "operation_key": key}
        asset_ids = result.get("output_asset_ids") or []
        self.conn.execute(
            "UPDATE generation_jobs SET status='SUCCEEDED', asset_id=?,"
            " finished_at=? WHERE generation_job_id=?",
            (asset_ids[0] if asset_ids else None, utc_now_iso(), gen_job_id))
        self.repos.transition(request_id, "COMPLETED",
                              detail={"output_asset_ids": asset_ids,
                                      "operation_key": key,
                                      "fingerprint":
                                      result.get("input_fingerprint")})
        return {"request_id": request_id, "status": "COMPLETED",
                "reused": False, "output_asset_ids": asset_ids,
                "operation_key": key}

    def _succeeded_attempt(self, req: dict) -> dict | None:
        rows = self.ops.for_job(req["job_id"])
        for r in rows:
            if (r["target_id"] == req["request_id"]
                    and r["operation"] == req["operation"]
                    and r["status"] == "SUCCEEDED"):
                return r
        return None

    def _attempt_record(self, req: dict) -> dict | None:
        """The operation record of the request's CURRENT attempt (its
        stored operation_key), if any."""
        key = req.get("operation_key")
        return self.ops.lookup(key) if key else None

    def _build_payload(self, req: dict, declaration) -> dict:
        refs = []
        for rid in req.get("reference_asset_ids") or []:
            r = self.repos._reference(rid)
            refs.append({"reference_id": rid, "asset_id": r["asset_id"],
                         "sha256": r["sha256"],
                         "reference_category": r["reference_category"]})
        chars = []
        for cv in req.get("character_version_ids") or []:
            v = self.characters.get_version(cv)
            chars.append({
                "character_version_id": cv,
                "character_id": v["character_id"],
                "version": v["version"],
                "visual_identity": v.get("visual_identity"),
                "continuity_rules": v.get("continuity_rules"),
                "status": v["status"],
            })
        payload = {
            "prompt": req.get("prompt") or "",
            "references": refs,
            "character_versions": chars,
            "parameters": req.get("parameters") or {},
        }
        if req["operation"] == "synthesize_speech":
            vp = self.voices.get(req["voice_profile_id"])
            payload["voice"] = {
                "voice_profile_id": vp["voice_profile_id"],
                "name": vp["name"],
                "language": vp["language"],
                "accent_description": vp.get("accent_description"),
                "delivery_instructions": vp.get("delivery_instructions"),
                "speaking_pace": vp.get("speaking_pace"),
            }
        return payload

    def _run_attempt(self, req: dict, declaration, payload: dict) -> dict:
        """The side-effecting attempt: provider call + output asset
        registration with fingerprint reuse (GUARD 2) + provenance."""
        adapter = self.providers.create_adapter(
            req["provider_id"], self.conn, self.settings,
            job_id=req["job_id"])
        artifact = adapter.execute(req["operation"], payload)

        fingerprint = self.compute_fingerprint(req)
        # GUARD 2 - DATA_MODEL §4: same fingerprint = same asset; reuse it
        existing = self.conn.execute(
            "SELECT asset_id FROM assets WHERE input_fingerprint=? AND"
            " superseded_by IS NULL ORDER BY created_at LIMIT 1",
            (fingerprint,)).fetchone()
        if existing:
            self._record_provenance(existing["asset_id"], req)
            record_event(self.conn, operation="generation_asset_reused",
                         outcome="SUCCEEDED", job_id=req["job_id"],
                         asset_id=existing["asset_id"],
                         detail={"request_id": req["request_id"],
                                 "input_fingerprint": fingerprint})
            return {"output_asset_ids": [existing["asset_id"]],
                    "input_fingerprint": fingerprint, "reused_asset": True}

        media = OPERATION_MEDIA[req["operation"]]
        asset = self.assets.register(
            asset_type=media, file_name=(
                f"{req['operation']}_{artifact['content_sha256'][:12]}."
                + ("png" if media == "IMAGE" else
                   "mp4" if media == "VIDEO" else "wav")),
            data=artifact["bytes"], job_id=req["job_id"],
            mime_type={"IMAGE": "image/png", "VIDEO": "video/mp4",
                       "AUDIO": "audio/wav"}[media],
            source_type="api_automated", provider_id=req["provider_id"],
            provider_job_id=artifact.get("artifact_ref"),
            model_id=declaration.model_id,
            generation_prompt=req.get("prompt"),
            input_fingerprint=fingerprint,
            character_version_id=(req.get("character_version_ids") or [None])[0],
            scene_id=req.get("scene_id"),
            duration_seconds=artifact.get("duration_seconds"),
            width=artifact.get("width"), height=artifact.get("height"),
            frame_rate=artifact.get("frame_rate"),
            audio_sample_rate=artifact.get("audio_sample_rate"),
            license_metadata={
                "note": "generated via MOCK lane - not for commercial use"
                        " until rights are evaluated",
                "provider_licensing_status": declaration.licensing_status,
            })
        self._record_provenance(asset["asset_id"], req)
        # mock outputs are UNVERIFIED until a human evaluation - never CLEARED
        self.rights.assert_status(
            subject_type="ASSET", subject_id=asset["asset_id"],
            rights_status="UNVERIFIED", evaluator="system",
            notes="mock-lane generated output; rights not yet evaluated",
            job_id=req["job_id"])
        self.conn.execute(
            "UPDATE generation_requests SET output_asset_ids_json=?"
            " WHERE request_id=?",
            (json.dumps([asset["asset_id"]]), req["request_id"]))
        return {"output_asset_ids": [asset["asset_id"]],
                "input_fingerprint": fingerprint, "reused_asset": False,
                "asset": {"asset_id": asset["asset_id"],
                          "sha256": asset["sha256"],
                          "storage_uri": asset["storage_uri"]}}

    def _record_provenance(self, asset_id: str, req: dict) -> None:
        for dep in self._dependency_list(req):
            self.assets.add_dependency(
                asset_id,
                depends_on_asset_id=dep["ref"] if dep["kind"] == "ASSET" else None,
                depends_on_kind=dep["kind"],
                depends_on_ref=None if dep["kind"] == "ASSET" else dep["ref"],
                component=dep["component"])
            if dep["kind"] == "CHARACTER_VERSION":
                # freeze rule: the version is now used by an asset (DATA_MODEL §3.7)
                self.characters.freeze_if_referenced(
                    dep["ref"], reason=f"used by generated asset {asset_id}")

    # ------------------------------------------------------------------ retry
    def retry(self, request_id: str) -> dict:
        req = self.repos.get(request_id)
        if req["status"] == "COMPLETED":
            return {"request_id": request_id, "status": "COMPLETED",
                    "reused": True,
                    "output_asset_ids": req.get("output_asset_ids") or []}
        if req["status"] != "FAILED":
            raise errors.GenerationStateError(
                f"only FAILED requests can be retried; request is"
                f" {req['status']}", request_id=request_id,
                from_state=req["status"])
        self.repos.transition(request_id, "READY",
                              detail={"retry": True,
                                      "previous_failure":
                                      (req.get("failure") or {}).get("stage")})
        return self.execute(request_id)

    # ------------------------------------------------------------------ import
    def complete_import(self, request_id: str, *, data: bytes,
                        file_name: str, mime_type: str | None = None,
                        license_metadata: dict | None = None,
                        source_type: str = "external_import",
                        notes: str | None = None) -> dict:
        """IMPORT_REQUIRED → COMPLETED: a human registered the produced
        media; it enters the SAME asset registry with provenance + rights."""
        req = self.repos.get(request_id)
        if req["status"] != "IMPORT_REQUIRED":
            raise errors.GenerationStateError(
                f"only IMPORT_REQUIRED requests accept imports; request is"
                f" {req['status']}", request_id=request_id,
                from_state=req["status"])
        if not (license_metadata or {}).get("license_ref") and not (
                license_metadata or {}).get("source_attribution"):
            raise errors.InvalidStateValueError(
                "imported media requires license metadata with"
                " license_ref or source_attribution (DATA_MODEL §9)")
        media = (IMPORT_OPERATIONS.get(req["operation"])
                 or OPERATION_MEDIA.get(req["operation"]) or "OTHER")
        fingerprint = self.compute_fingerprint(req)
        existing = self.conn.execute(
            "SELECT asset_id FROM assets WHERE input_fingerprint=? AND"
            " superseded_by IS NULL ORDER BY created_at LIMIT 1",
            (fingerprint,)).fetchone()
        if existing:
            asset = self.assets.get(existing["asset_id"])
            reused = True
        else:
            asset = self.assets.register(
                asset_type=media, file_name=file_name, data=data,
                job_id=req["job_id"], mime_type=mime_type,
                source_type=source_type, provider_id=req["provider_id"],
                model_id=req.get("model_id"),
                generation_prompt=req.get("prompt"),
                input_fingerprint=fingerprint,
                character_version_id=(req.get("character_version_ids")
                                      or [None])[0],
                scene_id=req.get("scene_id"),
                license_metadata=license_metadata)
            self._record_provenance(asset["asset_id"], req)
            self.rights.assert_status(
                subject_type="ASSET", subject_id=asset["asset_id"],
                rights_status="UNVERIFIED", evaluator="system",
                notes="imported media; rights evaluation pending",
                job_id=req["job_id"])
            reused = False
        key = build_key(req["job_id"], "ASSET_PRODUCTION", request_id,
                        "import_asset", 1)
        self.ops.run_idempotent(
            key=key, job_id=req["job_id"], stage="ASSET_PRODUCTION",
            operation="import_asset", target_id=request_id,
            execute=lambda: {"output_asset_ids": [asset["asset_id"]],
                             "imported": True})
        self.conn.execute(
            "UPDATE generation_requests SET output_asset_ids_json=?,"
            " operation_key=?, updated_at=? WHERE request_id=?",
            (json.dumps([asset["asset_id"]]), key, utc_now_iso(), request_id))
        self.repos.transition(request_id, "COMPLETED",
                              detail={"imported": True,
                                      "output_asset_ids": [asset["asset_id"]]})
        return {"request_id": request_id, "status": "COMPLETED",
                "output_asset_ids": [asset["asset_id"]],
                "reused_asset": reused}

    # ------------------------------------------------------------------ cancel/expire
    def cancel(self, request_id: str, reason: str | None = None) -> dict:
        req = self.repos.get(request_id)
        if req["status"] in TERMINAL_STATES:
            raise errors.GenerationStateError(
                f"request already terminal ({req['status']})",
                request_id=request_id, from_state=req["status"])
        return self.repos.transition(request_id, "CANCELLED",
                                     detail={"reason": reason})

    def expire(self, request_id: str) -> dict:
        req = self.repos.get(request_id)
        if req["status"] != "READY":
            raise errors.GenerationStateError(
                f"only READY requests expire; request is {req['status']}",
                request_id=request_id, from_state=req["status"])
        return self.repos.transition(request_id, "EXPIRED",
                                     detail={"reason": "stale request"})
