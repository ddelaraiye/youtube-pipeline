"""Data access over the SQLite production database - the SOLE authoritative
store of production state (D-ADD-7 boundary).

repos.py holds the application-layer operations:
  - JobsRepo        job creation/lifecycle, validated state transitions with
                    history, checkpoints, failure recording, workflow executions
  - ManifestsRepo   versioned manifest records (content via StorageBackend)
  - AssetsRepo      asset registration/supersession/approval + dependency graph

Every accepted state transition is validated against STATE_MACHINE §3 and
recorded in state_transitions (append-only); invalid ones are rejected and
logged as BYPASS_BLOCKED events. A failed operation NEVER silently changes
job state (STATE_MACHINE §4).
"""
from __future__ import annotations

import json
import sqlite3

from avp import errors, statemachine
from avp.db import utc_now_iso
from avp.events import record_event, record_bypass_blocked
from avp.ids import new_id
from avp.logging_setup import get_logger, log
from avp.operations import Operations
from avp.storage import SOURCE_TYPES, StorageBackend, sha256_bytes, safe_file_name

log_ = get_logger("avp.repos")

ASSET_TYPES = {
    "IMAGE", "VIDEO", "AUDIO", "MUSIC", "SOUND_EFFECT", "SUBTITLE",
    "GRAPHIC", "THUMBNAIL", "REFERENCE_IMAGE", "OTHER",
}
APPROVAL_STATUSES = {
    "REQUESTED", "GENERATING", "GENERATED", "IMPORTED", "VALIDATED",
    "APPROVED", "REJECTED", "SUPERSEDED", "ARCHIVED",
}
# approval-status flow validated in M1 (full graph completes at M3/M5)
APPROVAL_FLOW = {
    ("REQUESTED", "GENERATED"), ("REQUESTED", "GENERATING"),
    ("GENERATING", "GENERATED"), ("GENERATED", "VALIDATED"),
    ("IMPORTED", "VALIDATED"), ("VALIDATED", "APPROVED"),
    ("VALIDATED", "REJECTED"), ("APPROVED", "ARCHIVED"),
    ("REJECTED", "ARCHIVED"), ("GENERATED", "ARCHIVED"), ("IMPORTED", "ARCHIVED"),
}
ERROR_CLASSES = {"TRANSIENT", "PERMANENT", "QUOTA", "BUDGET", "CAPABILITY"}
# approval status implied by the asset's source_type at registration
_STATUS_FOR_SOURCE = {"api_automated": "GENERATED", "system_generated": "GENERATED",
                      "flow_manual": "IMPORTED", "external_import": "IMPORTED"}
# source types that carry license obligations (DATA_MODEL §9: imported
# assets require license metadata before they can reach VALIDATED)
_LICENSE_REQUIRED_SOURCES = {"external_import", "flow_manual"}


def _row_to_dict(row) -> dict:
    d = dict(row)
    for key in ("license_metadata", "dialogue_json", "script_line_ids", "definition_yaml"):
        if d.get(key) and isinstance(d[key], str):
            try:
                d[key] = json.loads(d[key])
            except (json.JSONDecodeError, TypeError):
                pass
    return d


