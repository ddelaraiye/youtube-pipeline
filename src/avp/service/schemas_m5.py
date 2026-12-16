"""Request models (pydantic v2) for the P3 QA / editorial / approval API."""
from __future__ import annotations

from pydantic import BaseModel, Field


class QAReportRun(BaseModel):
    render_id: str
    policy_id: str | None = None
    policy_version: int | None = None
    # M0 v2.2 per-scene AI-content disclosure declarations; the engine applies
    # the content-conditional rule, it never detects AI content itself.
    disclosure_declarations: list[dict] | None = Field(
        default=None,
        description="[{'scene_id': ..., 'content_class': "
                    "REALISTIC_SYNTHETIC|CLEARLY_UNREALISTIC_OR_STYLISED|"
                    "AI_MUSIC_MAIN_FOCUS|NO_AI_CONTENT|UNASSESSED, "
                    "'disclosure_intended': bool, 'note': str}]")


class FindingResolution(BaseModel):
    to_status: str = Field(description="ACKNOWLEDGED | RESOLVED | WAIVED")
    note: str | None = None


class ReviewCreate(BaseModel):
    render_id: str
    reviewer: str = "studio-operator"
    decision: str | None = Field(
        default=None,
        description="APPROVE | REQUEST_REVISION | null (observation only)")
    notes: str | None = None
    observations: dict | None = None
    qa_report_id: str | None = None
    revision_title: str | None = None
    revision_description: str | None = None


class RevisionCreate(BaseModel):
    title: str
    description: str
    source_render_id: str | None = None
    origin: str = "OPERATOR"
    origin_id: str | None = None
    finding_ids: list[str] | None = None


class RevisionStart(BaseModel):
    target_scope: str = Field(description="ASSET_PRODUCTION | RENDERING")


class RevisionLink(BaseModel):
    new_asset_ids: list[str] | None = None
    new_manifest_id: str | None = None
    new_timeline_id: str | None = None


class RevisionComplete(BaseModel):
    render_id: str


class RevisionCancel(BaseModel):
    reason: str


class ApprovalCreate(BaseModel):
    render_id: str
    approver: str = "studio-operator"
    note: str | None = None
    review_observations: dict | None = None
