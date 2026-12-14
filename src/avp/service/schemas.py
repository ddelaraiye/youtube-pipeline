"""Request models (pydantic v2) for the M1 service API."""
from __future__ import annotations

from pydantic import BaseModel, Field


class JobCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    idea_text: str | None = None
    channel_id: str = "chan_default"
    profile_id: str = "prof_action_cinematic"
    profile_version: int | None = None
    budget_cap_minor: int | None = Field(default=None, ge=0)
    budget_currency: str = "USD"


class TransitionCreate(BaseModel):
    to_state: str
    actor: str = "system"
    reason: str | None = None


class FailureCreate(BaseModel):
    error_class: str
    detail: str = Field(min_length=1)
    actor: str = "system"
    operation: str | None = None


class CheckpointCreate(BaseModel):
    stage: str
    manifest_version: int | None = None
    payload_uri: str | None = None


class ManifestCreate(BaseModel):
    content: dict | str


class ApprovalUpdate(BaseModel):
    approval_status: str
    license_metadata: dict | None = None


class DependencyCreate(BaseModel):
    depends_on_asset_id: str | None = None
    depends_on_kind: str = "ASSET"
    depends_on_ref: str | None = None
    component: str | None = None


class AllowanceWindowCreate(BaseModel):
    provider_id: str = Field(min_length=1)
    allowance_class: str
    window_type: str
    units_granted: float = Field(gt=0)
    units_type: str


class ConsumeRequest(BaseModel):
    provider_id: str = Field(min_length=1)
    units: float = Field(ge=0)
    job_id: str | None = None
    operation: str = "manual_consume"
    model_id: str | None = None


class OperationRun(BaseModel):
    job_id: str
    stage: str
    operation: str
    target_id: str | None = None
    attempt_intent: int = 1
    payload: dict = {}


class ProviderExecute(BaseModel):
    operation: str
    payload: dict = {}
    job_id: str | None = None