class JobsRepo:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn
        self.ops = Operations(conn)

    # -- creation / retrieval ----------------------------------------------
    def create(self, *, title: str, idea_text: str | None = None,
               channel_id: str = "chan_default",
               profile_id: str = "prof_action_cinematic",
               profile_version: int | None = None,
               budget_cap_minor: int | None = None,
               budget_currency: str = "USD") -> dict:
        if not title or not title.strip():
            raise errors.InvalidStateValueError("title must not be empty")
        channel = self.conn.execute("SELECT * FROM channels WHERE channel_id=?",
                                    (channel_id,)).fetchone()
        if channel is None:
            raise errors.NotFoundError(f"channel {channel_id!r} does not exist")
        if profile_version is None:
            prow = self.conn.execute(
                "SELECT * FROM production_profiles WHERE profile_id=?"
                " ORDER BY version DESC LIMIT 1", (profile_id,)).fetchone()
        else:
            prow = self.conn.execute(
                "SELECT * FROM production_profiles WHERE profile_id=? AND version=?",
                (profile_id, profile_version)).fetchone()
        if prow is None:
            raise errors.NotFoundError(f"profile {profile_id!r}@{profile_version} does not exist")
        job_id = new_id("job")
        now = utc_now_iso()
        self.conn.execute(
            "INSERT INTO production_jobs (job_id, channel_id, profile_id, profile_version,"
            " title, current_state, current_stage, idea_text, budget_cap_minor,"
            " budget_currency, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (job_id, channel_id, prow["profile_id"], prow["version"], title.strip(),
             "IDEA", "INTAKE", idea_text, budget_cap_minor, budget_currency, now, now),
        )
        record_event(self.conn, operation="job_create", outcome="STARTED", job_id=job_id,
                     detail={"title": title, "profile": f"{profile_id}@{prow['version']}"})
        return self.get(job_id)

    def get(self, job_id: str) -> dict:
        row = self.conn.execute("SELECT * FROM production_jobs WHERE job_id=?",
                                (job_id,)).fetchone()
        if row is None:
            raise errors.NotFoundError(f"job {job_id!r} not found")
        return _row_to_dict(row)

    def list(self, state: str | None = None, limit: int = 50, offset: int = 0) -> list[dict]:
        if state and state not in statemachine.STATES:
            raise errors.InvalidStateValueError(f"unknown state {state!r}",
                                                allowed=sorted(statemachine.STATES))
        q = "SELECT * FROM production_jobs"
        params: list = []
        if state:
            q += " WHERE current_state=?"
            params.append(state)
        q += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
        rows = self.conn.execute(q, [*params, limit, offset]).fetchall()
        return [_row_to_dict(r) for r in rows]

    def refresh_spent(self, job_id: str) -> int:
        row = self.conn.execute(
            "SELECT COALESCE(SUM(estimated_cost_minor),0) AS spent FROM usage_records"
            " WHERE job_id=?", (job_id,)).fetchone()
        self.conn.execute("UPDATE production_jobs SET spent_estimate_minor=?, updated_at=?"
                          " WHERE job_id=?", (row["spent"], utc_now_iso(), job_id))
        return row["spent"]

    # -- state machine -------------------------------------------------------
    def transition(self, job_id: str, to_state: str, *, actor: str = "system",
                   reason: str | None = None) -> dict:
        """Validate + apply a state transition, recording history and events."""
        job = self.get(job_id)
        from_state = job["current_state"]
        if to_state not in statemachine.STATES:
            detail = {"job_id": job_id, "from_state": from_state, "to_state": to_state,
                      "actor": actor, "reason": "unknown state value"}
            record_bypass_blocked(self.conn, operation="state_transition", job_id=job_id,
                                  detail=detail)
            raise errors.InvalidTransitionError(
                f"{to_state!r} is not an approved state", **detail)
        if not statemachine.is_valid_transition(from_state, to_state):
            detail = {"job_id": job_id, "from_state": from_state, "to_state": to_state,
                      "actor": actor, "reason": "transition not in the approved table"}
            record_bypass_blocked(self.conn, operation="state_transition", job_id=job_id,
                                  detail=detail)
            raise errors.InvalidTransitionError(
                f"{from_state} -> {to_state} is not an approved transition", **detail)
        if to_state == statemachine.PAUSED_STATE and from_state != statemachine.PAUSED_STATE:
            if not reason:
                raise errors.InvalidTransitionError(
                    "pausing requires a reason naming the exhausted allowance")
        if from_state == statemachine.PAUSED_STATE:
            history = self.transitions(job_id)
            expected = statemachine.resolve_resume_target(history)
            if expected and to_state != expected:
                raise errors.InvalidTransitionError(
                    f"resume from {statemachine.PAUSED_STATE} must return to the"
                    f" paused-from state {expected!r}, not {to_state!r}",
                    job_id=job_id, from_state=from_state, to_state=to_state)
        tid = new_id("trn")
        now = utc_now_iso()
        new_stage = statemachine.STAGE_FOR_STATE.get(to_state, job["current_stage"])
        self.conn.execute(
            "INSERT INTO state_transitions (transition_id, job_id, from_state, to_state,"
            " actor, reason, created_at) VALUES (?,?,?,?,?,?,?)",
            (tid, job_id, from_state, to_state, actor, reason, now),
        )
        self.conn.execute(
            "UPDATE production_jobs SET current_state=?, current_stage=?, updated_at=?"
            " WHERE job_id=?", (to_state, new_stage, now, job_id),
        )
        record_event(self.conn, operation="state_transition", outcome="SUCCEEDED",
                     job_id=job_id,
                     detail={"from_state": from_state, "to_state": to_state,
                             "actor": actor, "reason": reason, "transition_id": tid})
        log(log_, 20, "state transition applied", job_id=job_id,
            transition=f"{from_state}->{to_state}", actor=actor)
        return {"transition_id": tid, "job_id": job_id, "from_state": from_state,
                "to_state": to_state, "actor": actor, "reason": reason, "created_at": now}

    def transitions(self, job_id: str) -> list[dict]:
        self.get(job_id)
        # rowid = insertion order (chronological even within the same second)
        rows = self.conn.execute(
            "SELECT * FROM state_transitions WHERE job_id=? ORDER BY rowid DESC",
            (job_id,)).fetchall()
        return [dict(r) for r in rows]

    def record_failure(self, job_id: str, *, error_class: str, detail: str,
                       actor: str = "system", operation: str | None = None) -> dict:
        """Record an operation-level failure WITHOUT changing job state
        (STATE_MACHINE §4: the job stays in its stage; retries act at the
        operation level)."""
        self.get(job_id)
        if error_class not in ERROR_CLASSES:
            raise errors.InvalidStateValueError(
                f"error_class must be one of {sorted(ERROR_CLASSES)}")
        event_id = record_event(self.conn, operation=operation or "operation_failure",
                                outcome="FAILED", job_id=job_id,
                                detail={"error_class": error_class, "detail": detail,
                                        "actor": actor})
        return {"event_id": event_id, "job_id": job_id, "error_class": error_class,
                "job_state_unchanged": True}

    # -- checkpoints + recovery (DATA_MODEL §7, STATE_MACHINE §5) ------------
    def write_checkpoint(self, job_id: str, stage: str, *,
                         manifest_version: int | None = None,
                         payload_uri: str | None = None) -> dict:
        self.get(job_id)
        if stage not in statemachine.STAGES:
            raise errors.InvalidStateValueError(f"stage must be one of {statemachine.STAGES}")
        cp_id = new_id("ckpt")
        self.conn.execute(
            "INSERT INTO checkpoints (checkpoint_id, job_id, stage, status,"
            " manifest_version, payload_uri, created_at) VALUES (?,?,?,?,?,?,?)",
            (cp_id, job_id, stage, "VALID", manifest_version, payload_uri, utc_now_iso()),
        )
        return dict(self.conn.execute("SELECT * FROM checkpoints WHERE checkpoint_id=?",
                                      (cp_id,)).fetchone())

    def newest_valid_checkpoint(self, job_id: str) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM checkpoints WHERE job_id=? AND status='VALID'"
            " ORDER BY rowid DESC LIMIT 1", (job_id,)).fetchone()
        return dict(row) if row else None

    def resume_plan(self, job_id: str) -> dict:
        """STATE_MACHINE §5: resume = newest valid checkpoint + skip completed
        operation keys; in-flight ones need reconciliation, not blind retry."""
        job = self.get(job_id)
        checkpoint = self.newest_valid_checkpoint(job_id)
        pending = self.ops.for_job(job_id, statuses={"PENDING", "RUNNING", "FAILED"})
        return {
            "job_id": job_id,
            "current_state": job["current_state"],
            "resume_stage": checkpoint["stage"] if checkpoint else job["current_stage"],
            "checkpoint": checkpoint,
            "pending_operations": pending,
        }

    # -- workflow executions (descriptive only, STATE_MACHINE §1) ------------
    def start_execution(self, job_id: str, workflow_name: str) -> dict:
        self.get(job_id)
        eid = new_id("wfexec")
        self.conn.execute(
            "INSERT INTO workflow_executions (execution_id, job_id, workflow_name,"
            " status, started_at) VALUES (?,?,?,?,?)",
            (eid, job_id, workflow_name, "RUNNING", utc_now_iso()),
        )
        return dict(self.conn.execute("SELECT * FROM workflow_executions WHERE execution_id=?",
                                      (eid,)).fetchone())

    def finish_execution(self, execution_id: str, status: str,
                         error_detail: str | None = None) -> dict:
        row = self.conn.execute("SELECT * FROM workflow_executions WHERE execution_id=?",
                                (execution_id,)).fetchone()
        if row is None:
            raise errors.NotFoundError(f"workflow execution {execution_id!r} not found")
        if status not in {"SUCCEEDED", "FAILED", "CANCELLED"}:
            raise errors.InvalidStateValueError("execution status must be SUCCEEDED|FAILED|CANCELLED")
        self.conn.execute(
            "UPDATE workflow_executions SET status=?, finished_at=?, error_detail=?"
            " WHERE execution_id=?", (status, utc_now_iso(), error_detail, execution_id),
        )
        return dict(self.conn.execute("SELECT * FROM workflow_executions WHERE execution_id=?",
                                      (execution_id,)).fetchone())


