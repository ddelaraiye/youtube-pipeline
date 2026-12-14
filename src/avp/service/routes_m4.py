"""M4 Media Engineering & Rendering API.

Contract conventions unchanged from M1-M3 (same error envelope, same
dependencies, SQLite authority, no live providers - FFmpeg is the only
external binary). Media processing stays separate from creative generation:
rendering consumes REGISTERED assets and validated manifests only.
"""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse

from avp import errors
from avp.media.audio import AudioPlan, AudioTrack
from avp.media.invalidation import classify_invalidation
from avp.media.inspection import MediaTools, inspect_media, validate_media
from avp.media.registry import RenderRegistry, TimelineRegistry
from avp.media.subtitles import SubtitleTrackRegistry, build_subtitle_document, \
    cues_from_measured_audio, verify_timing_source
from avp.repos import AssetsRepo
from avp.service.routes import get_conn, get_settings, get_storage
from avp.service.schemas_m4 import (
    InvalidationRequest, PreviewRequest, RenderRequest, SubtitleRegister,
    TimelineBuild,
)
from avp.storage import StorageBackend

router = APIRouter()


def _assets(conn=Depends(get_conn), storage=Depends(get_storage)) -> AssetsRepo:
    return AssetsRepo(conn, storage)


def _timelines(conn=Depends(get_conn), storage=Depends(get_storage)) \
        -> TimelineRegistry:
    return TimelineRegistry(conn, storage)


def _renders(conn=Depends(get_conn), storage=Depends(get_storage),
             settings=Depends(get_settings)) -> RenderRegistry:
    return RenderRegistry(conn, storage, settings)


def _subtitles(conn=Depends(get_conn), storage=Depends(get_storage)) \
        -> SubtitleTrackRegistry:
    return SubtitleTrackRegistry(conn, storage)


# -- system ------------------------------------------------------------------
@router.get("/system/media-tools")
def media_tools():
    """Tool availability report (directive §12)."""
    return MediaTools.versions()


# -- inspection ---------------------------------------------------------------
@router.get("/media/assets/{asset_id}/inspect")
def inspect_asset(asset_id: str, storage=Depends(get_storage),
                  assets=Depends(_assets)):
    asset = assets.get(asset_id)
    path = storage.local_path(asset["storage_uri"])
    return inspect_media(path, object_id=asset_id)


@router.post("/media/assets/{asset_id}/validate")
def validate_asset(asset_id: str, storage=Depends(get_storage),
                   assets=Depends(_assets)):
    asset = assets.get(asset_id)
    path = storage.local_path(asset["storage_uri"])
    errs = validate_media(path, asset=asset)
    return {"asset_id": asset_id, "valid": not errs,
            "errors": errs,
            "verdict": "VALID" if not errs else "INVALID"}


# -- subtitles ----------------------------------------------------------------
@router.post("/jobs/{job_id}/subtitles", status_code=201)
def register_subtitles(job_id: str, body: SubtitleRegister,
                       subs=Depends(_subtitles)):
    document = body.document
    if document is None:
        if not body.cues:
            raise errors.SubtitleTimingError(
                "supply a subtitle document or timed cues")
        if body.timing_source == "muxed":
            cues = cues_from_measured_audio(body.cues)
        else:
            cues = body.cues
        verify_timing_source(cues, body.timing_source)
        document = build_subtitle_document(cues, fmt=body.fmt)
    else:
        cues = body.cues
    return subs.register(job_id, document=document, fmt=body.fmt,
                         timing_source=body.timing_source,
                         cues=cues, language=body.language,
                         file_name=body.file_name)


@router.get("/jobs/{job_id}/subtitles")
def list_subtitles(job_id: str, subs=Depends(_subtitles)):
    return {"job_id": job_id, "subtitle_tracks": subs.list(job_id)}


# -- timelines ----------------------------------------------------------------
@router.post("/jobs/{job_id}/timelines", status_code=201)
def build_timeline(job_id: str, body: TimelineBuild,
                   conn=Depends(get_conn), storage=Depends(get_storage),
                   timelines=Depends(_timelines), subs=Depends(_subtitles)):
    audio_plan = _audio_plan(conn, storage, body.audio_tracks)
    subtitle_track = None
    if body.subtitle_id:
        row = subs.get(body.subtitle_id)
        asset = AssetsRepo(conn, storage).get(row["asset_id"])
        subtitle_track = {
            "subtitle_id": row["subtitle_id"], "asset_id": row["asset_id"],
            "format": row["format"], "burn_in": body.subtitle_burn_in,
            "timing_source": row["timing_source"],
            "timing_verified": row["timing_verified"],
            "local_path": str(storage.local_path(asset["storage_uri"])),
        }
    row = timelines.create(
        job_id, audio_plan=audio_plan, subtitle_track=subtitle_track,
        output_overrides=body.output_overrides)
    row["content"] = timelines.content(row["timeline_id"])
    return row


@router.get("/jobs/{job_id}/timelines")
def list_timelines(job_id: str, timelines=Depends(_timelines)):
    return {"job_id": job_id, "timelines": timelines.list(job_id)}


@router.get("/timelines/{timeline_id}")
def get_timeline(timeline_id: str, timelines=Depends(_timelines)):
    return timelines.get(timeline_id)


@router.get("/timelines/{timeline_id}/content")
def get_timeline_content(timeline_id: str, timelines=Depends(_timelines)):
    return timelines.content(timeline_id)


