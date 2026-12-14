# M4 IMPLEMENTATION REPORT — MEDIA ENGINEERING & RENDERING

**Project:** AI Video Production Platform · **Milestone:** M4
**Status:** Implemented, tested (202/202 pass), demonstrated with a real playable output
**Boundaries honoured:** no live AI/provider calls, no paid services, no deployment, no publishing; all processing local (FFmpeg 7.1.5, CPU-only).

---

## 1. Implemented capabilities (directive §2/§16)

| Capability | Where | Notes |
|---|---|---|
| Media inspection (FFprobe) | `src/avp/media/inspection.py` | container/codecs/duration/geometry/fps/pix_fmt/sample-rate/channels/size/metadata; corrupt + degenerate-stream detection; checksum verification vs registry |
| Compatibility validation | same | actionable errors `{code, object_id, field, message, fix}`; duration/dimension/frame-rate mismatches, wrong container-for-type, 0-byte, missing files |
| Timeline engine | `media/timeline.py` | versioned JSON documents (schema 1.0) built ONLY from validated manifests + registered assets; deterministic content hash; structural+semantic validator with actionable errors |
| Audio engineering | `media/audio.py` | track plans (NARRATION/DIALOGUE/MUSIC/AMBIENCE/SFX/NATIVE) with per-track volume/fades/offsets; deterministic filter graph (amix + loudnorm −16 LUFS, TP −1.5); safeguards: clipping levels, fades>track, timeline overrun, near-silence + clipping post-render checks; originals never modified |
| Subtitle pipeline | `media/subtitles.py` | deterministic SRT/WebVTT; strict timing policy — `estimated` timing REFUSED; `timing_verified` only for transcription/alignment/manual_imported/muxed (measured-audio) sources; faster-whisper ASSESSED not required |
| FFmpeg render engine | `media/render.py` | pure argv construction (concat / xfade transitions, stills as loops, in/out points, scale+pad, burned-in subtitles via libass, x264+aac+yuv420p, faststart); subprocess execution with `-xerror` fail-fast + timeout; output validated by ffprobe BEFORE registration; temp files always cleaned |
| Render registry & versioning | `media/registry.py` | `render_identity = sha256(timeline hash + per-asset checksums + settings hash + ffmpeg version)`; identical inputs → idempotent reuse; FAILED → safe retry under same operation key (attempt++); crash (RUNNING key) → deterministic reconciliation; completed renders never overwritten; outputs registered as VIDEO assets through the M1 asset registry |
| Dependency invalidation | `media/invalidation.py` | classifies changes (visuals / narration / dialogue / music / sfx / subtitles / structure / render settings) and lists affected creative kinds; **honest scoping: renders are full re-encodes — no partial ffmpeg rendering is claimed** |
| Previews | `media/registry.py` | low-res preview video + representative FRAME, both linked to the exact source render id |
| API | `service/routes_m4.py`, `schemas_m4.py` | 14 endpoints: media-tools, inspect/validate, subtitles, timelines (build/list/get/content), renders (create/execute/list/get/command/file), previews, invalidation |
| Migration | `migrations/0006_media_rendering.sql` | additive: `render_timelines`, `renders`, `render_previews`, `subtitle_tracks` |

## 2. Actual demonstrated functionality (VS-1, `scripts/demo_vs1_render.py`)
1. M2 pipeline job → validated manifest (Kira Vale, ACTION_CINEMATIC).
2. Real registered inputs: 4 locally generated PNG scene visuals, narration WAV, music WAV (provenance: system_generated; fixture material — **not** claimed commercially cleared).
3. Subtitles with **measured** timing (muxed from real audio durations), burned in via libass.
4. Timeline (720p, narration + music mix, loudnorm) → FFmpeg render → ffprobe validation → registered render (`1280x720 @ 12fps, 60.0s`, checksummed).
5. Previews: representative FRAME + 320p preview, both tied to the render id.
6. Identity rules proven: identical inputs → idempotent reuse; changed settings → NEW render identity; invalidation → `RENDER_SETTINGS` only.
7. Deliverables in `download/`: `VS1_animatic_render.mp4` (371 KB, playable), `VS1_preview_frame.png`, `VS1_preview_320p.mp4`, `VS1_demo_report.json`.

**Honest nature:** the video is an **ANIMATIC** (registered stills + real audio mix + burned subtitles), clearly labelled — not cinematic footage, because no live generation provider is authorized. Mock-provider M3 bytes are NOT video; M4 renders only real media objects.

## 3. Mocked / deferred
- **Mocked:** all creative inputs (fixtures; no AI calls). faster-whisper: assessed → **not installed**, transcription timing unavailable; measured/imported timing used instead.
- **Deferred:** live Gemini/Flow/Fish Audio lanes (stay declared-not-connected per PROVIDER_CONTRACTS); WhisperX; GPU/cloud rendering; partial ffmpeg rendering (documented as unsupported); approval/publishing gates (M5/M6).

## 4. Hardware/dependency assessment (§12)
- ffmpeg 7.1.5 + ffprobe present (libx264, libass, aac); 2 vCPU, 4 GB RAM, ~7.7 GB disk — sufficient for CPU-only 720p renders. 60 s timeline @12fps ultrafast ≈ 2–5 s; production defaults (30 fps, x264 medium) ≈ 1–4 min.
- faster-whisper absent → NOT a prerequisite (per §12).

## 5. Known issues / decisions recorded
- ffmpeg `-x` is not a valid option → `-xerror` used (exit on first decode error) after reproducing an infinite decode-error loop on corrupt `-loop 1` inputs.
- `testsrc2` lavfi source unavailable in this build → fixtures use `color` source / PIL.
- Timeline shot durations read `estimated_duration_seconds` (manifest schema) with `duration_seconds` fallback.
- Renders execute synchronously through the API (suitable for the sandbox scale); no background worker in M4.

## 6. Execution & verification
```bash
cd m1 && pip install -r requirements.txt
pytest                      # 202 passed (59 M1 + 43 M2 + 49 M3 + 51 M4)
python scripts/demo_vs1_render.py   # writes download/VS1_* artifacts
uvicorn avp.service.main:create_app --factory --port 8000   # 107 routes
```

## 7. Boundary confirmation
No live provider calls, no paid APIs/subscriptions/accounts, no payment-card actions, no deployment, no publishing occurred. All renders are local FFmpeg on locally generated fixtures. `paid_ops_enabled=false` throughout; the structural paid-operations guard is untouched.
