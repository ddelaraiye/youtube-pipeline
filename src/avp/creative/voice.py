"""Voice Profile Registry (M3 directive §4).

Reusable voice identities kept INDEPENDENT of any particular voice provider:
`provider_preference` and `provider_config_json` are DATA on the profile
(what the owner would prefer to use once a lane is authorized) - they never
create a connection, and constructing a provider adapter for a declared-but-
unconnected lane still raises ProviderNotConnected exactly as in M1/M2.

Supports both narration voices and character voices (intended_role). Voice
cloning of a real person requires documented consent: rights_consent_json
carries the consent metadata, and generation requests refuse voices whose
cloned=true consent metadata lacks a consent_record (directive §4: "Do not
clone a real person's voice without appropriate authorization and
documented consent").
"""
from __future__ import annotations

import json
import sqlite3

from avp import errors
from avp.db import utc_now_iso
from avp.events import record_event
from avp.ids import new_id
from avp.logging_setup import get_logger, log

log_ = get_logger("avp.creative.voice")

VOICE_ROLES = {"NARRATION", "CHARACTER"}
VOICE_STATUSES = {"ACTIVE", "ARCHIVED"}


class VoiceProfileRegistry:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def create(self, *, name: str, intended_role: str, language: str,
               accent_description: str | None = None,
               voice_characteristics: str | None = None,
               delivery_instructions: str | None = None,
               speaking_pace: str | None = None,
               emotional_range: str | None = None,
               provider_preference: str | None = None,
               provider_config: dict | None = None,
               rights_consent: dict | None = None) -> dict:
        missing = [f for f, v in (("name", name), ("intended_role", intended_role),
                                  ("language", language))
                   if not v or not str(v).strip()]
        if missing:
            raise errors.InvalidStateValueError(
                f"voice profile is missing required fields: {missing}",
                missing=missing)
        if intended_role not in VOICE_ROLES:
            raise errors.InvalidStateValueError(
                f"intended_role must be one of {sorted(VOICE_ROLES)}")
        # cloning-consent guard (directive §4)
        consent = rights_consent or {}
        if consent.get("cloned") and not (consent.get("consent_record") or "").strip():
            raise errors.InvalidStateValueError(
                "a cloned voice profile requires rights_consent.consent_record"
                " naming the documented authorization (directive §4)")
        vp_id = new_id("voice")
        now = utc_now_iso()
        self.conn.execute(
            "INSERT INTO voice_profiles (voice_profile_id, name, intended_role,"
            " language, accent_description, voice_characteristics,"
            " delivery_instructions, speaking_pace, emotional_range,"
            " provider_preference, provider_config_json, rights_consent_json,"
            " status, created_at, updated_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (vp_id, name.strip(), intended_role, language.strip(),
             accent_description, voice_characteristics, delivery_instructions,
             speaking_pace, emotional_range, provider_preference,
             json.dumps(provider_config, ensure_ascii=False) if provider_config else None,
             json.dumps(consent, ensure_ascii=False) if consent else None,
             "ACTIVE", now, now))
        record_event(self.conn, operation="voice_profile_create",
                     outcome="SUCCEEDED",
                     detail={"voice_profile_id": vp_id,
                             "intended_role": intended_role,
                             "language": language,
                             "cloned": bool(consent.get("cloned"))})
        log(log_, 20, "voice profile created", voice_profile_id=vp_id,
            role=intended_role)
        return self.get(vp_id)

    def get(self, voice_profile_id: str) -> dict:
        row = self.conn.execute(
            "SELECT * FROM voice_profiles WHERE voice_profile_id=?",
            (voice_profile_id,)).fetchone()
        if row is None:
            raise errors.NotFoundError(
                f"voice profile {voice_profile_id!r} not found")
        return self._dict(row)

    def list(self, intended_role: str | None = None,
             status: str = "ACTIVE") -> list[dict]:
        if status and status not in VOICE_STATUSES:
            raise errors.InvalidStateValueError(
                f"voice profile status must be one of {sorted(VOICE_STATUSES)}")
        q = "SELECT * FROM voice_profiles"
        params: list = []
        clauses = []
        if intended_role:
            if intended_role not in VOICE_ROLES:
                raise errors.InvalidStateValueError(
                    f"intended_role must be one of {sorted(VOICE_ROLES)}")
            clauses.append("intended_role=?")
            params.append(intended_role)
        if status:
            clauses.append("status=?")
            params.append(status)
        if clauses:
            q += " WHERE " + " AND ".join(clauses)
        q += " ORDER BY created_at DESC"
        return [self._dict(r) for r in self.conn.execute(q, params).fetchall()]

    def archive(self, voice_profile_id: str) -> dict:
        vp = self.get(voice_profile_id)
        self.conn.execute(
            "UPDATE voice_profiles SET status='ARCHIVED', updated_at=?"
            " WHERE voice_profile_id=?", (utc_now_iso(), voice_profile_id))
        record_event(self.conn, operation="voice_profile_archive",
                     outcome="SUCCEEDED",
                     detail={"voice_profile_id": vp["voice_profile_id"]})
        return self.get(voice_profile_id)

    @staticmethod
    def _dict(row) -> dict:
        d = dict(row)
        for key in ("provider_config_json", "rights_consent_json"):
            if d.get(key) and isinstance(d[key], str):
                try:
                    d[key.rstrip("_json")] = json.loads(d[key])
                except (json.JSONDecodeError, TypeError):
                    pass
        return d
