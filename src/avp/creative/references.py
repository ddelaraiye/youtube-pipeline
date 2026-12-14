"""Reference Asset Management (M3 directive §3) on the M1 asset registry.

Every reference IS a registered M1 asset (checksum, source, license metadata,
supersession, storage) - references are never untracked files, and there is
no second asset store. The `reference_assets` table adds reference semantics:

  reference_category  CHARACTER_REFERENCE | CHARACTER_TURNAROUND |
                      EXPRESSION_REFERENCE | CLOTHING_REFERENCE |
                      ENVIRONMENT_REFERENCE | LOCATION_REFERENCE |
                      VISUAL_STYLE_REFERENCE | VOICE_SAMPLE | OTHER
  association         character_id / character_version_id OR environment_label
  version             per (category, association) - replacements are NEW rows
  rights              via creative.rights (default UNVERIFIED)

Approval flows through the existing M1 asset approval state machine
(IMPORTED assets still require license metadata before VALIDATED -
DATA_MODEL §9 unchanged). Superseded references and their originals are
preserved (never overwritten, never deleted).
"""
from __future__ import annotations

import json
import sqlite3

from avp import errors
from avp.creative.rights import effective_status
from avp.db import utc_now_iso
from avp.events import record_event
from avp.ids import new_id
from avp.logging_setup import get_logger, log
from avp.repos import AssetsRepo
from avp.storage import StorageBackend

log_ = get_logger("avp.creative.references")

REFERENCE_CATEGORIES = {
    "CHARACTER_REFERENCE", "CHARACTER_TURNAROUND", "EXPRESSION_REFERENCE",
    "CLOTHING_REFERENCE", "ENVIRONMENT_REFERENCE", "LOCATION_REFERENCE",
    "VISUAL_STYLE_REFERENCE", "VOICE_SAMPLE", "OTHER",
}
CHARACTER_SCOPED = {"CHARACTER_REFERENCE", "CHARACTER_TURNAROUND",
                    "EXPRESSION_REFERENCE", "CLOTHING_REFERENCE",
                    "VOICE_SAMPLE"}
ENVIRONMENT_SCOPED = {"ENVIRONMENT_REFERENCE", "LOCATION_REFERENCE",
                      "VISUAL_STYLE_REFERENCE"}
DEFAULT_ASSET_TYPE_FOR_CATEGORY = {
    "CHARACTER_REFERENCE": "REFERENCE_IMAGE",
    "CHARACTER_TURNAROUND": "REFERENCE_IMAGE",
    "EXPRESSION_REFERENCE": "REFERENCE_IMAGE",
    "CLOTHING_REFERENCE": "REFERENCE_IMAGE",
    "ENVIRONMENT_REFERENCE": "REFERENCE_IMAGE",
    "LOCATION_REFERENCE": "REFERENCE_IMAGE",
    "VISUAL_STYLE_REFERENCE": "REFERENCE_IMAGE",
    "VOICE_SAMPLE": "AUDIO",
    "OTHER": "OTHER",
}


