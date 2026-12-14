"""Rights status taxonomy + evidence ledger (M3 directive §7).

Taxonomy (directive §7, exactly four values):
    CLEARED | CONDITIONALLY_CLEARED | UNVERIFIED | PROHIBITED

Rules enforced here:
- rights are tracked per SUBJECT (asset, reference, character, character
  version, voice profile, provider, model) - never inferred from the
  provider's availability; a connected mock lane does NOT make its outputs
  commercially cleared;
- asserting CLEARED requires supporting rights evidence: a non-empty
  evidence payload containing at least one of source attribution, license
  reference, consent record or explicit evidence references (directive §7:
  "Do not mark assets as CLEARED without supporting rights evidence");
- CONDITIONALLY_CLEARED requires the conditions to be stated;
- PROHIBITED subjects block generation requests (creative/generation.py);
- records are append-only evaluations: the NEWEST row per subject is the
  effective status; history is preserved for audit.
"""
from __future__ import annotations

import json
import sqlite3

from avp import errors
from avp.db import utc_now_iso
from avp.events import record_event
from avp.ids import new_id
from avp.logging_setup import get_logger, log

log_ = get_logger("avp.creative.rights")

RIGHTS_STATUSES = {"CLEARED", "CONDITIONALLY_CLEARED", "UNVERIFIED", "PROHIBITED"}
RIGHTS_SUBJECT_TYPES = {"ASSET", "REFERENCE", "CHARACTER", "CHARACTER_VERSION",
                        "VOICE_PROFILE", "PROVIDER", "MODEL"}
# evidence keys accepted as "supporting rights evidence" for CLEARED
_EVIDENCE_KEYS = ("source_attribution", "license_ref", "consent_record",
                  "evidence_refs")


def effective_status(conn: sqlite3.Connection, subject_type: str,
                     subject_id: str) -> dict:
    """Effective rights status for a subject: the newest record's status,
    UNVERIFIED when no evaluation exists (never assume cleared)."""
    row = conn.execute(
        "SELECT * FROM rights_records WHERE subject_type=? AND subject_id=?"
        " ORDER BY created_at DESC, rowid DESC LIMIT 1",
        (subject_type, subject_id)).fetchone()
    if row is None:
        return {"subject_type": subject_type, "subject_id": subject_id,
                "rights_status": "UNVERIFIED", "rights_record_id": None,
                "evidence": None}
    d = dict(row)
    if d.get("evidence_json"):
        d["evidence_json"] = json.loads(d["evidence_json"])
    return {"subject_type": subject_type, "subject_id": subject_id,
            "rights_status": d["rights_status"],
            "rights_record_id": d["rights_id"], "evidence": d["evidence_json"],
            "conditions": d.get("conditions"), "evaluator": d["evaluator"]}


class RightsRepo:
    """Append-only rights evaluations over subjects."""

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def assert_status(self, *, subject_type: str, subject_id: str,
                      rights_status: str, evidence: dict | None = None,
                      conditions: str | None = None,
                      evaluator: str = "owner",
                      notes: str | None = None,
                      job_id: str | None = None) -> dict:
        if subject_type not in RIGHTS_SUBJECT_TYPES:
            raise errors.InvalidStateValueError(
                f"subject_type must be one of {sorted(RIGHTS_SUBJECT_TYPES)}")
        if rights_status not in RIGHTS_STATUSES:
            raise errors.InvalidStateValueError(
                f"rights_status must be one of {sorted(RIGHTS_STATUSES)}")
        if not subject_id:
            raise errors.InvalidStateValueError("subject_id is required")

        if rights_status == "CLEARED":
            # directive §7: no CLEARED without supporting rights evidence
            ev = {k: v for k, v in (evidence or {}).items()
                  if k in _EVIDENCE_KEYS and v}
            if not ev:
                raise errors.RightsEvidenceRequired(
                    f"rights_status=CLEARED for {subject_type} {subject_id}"
                    " requires evidence with at least one of"
                    f" {list(_EVIDENCE_KEYS)}")
            evidence = ev
        if rights_status == "CONDITIONALLY_CLEARED" and not (
                conditions or "").strip():
            raise errors.InvalidStateValueError(
                "CONDITIONALLY_CLEARED requires the conditions to be stated")
        if rights_status == "PROHIBITED" and not (notes or "").strip():
            raise errors.InvalidStateValueError(
                "PROHIBITED requires a note explaining why (audit trail)")

        rights_id = new_id("rights")
        self.conn.execute(
            "INSERT INTO rights_records (rights_id, subject_type, subject_id,"
            " rights_status, evidence_json, conditions, evaluator, notes,"
            " created_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (rights_id, subject_type, subject_id, rights_status,
             json.dumps(evidence, ensure_ascii=False) if evidence else None,
             conditions, evaluator, notes, utc_now_iso()))
        record_event(self.conn, operation="rights_assert", outcome="SUCCEEDED",
                     job_id=job_id,
                     detail={"rights_id": rights_id,
                             "subject_type": subject_type,
                             "subject_id": subject_id,
                             "rights_status": rights_status,
                             "evaluator": evaluator})
        log(log_, 20, "rights asserted", subject_type=subject_type,
            subject_id=subject_id, status=rights_status)
        return self.get(rights_id)

    def get(self, rights_id: str) -> dict:
        row = self.conn.execute("SELECT * FROM rights_records WHERE rights_id=?",
                                (rights_id,)).fetchone()
        if row is None:
            raise errors.NotFoundError(f"rights record {rights_id!r} not found")
        d = dict(row)
        if d.get("evidence_json"):
            d["evidence_json"] = json.loads(d["evidence_json"])
        return d

    def list(self, subject_type: str | None = None,
             subject_id: str | None = None, limit: int = 100) -> list[dict]:
        q = "SELECT * FROM rights_records"
        params: list = []
        clauses = []
        if subject_type:
            if subject_type not in RIGHTS_SUBJECT_TYPES:
                raise errors.InvalidStateValueError(
                    f"subject_type must be one of {sorted(RIGHTS_SUBJECT_TYPES)}")
            clauses.append("subject_type=?")
            params.append(subject_type)
        if subject_id:
            clauses.append("subject_id=?")
            params.append(subject_id)
        if clauses:
            q += " WHERE " + " AND ".join(clauses)
        q += " ORDER BY created_at DESC, rowid DESC LIMIT ?"
        params.append(limit)
        out = []
        for r in self.conn.execute(q, params).fetchall():
            d = dict(r)
            if d.get("evidence_json"):
                d["evidence_json"] = json.loads(d["evidence_json"])
            out.append(d)
        return out

    def status_for(self, subject_type: str, subject_id: str) -> dict:
        return effective_status(self.conn, subject_type, subject_id)

    def aggregate(self, subjects: list[tuple[str, str]]) -> dict:
        """Aggregate rights over a set of subjects: PROHIBITED dominates,
        then UNVERIFIED, then CONDITIONALLY_CLEARED, then CLEARED."""
        statuses = [self.status_for(t, sid)["rights_status"]
                    for t, sid in subjects]
        if "PROHIBITED" in statuses:
            return {"rights_status": "PROHIBITED", "subjects": subjects}
        if "UNVERIFIED" in statuses:
            return {"rights_status": "UNVERIFIED", "subjects": subjects}
        if "CONDITIONALLY_CLEARED" in statuses:
            return {"rights_status": "CONDITIONALLY_CLEARED", "subjects": subjects}
        return {"rights_status": "CLEARED", "subjects": subjects}
