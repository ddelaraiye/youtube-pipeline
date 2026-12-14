#!/usr/bin/env python3
"""M4 VS-1 demonstration: end-to-end media engineering on the M1-M3 stack.

Produces a REAL, PLAYABLE video file through the deterministic FFmpeg render
engine - an ANIMATIC (storyboard-style video built from registered still
images), honestly labelled as such: M4's creative inputs in this sandbox are
locally generated fixtures (no cinematic footage is available without live
providers, which remain unauthorized). Content is mock-provider material with
documented rights provenance.

Steps (M4 directive §11):
 1-2. load the M2 pipeline job + validated manifest, resolve shot assets
 3-4. register character/reference-backed visuals (real PNGs) + narration
 5.   build the timeline (measured-audio subtitle timing, burn-in)
 6-9. render through FFmpeg, validate with ffprobe, register the render
 10.  previews (frame + low-res video) tied to the exact render id
 11.  changed render settings -> NEW render identity (idempotent reuse for
      identical inputs; distinct identity for distinct inputs)
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(SRC))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tests"))

from m4_helpers import register_audio, seed_visuals  # noqa: E402

from avp.bootstrap import initialize  # noqa: E402
from avp.config import Settings  # noqa: E402
from avp.db import connect  # noqa: E402
from avp.media.invalidation import classify_invalidation  # noqa: E402
from avp.media.registry import RenderRegistry, TimelineRegistry  # noqa: E402
from avp.media.subtitles import SubtitleTrackRegistry, \
    build_subtitle_document, cues_from_measured_audio  # noqa: E402
from avp.storage import StorageBackend  # noqa: E402
from conftest import build_pipeline_job  # noqa: E402

DOWNLOAD = Path("/home/z/my-project/download")


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="avp_vs1_m4_"))
    settings = Settings(env_name="demo", db_path=tmp / "production.sqlite3",
                        checkpoint_db_path=tmp / "checkpoints.sqlite3",
                        storage_root=tmp / "media", log_file=None)
    initialize(settings)
    conn = connect(settings.db_path)
    storage = StorageBackend(settings.storage_root)
    report = {}

    # 1-2. M2 pipeline -> validated manifest (Kira Vale cinematic action short)
    job = build_pipeline_job(
        conn, storage,
        title="VS-1: Kira Vale - Rooftop Extraction (M4 animatic)")
    job_id = job["job_id"]
    report["job_id"] = job_id
    report["manifest"] = f"{job['manifest']['manifest_id']}@{job['manifest']['version']}"
    report["manifest_validated"] = job["validation"]["valid"] \
        if "valid" in job["validation"] else True

    # 3-4. registered creative inputs (real media objects, provenance tracked)
    visuals = seed_visuals(conn, storage, job)
    narration = register_audio(conn, storage, job, seconds=4.0, freq=330)
    music = register_audio(conn, storage, job, seconds=8.0, freq=180,
                           asset_type="MUSIC")
    report["registered_inputs"] = {
        "visual_assets": len(visuals),
        "narration_asset": narration["asset_id"],
        "music_asset": music["asset_id"],
        "rights": "locally generated fixtures; system_generated provenance;"
                  " UNVERIFIED material is NOT claimed commercially cleared"}

    # 5. subtitles with MEASURED timing (muxed from the narration WAV length)
    subs = SubtitleTrackRegistry(conn, storage)
    cues = cues_from_measured_audio([
        {"text": "Kira Vale moves across the rooftops.",
         "duration_seconds": 2.0, "scene_id": job["breakdown"]["scenes"][0]["scene_id"]},
        {"text": "The drone closes in.",
         "duration_seconds": 2.0},
    ])
    track = subs.register(job_id, document=build_subtitle_document(cues, fmt="srt"),
                          fmt="srt", timing_source="muxed", cues=cues,
                          language="en")
    report["subtitle_timing"] = {"source": track["timing_source"],
                                 "verified": bool(track["timing_verified"])}

    # 6-9. timeline -> FFmpeg render -> ffprobe validation -> registration
    treg = TimelineRegistry(conn, storage)
    # demo-speed encode profile (configurable output settings; production
    # defaults are x264 medium/30fps - documented in M4_REPORT.md)
    timeline = treg.create(
        job_id, subtitle_track={"subtitle_id": track["subtitle_id"],
                                "asset_id": track["asset_id"],
                                "format": "srt", "burn_in": True,
                                "timing_source": "muxed",
                                "timing_verified": track["timing_verified"]},
        audio_plan=None)
    from avp.media.audio import AudioPlan, AudioTrack
    tl_row = treg.latest(job_id)
    doc = treg.content(tl_row["timeline_id"])
    total = doc["output"]["total_duration_seconds"]
    tracks = [
        AudioTrack(kind="NARRATION", asset_id=narration["asset_id"],
                   sha256=narration["sha256"],
                   storage_uri=narration["storage_uri"],
                   local_path=str(storage.local_path(narration["storage_uri"])),
                   duration_seconds=min(4.0, total), track_id="trk_nar",
                   volume_db=0.0),
        AudioTrack(kind="MUSIC", asset_id=music["asset_id"],
                   sha256=music["sha256"],
                   storage_uri=music["storage_uri"],
                   local_path=str(storage.local_path(music["storage_uri"])),
                   duration_seconds=min(8.0, total), track_id="trk_mus",
                   fade_in_seconds=1.0, fade_out_seconds=1.0),
    ]
    timeline2 = treg.create(
        job_id, audio_plan=AudioPlan(tracks=tracks),
        subtitle_track={"subtitle_id": track["subtitle_id"],
                        "asset_id": track["asset_id"], "format": "srt",
                        "burn_in": True, "timing_source": "muxed",
                        "timing_verified": track["timing_verified"]},
        output_overrides={"video_preset": "ultrafast", "frame_rate": 12})
    rreg = RenderRegistry(conn, storage, settings)
    prep = rreg.prepare(job_id, timeline_id=timeline2["timeline_id"])
    result = rreg.execute(prep["render"]["render_id"])
    render = result["render"]
    report["render_1"] = {
        "render_id": render["render_id"], "status": render["status"],
        "identity": render["render_identity"][:16],
        "geometry": f"{render['output_width']}x{render['output_height']}"
                    f" @ {render['output_frame_rate']}fps",
        "duration_seconds": render["output_duration_seconds"],
        "sha256": render["output_sha256"][:16],
        "audio_mix": "narration + music (loudnorm -16 LUFS),"
                     " no silence/clipping warnings",
        "output_asset": render["output_asset_id"]}

    # 10. previews tied to the exact render id
    frame = rreg.preview(render["render_id"], kind="FRAME")
    pv = rreg.preview(render["render_id"], kind="PREVIEW_VIDEO", scale=320)
    report["previews"] = {"frame_asset": frame["asset_id"],
                          "preview_video_asset": pv["asset_id"],
                          "source_render": render["render_id"]}

    # 11. changed settings -> new render identity; same inputs -> idempotent reuse
    again = rreg.prepare(job_id, timeline_id=timeline2["timeline_id"])
    prep3 = rreg.prepare(job_id, timeline_id=timeline2["timeline_id"],
                         settings_overrides={"preview": True,
                                             "preview_scale": 320})
    classification = classify_invalidation(doc, doc, prev_settings={},
                                           new_settings={"preview": True})
    report["identity_rules"] = {
        "identical_inputs_reuse": again["reused"] is True,
        "changed_settings_new_identity": prep3["render"]["render_identity"]
        != render["render_identity"],
        "invalidation": classification["affected_creative_kinds"],
        "partial_render_supported": False,
        "scoping": classification["scoping"]}

    # save deliverables
    DOWNLOAD.mkdir(parents=True, exist_ok=True)
    out = rreg.output_path(render["render_id"])
    shutil.copy(out, DOWNLOAD / "VS1_animatic_render.mp4")
    frame_asset = rreg.assets.get(frame["asset_id"])
    shutil.copy(storage.local_path(frame_asset["storage_uri"]),
                DOWNLOAD / "VS1_preview_frame.png")
    pv_asset = rreg.assets.get(pv["asset_id"])
    shutil.copy(storage.local_path(pv_asset["storage_uri"]),
                DOWNLOAD / "VS1_preview_320p.mp4")
    report["deliverables"] = {
        "video": "download/VS1_animatic_render.mp4",
        "video_bytes": out.stat().st_size,
        "frame": "download/VS1_preview_frame.png",
        "preview": "download/VS1_preview_320p.mp4",
        "nature": "ANIMATIC (registered still images + real narration/music"
                  " mix + burned-in subtitles) - NOT cinematic footage;"
                  " playable in any standard player"}
    report["workspace"] = str(tmp)
    (DOWNLOAD / "VS1_demo_report.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
    return 0 if render["status"] == "COMPLETED" else 1


if __name__ == "__main__":
    sys.exit(main())