class ManifestsRepo:
    def __init__(self, conn: sqlite3.Connection, storage: StorageBackend):
        self.conn = conn
        self.storage = storage
        self.jobs = JobsRepo(conn)

    def create(self, job_id: str, content: dict | str,
               manifest_id: str | None = None) -> dict:
        self.jobs.get(job_id)
        if isinstance(content, dict):
            text = json.dumps(content, ensure_ascii=False, sort_keys=True)
        else:
            text = content
        row = self.conn.execute("SELECT COALESCE(MAX(version),0)+1 AS v FROM manifests"
                                " WHERE job_id=?", (job_id,)).fetchone()
        version = row["v"]
        manifest_id = manifest_id or new_id("man")
        info = self.storage.put_text(
            self.storage.job_dir(job_id, "manifests") / f"manifest_v{version}_{manifest_id}.json",
            text)
        self.conn.execute(
            "INSERT INTO manifests (manifest_id, job_id, version, content_uri,"
            " content_hash, validated, created_at) VALUES (?,?,?,?,?,0,?)",
            (manifest_id, job_id, version, info["storage_uri"], info["sha256"], utc_now_iso()),
        )
        record_event(self.conn, operation="manifest_create", outcome="SUCCEEDED",
                     job_id=job_id,
                     detail={"manifest_id": manifest_id, "version": version,
                             "content_hash": info["sha256"]})
        return _row_to_dict(self.conn.execute(
            "SELECT * FROM manifests WHERE manifest_id=?", (manifest_id,)).fetchone())

    def get(self, job_id: str, manifest_id: str) -> dict:
        row = self.conn.execute("SELECT * FROM manifests WHERE job_id=? AND manifest_id=?",
                                (job_id, manifest_id)).fetchone()
        if row is None:
            raise errors.NotFoundError(f"manifest {manifest_id!r} not found for job {job_id!r}")
        return _row_to_dict(row)

    def list(self, job_id: str) -> list[dict]:
        self.jobs.get(job_id)
        rows = self.conn.execute("SELECT * FROM manifests WHERE job_id=? ORDER BY version DESC",
                                 (job_id,)).fetchall()
        return [_row_to_dict(r) for r in rows]

    def mark_validated(self, job_id: str, manifest_id: str) -> dict:
        m = self.get(job_id, manifest_id)
        self.conn.execute("UPDATE manifests SET validated=1 WHERE manifest_id=?",
                          (manifest_id,))
        record_event(self.conn, operation="manifest_validate", outcome="SUCCEEDED",
                     job_id=job_id, detail={"manifest_id": manifest_id,
                                            "version": m["version"]})
        return self.get(job_id, manifest_id)