def _audio_plan(conn, storage, specs) -> AudioPlan | None:
    if not specs:
        return None
    assets = AssetsRepo(conn, storage)
    tracks = []
    for spec in specs:
        asset = assets.get(spec.asset_id)
        if asset["asset_type"] not in ("AUDIO", "MUSIC", "SOUND_EFFECT", "VIDEO"):
            raise errors.MediaInvalidError(
                f"asset {asset['asset_id']} is {asset['asset_type']}; audio"
                " tracks need AUDIO/MUSIC/SOUND_EFFECT sources")
        path = storage.local_path(asset["storage_uri"])
        duration = float(spec.duration_seconds or asset.get("duration_seconds")
                         or 0.0)
        if duration <= 0:
            probe = inspect_media(path)
            duration = float(probe.get("duration_seconds") or 0.0)
        tracks.append(AudioTrack(
            kind=spec.kind, asset_id=asset["asset_id"], sha256=asset["sha256"],
            storage_uri=asset["storage_uri"], local_path=str(path),
            duration_seconds=duration, start_seconds=spec.start_seconds,
            volume_db=spec.volume_db, fade_in_seconds=spec.fade_in_seconds,
            fade_out_seconds=spec.fade_out_seconds,
            track_id=f"trk_{len(tracks) + 1}", label=spec.label))
    return AudioPlan(tracks=tracks)


# -- renders ------------------------------------------------------------------
@router.post("/jobs/{job_id}/renders", status_code=201)
def create_render(job_id: str, body: RenderRequest, renders=Depends(_renders)):
    prepared = renders.prepare(job_id, timeline_id=body.timeline_id,
                               settings_overrides=body.settings)
    render = prepared["render"]
    if prepared["reused"]:
        return {"reused": True, "render": render}
    result = renders.execute(render["render_id"])
    return {"reused": False, "warnings": result.get("warnings", []),
            "render": result["render"]}


@router.post("/renders/{render_id}/execute")
def execute_render(render_id: str, renders=Depends(_renders)):
    """Idempotent execution / safe retry / crash reconciliation."""
    result = renders.execute(render_id)
    return {"reused": result.get("reused", False),
            "warnings": result.get("warnings", []),
            "render": result["render"]}


@router.get("/jobs/{job_id}/renders")
def list_renders(job_id: str, status: str | None = None,
                 renders=Depends(_renders)):
    return {"job_id": job_id, "renders": renders.list(job_id, status)}


@router.get("/renders/{render_id}")
def get_render(render_id: str, renders=Depends(_renders)):
    return renders.get(render_id)


@router.get("/renders/{render_id}/command")
def render_command(render_id: str, renders=Depends(_renders)):
    """The exact recorded argv - independently inspectable reproducibility."""
    render = renders.get(render_id)
    if not render.get("command"):
        raise errors.NotFoundError("render has no recorded command yet")
    return {"render_id": render_id, "argv": render["command"],
            "ffmpeg_version": render["ffmpeg_version"]}


@router.get("/renders/{render_id}/file")
def render_file(render_id: str, renders=Depends(_renders)):
    render = renders.get(render_id)
    if render["status"] != "COMPLETED":
        raise errors.NotFoundError("render is not COMPLETED")
    path = renders.output_path(render_id)
    return FileResponse(str(path), media_type="video/mp4",
                        filename=f"render_{render_id}.mp4")


# -- previews -----------------------------------------------------------------
@router.post("/renders/{render_id}/previews", status_code=201)
def create_preview(render_id: str, body: PreviewRequest,
                   renders=Depends(_renders)):
    return renders.preview(render_id, kind=body.kind, scale=body.scale)


@router.get("/renders/{render_id}/previews")
def list_previews(render_id: str, renders=Depends(_renders)):
    return {"render_id": render_id, "previews": renders.list_previews(render_id)}


# -- invalidation -------------------------------------------------------------
@router.post("/jobs/{job_id}/invalidation")
def invalidation(job_id: str, body: InvalidationRequest,
                 timelines=Depends(_timelines), renders=Depends(_renders)):
    new = (timelines.get(body.timeline_id) if body.timeline_id
           else timelines.latest(job_id))
    if new is None or new["job_id"] != job_id:
        raise errors.NotFoundError(f"no timeline for job {job_id}")
    rows = timelines.list(job_id)
    idx = [i for i, r in enumerate(rows) if r["timeline_id"] == new["timeline_id"]][0]
    if idx == 0:
        raise errors.NotFoundError(
            "no previous timeline version to compare against")
    prev = rows[idx - 1]
    prev_render = renders.conn.execute(
        "SELECT settings_json FROM renders WHERE timeline_id=? AND status="
        "'COMPLETED' ORDER BY created_at DESC LIMIT 1", (prev["timeline_id"],)
    ).fetchone()
    prev_doc, new_doc = timelines.content(prev["timeline_id"]), \
        timelines.content(new["timeline_id"])
    classification = classify_invalidation(
        prev_doc, new_doc,
        prev_settings=json.loads(prev_render["settings_json"]) if prev_render else None,
        new_settings=json.loads(new.get("settings_json") or "{}") or None)
    return {"job_id": job_id,
            "previous_timeline": {"timeline_id": prev["timeline_id"],
                                  "version": prev["version"]},
            "new_timeline": {"timeline_id": new["timeline_id"],
                             "version": new["version"]},
            **classification}
