"""FFmpeg render engine (M4 directive §7).

Python validates the timeline, resolves assets, constructs a DETERMINISTIC
ffmpeg argv, executes it, captures output, validates the result with ffprobe
and only then registers the render. A render is never marked complete before
its output passes inspection.

Construction is pure (build_ffmpeg_argv) so command construction is unit-
testable without running FFmpeg. Paths are passed RELATIVE to the storage
root and the subprocess runs with cwd=storage_root - this avoids filtergraph
escaping problems and keeps the argv portable/re-recordable.

Transitions: 'cut' boundaries are concat-joined; consecutive fade/dissolve
boundaries become an xfade chain (offsets computed from clip durations).
Still images become -loop 1 clips of the shot duration; video clips use
in/out points. Originals are read-only inputs.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

from avp import errors
from avp.media.audio import AudioPlan, AudioTrack, build_filter_graph
from avp.media.inspection import FFMPEG, ffprobe_json

FFMPEG_TIMEOUT_SECONDS = 600


def _rel(root: Path, path: str) -> str:
    return str(Path(path).resolve().relative_to(root.resolve()))


def _video_chain(label_in: str, label_out: str, out: dict) -> str:
    w, h, fps = out["width"], out["height"], out["frame_rate"]
    return (f"{label_in}scale={w}:{h}:force_original_aspect_ratio=decrease,"
            f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,"
            f"fps={fps},format=yuv420p{label_out}")


def _xfade(left: str, right: str, label: str, kind: str, offset: float,
           duration: float) -> str:
    return (f"{left}{right}xfade=transition={kind}:duration={duration:.3f}:"
            f"offset={offset:.3f}{label}")


def _escape_for_subtitles(rel_path: str) -> str:
    return rel_path.replace("\\", "\\\\").replace("'", r"\'").replace(":", r"\:")


def build_ffmpeg_argv(doc: dict, output_rel_path: str, *,
                      storage_root: Path,
                      audio_plan: AudioPlan | None = None,
                      preview_scale: int | None = None) -> tuple[list[str], dict]:
    """Deterministic argv for the timeline document. Returns (argv, info)
    where info carries expected output geometry/duration for validation.
    Command construction does not touch the filesystem beyond reading the
    document."""
    out = dict(doc["output"])
    if preview_scale:
        scale = int(preview_scale)
        w = scale
        h = int(round(out["height"] * scale / out["width"] / 2) * 2)
        out["width"], out["height"] = w, h
    root = Path(storage_root)

    video_inputs: list[str] = []
    shot_durs, boundaries = [], []
    for scene in doc["scenes"]:
        for shot in scene["shots"]:
            asset = shot["asset"]
            rel = _rel(root, asset["local_path"])
            dur = float(shot["duration_seconds"])
            if asset["asset_type"] == "VIDEO":
                inp = max(float(shot.get("in_point") or 0.0), 0.0)
                video_inputs += ["-ss", f"{inp:.3f}", "-t", f"{dur:.3f}",
                                 "-i", rel]
            else:
                video_inputs += ["-loop", "1", "-t", f"{dur:.3f}", "-i", rel]
            shot_durs.append(dur)
            boundaries.append(
                (shot.get("transition") or {"type": "cut"}).get("type", "cut"))

    n = len(shot_durs)
    idx = list(range(n))  # video input index == shot order
    chains = []
    for i in range(n):
        chains.append(_video_chain(f"[{idx[i]}:v]", f"[v{i}]", out))

    # group shots: 'cut' boundaries -> concat groups; fade/dissolve -> xfade
    segments: list[list[int]] = [[0]]
    for i in range(1, n):
        if boundaries[i - 1] == "cut":
            segments.append([i])
        else:
            segments[-1].append(i)

    seg_labels, seg_durs = [], []
    xfade_used = False
    for seg in segments:
        if len(seg) == 1:
            seg_labels.append(f"[v{seg[0]}]")
            seg_durs.append(shot_durs[seg[0]])
            continue
        acc_label, acc_dur = f"[v{seg[0]}]", shot_durs[seg[0]]
        for k, member in enumerate(seg[1:], start=1):
            f = float(doc["scenes"][0]["shots"][member].get("transition", {})
                      .get("duration_seconds") or 0.0)
            f = min(f, shot_durs[seg[k - 1]] - 0.1, shot_durs[member] - 0.1)
            f = max(f, 0.0)
            kind = "dissolve" if boundaries[seg[k] - 1] == "dissolve" else "fade"
            offset = max(acc_dur - f, 0.0)
            lab = f"[vx{seg[k]}]"
            chains.append(_xfade(acc_label, f"[v{member}]", lab, kind,
                                 offset, f))
            acc_label, acc_dur = lab, offset + shot_durs[member]
            xfade_used = True
        seg_labels.append(acc_label)
        seg_durs.append(acc_dur)

    total = sum(seg_durs)
    if len(seg_labels) == 1:
        vfinal = seg_labels[0][1:-1]
    else:
        vfinal = "vconcat"
        chains.append("".join(seg_labels)
                      + f"concat=n={len(seg_labels)}:v=1:a=0[vconcat]")

    if doc.get("subtitles") and doc["subtitles"].get("burn_in"):
        rel_sub = _rel(root, doc["subtitles"]["local_path"])
        fmt = doc["subtitles"].get("format") or "srt"
        chains.append(
            f"[{vfinal}]subtitles=filename='{_escape_for_subtitles(rel_sub)}'"
            f"[vsub]")
        vfinal = "vsub"

    pix = out.get("pixel_format", "yuv420p")
    if preview_scale:
        chains.append(f"[{vfinal}]scale={out['width']}:{out['height']},format={pix}[vout]")
    else:
        chains.append(f"[{vfinal}]format={pix}[vout]")

    argv = [FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-nostdin",
            "-xerror"]  # exit on first decode error - a corrupt input must
                        # fail fast, never loop errors into an endless stream
    argv += video_inputs

    audio_tracks = doc.get("audio_tracks") or []
    has_audio = bool(audio_tracks)
    filter_complex = ";".join(chains)
    if has_audio:
        if audio_plan is None:
            audio_plan = _plan_from_doc(doc, root)
        agraph, ainputs = build_filter_graph(
            audio_plan, audio_input_offset=n)
        argv += ainputs
        filter_complex += ";" + agraph
        argv += ["-filter_complex", filter_complex,
                 "-map", "[vout]", "-map", "[aout]",
                 "-c:a", out.get("audio_codec", "aac"),
                 "-b:a", out.get("audio_bitrate", "160k"),
                 "-ar", str(out.get("audio_sample_rate", 48000))]
    else:
        argv += ["-filter_complex", filter_complex, "-map", "[vout]"]

    argv += [
        "-c:v", out.get("video_codec", "libx264"),
        "-preset", out.get("video_preset", "medium"),
        "-crf", str(out.get("video_quality_crf", 20)),
        "-r", str(out.get("frame_rate")),
        "-pix_fmt", pix,
        "-t", f"{total:.3f}",
        "-movflags", out.get("movflags", "+faststart"),
        output_rel_path,
    ]
    info = {"expected_width": out["width"], "expected_height": out["height"],
            "expected_frame_rate": out["frame_rate"],
            "expected_duration_seconds": round(total, 3),
            "has_audio": has_audio}
    return argv, info


def _plan_from_doc(doc: dict, root: Path) -> AudioPlan:
    tracks = []
    for t in doc["audio_tracks"]:
        tracks.append(AudioTrack(
            kind=t["kind"], asset_id=t["asset_id"], sha256=t["sha256"],
            storage_uri=t["storage_uri"], local_path=str(root / t["local_path"])
            if not Path(t["local_path"]).is_absolute() else t["local_path"],
            duration_seconds=float(t["duration_seconds"]),
            start_seconds=float(t.get("start_seconds") or 0.0),
            volume_db=t.get("volume_db"),
            fade_in_seconds=float(t.get("fade_in_seconds") or 0.0),
            fade_out_seconds=float(t.get("fade_out_seconds") or 0.0),
            track_id=t.get("track_id"), label=t.get("label")))
    return AudioPlan(tracks=tracks,
                     normalize_lufs=float(doc["output"].get("normalize_audio_lufs", -16.0)),
                     sample_rate=int(doc["output"].get("audio_sample_rate", 48000)))


def run_ffmpeg(argv: list[str], *, cwd: Path,
               timeout: int = FFMPEG_TIMEOUT_SECONDS) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(argv, cwd=str(cwd), capture_output=True,
                              text=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise errors.RenderFailedError(
            f"ffmpeg exceeded the {timeout}s timeout") from exc
    except OSError as exc:
        raise errors.RenderFailedError(f"ffmpeg could not be executed: {exc}") from exc


def validate_render_output(output_path: Path, expected: dict,
                           *, render_id: str) -> dict:
    """Post-render validation (§7): the render is complete ONLY if the output
    passes this. Returns inspection dict for the registry."""
    problems: list[str] = []
    try:
        probe = ffprobe_json(output_path)
    except errors.AVPError as exc:
        raise errors.RenderFailedError(
            f"render {render_id}: output failed inspection: {exc.detail}")
    fmt = probe.get("format") or {}
    streams = probe.get("streams") or []
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)

    if video is None:
        problems.append("no video stream in output")
    else:
        num, _, den = (video.get("r_frame_rate") or "0/1").partition("/")
        try:
            fps = float(num) / float(den or 1)
        except (ZeroDivisionError, ValueError):
            fps = 0.0
        if abs(fps - float(expected["expected_frame_rate"])) > 0.5:
            problems.append(f"frame rate {fps:.2f} != expected"
                            f" {expected['expected_frame_rate']}")
        if int(video.get("width") or 0) != int(expected["expected_width"]) or \
                int(video.get("height") or 0) != int(expected["expected_height"]):
            problems.append(
                f"dimensions {video.get('width')}x{video.get('height')} != expected"
                f" {expected['expected_width']}x{expected['expected_height']}")
    duration = float(fmt.get("duration") or 0.0)
    want = float(expected["expected_duration_seconds"])
    if abs(duration - want) > 0.6:
        problems.append(f"duration {duration:.2f}s != expected {want:.2f}s")
    if expected.get("has_audio") and audio is None:
        problems.append("timeline declared audio tracks but output has no"
                        " audio stream")
    if not expected.get("has_audio") and audio is not None:
        problems.append("no audio tracks declared but output carries audio")

    if problems:
        raise errors.RenderFailedError(
            f"render {render_id}: output validation failed: " + "; ".join(problems))
    return {"duration_seconds": duration,
            "width": int(video["width"]), "height": int(video["height"]),
            "frame_rate": round(float(video["r_frame_rate"].partition("/")[0]) /
                                float(video["r_frame_rate"].partition("/")[2] or 1), 3)
            if video.get("r_frame_rate") else None,
            "video_codec": video.get("codec_name"),
            "audio_codec": audio.get("codec_name") if audio else None,
            "container": fmt.get("format_name")}