class AssetsRepo:
    def __init__(self, conn: sqlite3.Connection, storage: StorageBackend):
        self.conn = conn
        self.storage = storage
        self.jobs = JobsRepo(conn)

    def register(self, *, asset_type: str, file_name: str, data: bytes,
                 job_id: str | None = None, mime_type: str | None = None,
                 source_type: str = "system_generated", provider_id: str | None = None,
                 provider_job_id: str | None = None, model_id: str | None = None,
                 generation_prompt: str | None = None, input_fingerprint: str | None = None,
                 character_version_id: str | None = None, scene_id: str | None = None,
                 script_version_id: str | None = None, duration_seconds: float | None = None,
                 width: int | None = None, height: int | None = None,
                 frame_rate: float | None = None, audio_sample_rate: int | None = None,
                 license_metadata: dict | None = None) -> dict:
        if asset_type not in ASSET_TYPES:
            raise errors.InvalidStateValueError(f"asset_type must be one of {sorted(ASSET_TYPES)}")
        if source_type not in SOURCE_TYPES:
            raise errors.InvalidStateValueError(f"source_type must be one of {sorted(SOURCE_TYPES)}")
        if job_id:
            self.jobs.get(job_id)
        asset_id = new_id("asset")
        path = self.storage.asset_path(job_id, asset_type, asset_id, file_name)
        info = self.storage.put_bytes(path, data)
        approval = _STATUS_FOR_SOURCE[source_type]
        lic = json.dumps(license_metadata, ensure_ascii=False) if license_metadata else None
        self.conn.execute(
            "INSERT INTO assets (asset_id, job_id, asset_type, storage_uri, file_name,"
            " mime_type, file_size, sha256, source_type, provider_id, provider_job_id,"
            " model_id, generation_prompt, input_fingerprint, character_version_id,"
            " scene_id, script_version_id, duration_seconds, width, height, frame_rate,"
            " audio_sample_rate, license_metadata, approval_status, created_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (asset_id, job_id, asset_type, info["storage_uri"], safe_file_name(file_name),
             mime_type, info["file_size"], info["sha256"], source_type, provider_id,
             provider_job_id, model_id, generation_prompt, input_fingerprint,
             character_version_id, scene_id, script_version_id, duration_seconds,
             width, height, frame_rate, audio_sample_rate, lic, approval, utc_now_iso()),
        )
        record_event(self.conn, operation="asset_register", outcome="SUCCEEDED",
                     job_id=job_id, asset_id=asset_id,
                     detail={"asset_type": asset_type, "sha256": info["sha256"],
                             "source_type": source_type, "approval_status": approval})
        return self.get(asset_id)

    def get(self, asset_id: str) -> dict:
        row = self.conn.execute("SELECT * FROM assets WHERE asset_id=?",
                                (asset_id,)).fetchone()
        if row is None:
            raise errors.NotFoundError(f"asset {asset_id!r} not found")
        return _row_to_dict(row)

    def list(self, job_id: str, asset_type: str | None = None) -> list[dict]:
        self.jobs.get(job_id)
        q = "SELECT * FROM assets WHERE job_id=?"
        params: list = [job_id]
        if asset_type:
            if asset_type not in ASSET_TYPES:
                raise errors.InvalidStateValueError(f"asset_type must be one of {sorted(ASSET_TYPES)}")
            q += " AND asset_type=?"
            params.append(asset_type)
        q += " ORDER BY created_at DESC"
        return [_row_to_dict(r) for r in self.conn.execute(q, params).fetchall()]

    def set_approval_status(self, asset_id: str, status: str, *,
                            license_metadata: dict | None = None) -> dict:
        asset = self.get(asset_id)
        if status not in APPROVAL_STATUSES:
            raise errors.InvalidStateValueError(
                f"approval_status must be one of {sorted(APPROVAL_STATUSES)}")
        current = asset["approval_status"]
        if status == current:
            raise errors.InvalidStateValueError(f"asset already in status {status!r}")
        if (current, status) not in APPROVAL_FLOW:
            raise errors.InvalidTransitionError(
                f"approval status {current} -> {status} is not an approved flow",
                asset_id=asset_id, from_status=current, to_status=status)
        if status == "VALIDATED" and asset["source_type"] in _LICENSE_REQUIRED_SOURCES:
            lic = license_metadata or asset.get("license_metadata")
            if not lic:
                raise errors.LicenseMetadataRequired(
                    f"asset {asset_id} (source {asset['source_type']}) requires license"
                    " metadata before VALIDATED (DATA_MODEL §9)")
            if license_metadata:
                self.conn.execute("UPDATE assets SET license_metadata=? WHERE asset_id=?",
                                  (json.dumps(license_metadata, ensure_ascii=False), asset_id))
        self.conn.execute("UPDATE assets SET approval_status=? WHERE asset_id=?",
                          (status, asset_id))
        record_event(self.conn, operation="asset_approval", outcome="SUCCEEDED",
                     job_id=asset.get("job_id"), asset_id=asset_id,
                     detail={"from_status": current, "to_status": status})
        return self.get(asset_id)

    def supersede(self, asset_id: str, *, data: bytes, file_name: str | None = None,
                  source_type: str = "system_generated", **metadata) -> dict:
        """Replacement = a NEW asset row; the old one is marked SUPERSEDED and
        linked via superseded_by. Originals are never overwritten."""
        old = self.get(asset_id)
        if old["superseded_by"]:
            raise errors.InvalidStateValueError(
                f"asset {asset_id} is already superseded by {old['superseded_by']}")
        kwargs = dict(
            asset_type=old["asset_type"], job_id=old["job_id"],
            file_name=file_name or old["file_name"], data=data,
            mime_type=old["mime_type"], source_type=source_type,
            provider_id=metadata.get("provider_id", old["provider_id"]),
            model_id=metadata.get("model_id", old["model_id"]),
            generation_prompt=metadata.get("generation_prompt", old["generation_prompt"]),
            scene_id=old["scene_id"], character_version_id=old["character_version_id"],
            license_metadata=metadata.get("license_metadata"),
        )
        kwargs = {k: v for k, v in kwargs.items() if v is not None}
        new = self.register(**kwargs)
        self.conn.execute(
            "UPDATE assets SET approval_status='SUPERSEDED', superseded_by=? WHERE asset_id=?",
            (new["asset_id"], asset_id))
        record_event(self.conn, operation="asset_supersede", outcome="SUCCEEDED",
                     job_id=old["job_id"], asset_id=asset_id,
                     detail={"superseded_by": new["asset_id"],
                             "new_sha256": new["sha256"]})
        return new

    def add_dependency(self, asset_id: str, *, depends_on_asset_id: str | None = None,
                       depends_on_kind: str = "ASSET", depends_on_ref: str | None = None,
                       component: str | None = None) -> dict:
        asset = self.get(asset_id)
        if depends_on_kind == "ASSET" and depends_on_asset_id:
            self.get(depends_on_asset_id)
        dep_id = new_id("dep")
        self.conn.execute(
            "INSERT INTO asset_dependencies (dependency_id, asset_id,"
            " depends_on_asset_id, depends_on_kind, depends_on_ref,"
            " input_fingerprint_component, created_at) VALUES (?,?,?,?,?,?,?)",
            (dep_id, asset_id, depends_on_asset_id, depends_on_kind, depends_on_ref,
             component, utc_now_iso()),
        )
        return {"dependency_id": dep_id, "asset_id": asset_id,
                "depends_on_asset_id": depends_on_asset_id,
                "depends_on_kind": depends_on_kind, "depends_on_ref": depends_on_ref}
