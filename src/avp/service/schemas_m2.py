"""Request models (pydantic v2) for the M2 content-intelligence API."""
from __future__ import annotations

from pydantic import BaseModel, Field


class IdeaCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1)
    intended_audience: str = Field(min_length=1, max_length=200)
    format: str = Field(min_length=1, description="production profile_id")
    language: str = Field(min_length=1, max_length=30)
    target_duration_seconds: float | None = Field(default=None, gt=0)
    creative_direction: str | None = None


class IdeaJobCreate(BaseModel):
    channel_id: str = "chan_default"
    budget_cap_minor: int | None = Field(default=None, ge=0)
    budget_currency: str = "USD"


class ScriptGenerate(BaseModel):
    provider_id: str = "mock_text"
    change_note: str | None = None


class ScriptManualEdit(BaseModel):
    content: dict
    change_note: str = Field(min_length=1)


class ScriptApprove(BaseModel):
    script_id: str | None = None  # default: latest version


class ProfileVersionCreate(BaseModel):
    definition: dict


class ReferenceCreate(BaseModel):
    reference_kind: str
    scene_id: str | None = None
    shot_id: str | None = None
    asset_id: str | None = None
    character_id: str | None = None
    character_version_id: str | None = None
    label: str | None = None
    description: str | None = None


class RouteAssign(BaseModel):
    route_id: str
    provider_id: str | None = None
    operation: str | None = None
    procedural_spec: str | None = None


class ContentPipelineRun(BaseModel):
    resume: bool = False
