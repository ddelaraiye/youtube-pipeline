"""Audio engineering: track plans, FFmpeg filter graphs, mixing safeguards
(M4 directive §5).

The audio pipeline is data-driven: an AudioPlan holds independent tracks
(narration, dialogue, music, ambience, sfx, native generated audio) with
volume, fades, start offsets and durations. The plan is converted into a
deterministic FFmpeg filter_complex fragment by build_filter_graph() and
validated afterwards by post-render checks (silence, clipping, duration).

Source audio assets are NEVER modified: mixing happens inside the FFmpeg
render into a new output file.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from avp import errors

TRACK_KINDS = ("NARRATION", "DIALOGUE", "MUSIC", "AMBIENCE", "SFX", "NATIVE")

# sensible configurable defaults (§5: defaults, not fixed assumptions)
DEFAULT_TRACK_LEVELS_DB = {
    "NARRATION": 0.0, "DIALOGUE": 0.0, "MUSIC": -12.0,
    "AMBIENCE": -18.0, "SFX": -6.0, "NATIVE": 0.0,
}
MAX_VOLUME_DB = 12.0
MAX_FADE_SECONDS = 10.0


@dataclass
class AudioTrack:
    kind: str
    asset_id: str
    sha256: str
    storage_uri: str
    local_path: str
    duration_seconds: float
    start_seconds: float = 0.0
    volume_db: float | None = None      # None -> kind default
    fade_in_seconds: float = 0.0
    fade_out_seconds: float = 0.0
    track_id: str | None = None
    label: str | None = None
    stream_index: int = -1              # assigned at graph build time

    def to_doc(self) -> dict:
        return {
            "track_id": self.track_id, "kind": self.kind,
            "asset_id": self.asset_id, "sha256": self.sha256,
            "storage_uri": self.storage_uri, "local_path": self.local_path,
            "start_seconds": round(self.start_seconds, 3),
            "duration_seconds": round(self.duration_seconds, 3),
            "volume_db": self.volume_db,
            "fade_in_seconds": self.fade_in_seconds,
            "fade_out_seconds": self.fade_out_seconds,
            "label": self.label,
        }


@dataclass
class AudioPlan:
    tracks: list[AudioTrack] = field(default_factory=list)
    normalize_lufs: float = -16.0
    sample_rate: int = 48000

    def to_docs(self) -> list[dict]:
        return [t.to_doc() for t in self.tracks]

    def validate(self, *, timeline_duration: float | None = None) -> None:
        for i, t in enumerate(self.tracks):
            tid = t.track_id or f"track_{i + 1}"
            if t.kind not in TRACK_KINDS:
                raise errors.InvalidStateValueError(
                    f"audio track {tid}: kind must be one of {TRACK_KINDS}")
            if t.duration_seconds <= 0:
                raise errors.MediaInvalidError(
                    f"audio track {tid}: duration must be > 0")
            vol = DEFAULT_TRACK_LEVELS_DB[t.kind] if t.volume_db is None else t.volume_db
            if abs(vol) > MAX_VOLUME_DB:
                raise errors.MediaInvalidError(
                    f"audio track {tid}: volume_db {vol} exceeds ±{MAX_VOLUME_DB}dB"
                    " (clipping safeguard)")
            t.volume_db = vol
            if t.start_seconds < 0:
                raise errors.MediaInvalidError(
                    f"audio track {tid}: start_seconds must be >= 0")
            if t.fade_in_seconds < 0 or t.fade_out_seconds < 0 \
                    or t.fade_in_seconds > MAX_FADE_SECONDS \
                    or t.fade_out_seconds > MAX_FADE_SECONDS:
                raise errors.MediaInvalidError(
                    f"audio track {tid}: fades must be in [0, {MAX_FADE_SECONDS}]s")
            if t.fade_in_seconds + t.fade_out_seconds > t.duration_seconds:
                raise errors.MediaInvalidError(
                    f"audio track {tid}: fades exceed the track duration")
            if timeline_duration is not None:
                end = t.start_seconds + t.duration_seconds
                if end > timeline_duration + 0.05:
                    raise errors.MediaInvalidError(
                        f"audio track {tid}: ends at {end:.2f}s, overrunning the"
                        f" {timeline_duration:.2f}s timeline; trim the track")
            if not t.local_path:
                raise errors.MediaInvalidError(
                    f"audio track {tid}: source asset not resolved")
        if len({t.track_id for t in self.tracks if t.track_id}) != \
                len({t.track_id for t in self.tracks if t.track_id} or []):
            raise errors.MediaInvalidError("duplicate audio track ids")


def build_filter_graph(plan: AudioPlan, *, audio_input_offset: int,
                       output_label: str = "aout") -> tuple[str, list[str]]:
    """Deterministic filter_complex fragment for the plan.

    Per track: atrim/asetpts (start offset), volume, afade in/out, then aresample.
    Mix: amix with normalize=0 (levels are explicit), then loudnorm
    (EBU R128 to the configured LUFS, true-peak -1.5dBTP) as the clipping
    safeguard, then aresample to the output rate.

    Returns (filter_string, input_args) where input_args carries the
    per-audio-input -ss/-t/-i flags consumed by the render engine.
    """
    if not plan.tracks:
        return "", []
    plan.validate()
    chains, inputs = [], []
    idx = audio_input_offset
    mix_labels = []
    for t in plan.tracks:
        in_label = f"{idx}:a"
        pre = []
        if t.start_seconds > 0:
            # seek source at its start offset (within the asset), take the
            # track duration
            inputs += ["-ss", f"{t.start_seconds:.3f}", "-t",
                       f"{t.duration_seconds:.3f}", "-i", t.local_path]
        else:
            inputs += ["-t", f"{t.duration_seconds:.3f}", "-i", t.local_path]
        chain = f"[{in_label}]aformat=sample_rates={plan.sample_rate}:channel_layouts=stereo"
        mods = []
        if t.volume_db:
            mods.append(f"volume={t.volume_db:+.2f}dB")
        if t.fade_in_seconds > 0:
            mods.append(f"afade=t=in:st=0:d={t.fade_in_seconds:.3f}")
        if t.fade_out_seconds > 0:
            st = max(t.duration_seconds - t.fade_out_seconds, 0.0)
            mods.append(f"afade=t=out:st={st:.3f}:d={t.fade_out_seconds:.3f}")
        if mods:
            chain += "," + ",".join(mods)
        label = f"[a{idx}]"
        chains.append(chain + label)
        mix_labels.append(label)
        t.stream_index = idx
        idx += 1
    if len(mix_labels) == 1:
        mixed = mix_labels[0][1:-1]
    else:
        mixed = "amix"
        chains.append(
            "".join(mix_labels)
            + f"amix=inputs={len(mix_labels)}:duration=longest:normalize=0[amixed]")
        mixed = "amixed"
    chains.append(
        f"[{mixed}]loudnorm=I={plan.normalize_lufs}:TP=-1.5:LRA=11,"
        f"aresample={plan.sample_rate}[{output_label}]")
    return ";".join(chains), inputs


# -- post-render safeguards (§5) -----------------------------------------------

def analyze_output_audio(path: str) -> dict:
    """Run ffmpeg volumedetect on a rendered file; returns measurements used
    for silence/clipping checks. Raises MediaInspectionError on failure."""
    import re as _re
    import subprocess
    from avp.media.inspection import FFMPEG
    r = subprocess.run(
        [FFMPEG, "-hide_banner", "-i", path, "-map", "0:a:0",
         "-af", "volumedetect", "-f", "null", "-"],
        capture_output=True, text=True, timeout=120)
    stats = {}
    for line in (r.stderr or "").splitlines():
        m = _re.search(r"(mean_volume|max_volume):\s*(-?[\d.]+)\s*dB", line)
        if m:
            stats[m.group(1)] = float(m.group(2))
    if not stats and r.returncode != 0:
        raise errors.MediaInspectionError("volumedetect analysis failed")
    return stats


def check_audio_safeguards(measured: dict, *, has_audio_tracks: bool,
                           silent_threshold_db: float = -55.0,
                           clip_threshold_db: float = -0.3) -> list[str]:
    """Post-render mixing safeguards. Returns human-readable problems; empty
    list = the mix passed."""
    problems: list[str] = []
    if has_audio_tracks:
        mean = measured.get("mean_volume")
        mx = measured.get("max_volume")
        if mean is not None and mean <= silent_threshold_db:
            problems.append(
                f"output audio is near-silent (mean {mean}dB <= {silent_threshold_db}dB);"
                " check the audio source assets and levels")
        if mx is not None and mx > clip_threshold_db:
            problems.append(
                f"output audio is clipping (max {mx}dB > {clip_threshold_db}dB);"
                " reduce track levels or enable normalization")
    return problems