class ReferenceManager:
    def __init__(self, conn: sqlite3.Connection, storage: StorageBackend):
        self.conn = conn
        self.storage = storage
        self.assets = AssetsRepo(conn, storage)

    # -- registration ----------------------------------------------------------
    def register(self, *, data: bytes, file_name: str,
                 reference_category: str, character_id: str | None = None,
                 character_version_id: str | None = None,
                 environment_label: str | None = None,
                 asset_type: str | None = None,
                 mime_type: str | None = None,
                 job_id: str | None = None,
                 source_type: str = "external_import",
                 license_metadata: dict | None = None,
                 description: str | None = None) -> dict:
        if reference_category not in REFERENCE_CATEGORIES:
            raise errors.InvalidStateValueError(
                f"reference_category must be one of {sorted(REFERENCE_CATEGORIES)}")
        if character_id:
            row = self.conn.execute("SELECT 1 FROM characters WHERE character_id=?",
                                    (character_id,)).fetchone()
            if row is None:
                raise errors.NotFoundError(
                    f"character {character_id!r} not found")
        if character_version_id:
            row = self.conn.execute(
                "SELECT 1 FROM character_versions WHERE character_version_id=?",
                (character_version_id,)).fetchone()
            if row is None:
                raise errors.NotFoundError(
                    f"character version {character_version_id!r} not found")
        if reference_category in CHARACTER_SCOPED and not character_id:
            raise errors.InvalidStateValueError(
                f"reference_category {reference_category} requires a"
                " character association (character_id)")
        if reference_category in ENVIRONMENT_SCOPED and not (
                environment_label or "").strip():
            raise errors.InvalidStateValueError(
                f"reference_category {reference_category} requires an"
                " environment association (environment_label)")
        if not character_id and not (environment_label or "").strip():
            raise errors.InvalidStateValueError(
                "a reference requires a character or an environment"
                " association")
        resolved_type = asset_type or DEFAULT_ASSET_TYPE_FOR_CATEGORY[reference_category]

        asset = self.assets.register(
            asset_type=resolved_type, file_name=file_name, data=data,
            job_id=job_id, mime_type=mime_type, source_type=source_type,
            license_metadata=license_metadata,
            character_version_id=character_version_id)

        scope_col = "character_id" if character_id else "environment_label"
        scope_val = character_id or environment_label.strip()
        row = self.conn.execute(
            f"SELECT COALESCE(MAX(version),0)+1 AS v FROM reference_assets"
            f" WHERE reference_category=? AND {scope_col}=?",
            (reference_category, scope_val)).fetchone()
        version = row["v"]
        ref_id = new_id("refa")
        self.conn.execute(
            "INSERT INTO reference_assets (reference_id, asset_id,"
            " reference_category, character_id, character_version_id,"
            " environment_label, version, created_at)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (ref_id, asset["asset_id"], reference_category, character_id,
             character_version_id,
             environment_label.strip() if environment_label else None,
             version, utc_now_iso()))
        record_event(self.conn, operation="reference_register",
                     outcome="SUCCEEDED", job_id=job_id,
                     asset_id=asset["asset_id"],
                     detail={"reference_id": ref_id,
                             "reference_category": reference_category,
                             "character_id": character_id,
                             "environment_label": environment_label,
                             "version": version,
                             "asset_id": asset["asset_id"],
                             "sha256": asset["sha256"],
                             "source_type": source_type})
        log(log_, 20, "reference registered", reference_id=ref_id,
            category=reference_category, version=version)
        return self.get(ref_id)

    # -- retrieval ---------------------------------------------------------------
    def get(self, reference_id: str) -> dict:
        row = self.conn.execute(
            "SELECT ra.*, a.sha256, a.file_name, a.mime_type, a.file_size,"
            " a.source_type, a.provider_id, a.model_id, a.storage_uri,"
            " a.approval_status AS asset_approval_status, a.superseded_by"
            " AS asset_superseded_by, a.license_metadata, a.created_at AS"
            " asset_created_at, a.job_id AS asset_job_id"
            " FROM reference_assets ra JOIN assets a ON a.asset_id=ra.asset_id"
            " WHERE ra.reference_id=?", (reference_id,)).fetchone()
        if row is None:
            raise errors.NotFoundError(
                f"reference {reference_id!r} not found")
        d = dict(row)
        if d.get("license_metadata") and isinstance(d["license_metadata"], str):
            try:
                d["license_metadata"] = json.loads(d["license_metadata"])
            except (json.JSONDecodeError, TypeError):
                pass
        d["rights"] = effective_status(self.conn, "REFERENCE", reference_id)
        return d

    def list(self, *, reference_category: str | None = None,
             character_id: str | None = None,
             character_version_id: str | None = None,
             environment_label: str | None = None,
             include_superseded: bool = False,
             job_id: str | None = None) -> list[dict]:
        q = ("SELECT ra.*, a.sha256, a.file_name, a.source_type,"
             " a.approval_status AS asset_approval_status, a.superseded_by"
             " AS asset_superseded_by, a.job_id AS asset_job_id"
             " FROM reference_assets ra JOIN assets a ON a.asset_id=ra.asset_id")
        clauses, params = [], []
        if reference_category:
            if reference_category not in REFERENCE_CATEGORIES:
                raise errors.InvalidStateValueError(
                    f"reference_category must be one of {sorted(REFERENCE_CATEGORIES)}")
            clauses.append("ra.reference_category=?")
            params.append(reference_category)
        if character_id:
            clauses.append("ra.character_id=?")
            params.append(character_id)
        if character_version_id:
            clauses.append("ra.character_version_id=?")
            params.append(character_version_id)
        if environment_label:
            clauses.append("ra.environment_label=?")
            params.append(environment_label)
        if job_id:
            clauses.append("a.job_id=?")
            params.append(job_id)
        if not include_superseded:
            clauses.append("ra.superseded_by IS NULL")
        if clauses:
            q += " WHERE " + " AND ".join(clauses)
        q += " ORDER BY ra.created_at"
        out = []
        for r in self.conn.execute(q, params).fetchall():
            d = dict(r)
            d["rights"] = effective_status(self.conn, "REFERENCE",
                                           d["reference_id"])["rights_status"]
            out.append(d)
        return out

    # -- approval (through the M1 asset approval flow) ---------------------------
    def set_approval(self, reference_id: str, status: str, *,
                     license_metadata: dict | None = None) -> dict:
        ref = self.get(reference_id)
        if ref["asset_superseded_by"]:
            raise errors.InvalidStateValueError(
                f"reference {reference_id} is superseded;"
                " approve the surviving version instead")
        self.assets.set_approval_status(ref["asset_id"], status,
                                        license_metadata=license_metadata)
        record_event(self.conn, operation="reference_approval",
                     outcome="SUCCEEDED", asset_id=ref["asset_id"],
                     detail={"reference_id": reference_id, "to_status": status})
        return self.get(reference_id)

    # -- supersession (originals preserved, version increments) -------------------
    def supersede(self, reference_id: str, *, data: bytes,
                  file_name: str | None = None,
                  source_type: str = "external_import",
                  license_metadata: dict | None = None) -> dict:
        old = self.get(reference_id)
        if old["superseded_by"]:
            raise errors.InvalidStateValueError(
                f"reference {reference_id} is already superseded by"
                f" {old['superseded_by']}")
        new_asset = self.assets.supersede(
            old["asset_id"], data=data,
            file_name=file_name or old["file_name"],
            source_type=source_type, license_metadata=license_metadata)
        row = self.conn.execute(
            "SELECT COALESCE(MAX(version),0)+1 AS v FROM reference_assets"
            " WHERE reference_category=? AND COALESCE(character_id,'')=?"
            " AND COALESCE(environment_label,'')=?",
            (old["reference_category"], old["character_id"] or "",
             old["environment_label"] or "")).fetchone()
        new_ref_id = new_id("refa")
        self.conn.execute(
            "INSERT INTO reference_assets (reference_id, asset_id,"
            " reference_category, character_id, character_version_id,"
            " environment_label, version, created_at)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (new_ref_id, new_asset["asset_id"], old["reference_category"],
             old["character_id"], old["character_version_id"],
             old["environment_label"], row["v"], utc_now_iso()))
        self.conn.execute(
            "UPDATE reference_assets SET superseded_by=? WHERE reference_id=?",
            (new_ref_id, reference_id))
        # a character version that snapshotted the old reference keeps its
        # history; new versions must snapshot the surviving reference
        record_event(self.conn, operation="reference_supersede",
                     outcome="SUCCEEDED", asset_id=new_asset["asset_id"],
                     detail={"reference_id": reference_id,
                             "superseded_by": new_ref_id,
                             "new_version": row["v"],
                             "new_sha256": new_asset["sha256"]})
        log(log_, 20, "reference superseded", reference_id=reference_id,
            by=new_ref_id)
        return self.get(new_ref_id)

    def asset_dependency_rows(self, reference_id: str) -> list[dict]:
        ref = self.get(reference_id)
        return [{"kind": "ASSET", "ref": ref["asset_id"],
                 "sha256": ref["sha256"]}]
