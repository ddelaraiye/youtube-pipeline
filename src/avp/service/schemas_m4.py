"""Request models (pydantic v2) for the M4 media-engineering API."""
from __future__ import annotations

from pydantic import BaseModel, Field


class AudioTrackSpec(BaseModel):
    kind: str = Field(description="NARRATION|DIALOGUE|MUSIC|AMBIENCE|SFX|NATIVE")
    asset_id: str
    start_seconds: float = Field(default=0.0, ge=0)
    duration_seconds: float | None = Field(default=None, gt=0,
                                           description="default: full asset")
    volume_db: float | None = Field(default=None, ge=-60, le=12)
    fade_in_seconds: float = Field(default=0.0, ge=0)
    fade_out_seconds: float = Field(default=0.0, ge=0)
    label: str | None = None


class TimelineBuild(BaseModel):
    audio_tracks: list[AudioTrackSpec] = []
    subtitle_id: str | None = None
    subtitle_burn_in: bool = True
    output_overrides: dict | None = None
    make_current: bool = True


class RenderRequest(BaseModel):
    timeline_id: str | None = None
    settings: dict | None = None


class SubtitleRegister(BaseModel):
    document: str | None = None
    cues: list[dict] | None = None
    fmt: str = "srt"
    timing_source: str
    language: str | None = None
    file_name: str | None = None


class PreviewRequest(BaseModel):
    kind: str = "PREVIEW_VIDEO"
    scale: int = Field(default=320, ge=80, le=960)


class InvalidationRequest(BaseModel):
    timeline_id: str | None = None          # new timeline (default latest)
    previous_timeline_id: str | None = None  # default: version right before it
