"""Request models (pydantic v2) for the M3 creative-production API."""
from __future__ import annotations

from pydantic import BaseModel, Field


class CharacterCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1)
    narrative_role: str | None = None
    personality: str | None = None
    backstory: str | None = None
    ownership: dict | None = None


class CharacterVersionCreate(BaseModel):
    visual_identity: dict | None = None
    voice_identity: dict | None = None
    voice_profile_id: str | None = None
    continuity_rules: list | None = None
    approved_reference_ids: list[str] | None = None
    change_note: str | None = None


class CharacterRevision(BaseModel):
    change_note: str = Field(min_length=1)
    visual_identity: dict | None = None
    voice_identity: dict | None = None
    voice_profile_id: str | None = None
    continuity_rules: list | None = None
    approved_reference_ids: list[str] | None = None


class CharacterVersionStatus(BaseModel):
    status: str
    reason: str | None = None


class CharacterAssociation(BaseModel):
    job_id: str
    scene_id: str | None = None
    shot_id: str | None = None
    role_in_scene: str | None = None


class VoiceProfileCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    intended_role: str = Field(min_length=1)
    language: str = Field(min_length=1, max_length=30)
    accent_description: str | None = None
    voice_characteristics: str | None = None
    delivery_instructions: str | None = None
    speaking_pace: str | None = None
    emotional_range: str | None = None
    provider_preference: str | None = None
    provider_config: dict | None = None
    rights_consent: dict | None = None


class ApprovalUpdate(BaseModel):
    status: str
    license_metadata: dict | None = None


class GenerationRequestCreate(BaseModel):
    provider_id: str
    operation: str
    prompt: str | None = None
    parameters: dict | None = None
    scene_id: str | None = None
    shot_id: str | None = None
    character_version_ids: list[str] | None = None
    reference_asset_ids: list[str] | None = None
    voice_profile_id: str | None = None
    manifest_id: str | None = None
    manifest_version: int | None = None
    route_id: str | None = None


class GenerationCancel(BaseModel):
    reason: str | None = None


class RightsAssert(BaseModel):
    subject_type: str
    subject_id: str
    rights_status: str
    evidence: dict | None = None
    conditions: str | None = None
    evaluator: str = "owner"
    notes: str | None = None
