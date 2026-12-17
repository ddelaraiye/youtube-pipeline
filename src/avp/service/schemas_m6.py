"""Request models (pydantic v2) for the P4 distribution API."""
from __future__ import annotations

from pydantic import BaseModel, Field


class DistributionMetadata(BaseModel):
    """Platform-neutral metadata for one intended publication. The platform
    adapter validates the fields it owns (YouTube limits enforced there)."""
    title: str = Field(min_length=1, max_length=200)
    description: str = ""
    tags: list[str] = []
    category_id: str | None = "22"
    privacy_status: str = "private"
    publish_at: str | None = None
    self_declared_made_for_kids: bool | None = None
    language: str | None = None
    thumbnail_asset_id: str | None = None


class DistributionPrepare(BaseModel):
    render_id: str
    platform: str = "youtube"
    metadata: DistributionMetadata
    account_id: str | None = None


class DistributionMetadataUpdate(BaseModel):
    metadata: DistributionMetadata


class OperatorAction(BaseModel):
    actor: str = "studio-operator"


class DistributionConfirm(BaseModel):
    actor: str = "studio-operator"


class DistributionCancel(BaseModel):
    reason: str
    actor: str = "studio-operator"


class ManualPublication(BaseModel):
    video_url: str
    video_id: str | None = None
    note: str | None = None
    actor: str = "studio-operator"


class OAuthComplete(BaseModel):
    code: str
    state: str | None = None
    label: str = "primary"
    actor: str = "studio-operator"


class OAuthDisconnect(BaseModel):
    actor: str = "studio-operator"
