"""Dependency-aware invalidation (M4 directive §9).

Classifies WHY a new render/timeline differs from a previous one and which
creative asset kinds are affected - e.g. a narration swap must not force
re-generation of unrelated visuals, a subtitle fix must not require video
generation, a visual replacement invalidates the affected composition, a
render-setting change produces a new render without touching creative assets.

HONEST SCOPING (documented behaviour): M4 renders are FULL re-encodes - the
classifier does NOT promise partial ffmpeg rendering. "affected" lists the
creative kinds whose registered assets would need regeneration/re-import;
the render itself always rebuilds the whole timeline (cheap, deterministic,
CPU-bound).
"""
from __future__ import annotations

from avp.media.audio import TRACK_KINDS

_KIND_SECTION = {
    "NARRATION": "audio_tracks", "DIALOGUE": "audio_tracks",
    "MUSIC": "audio_tracks", "AMBIENCE": "audio_tracks",
    "SFX": "audio_tracks", "NATIVE": "audio_tracks",
}


def _shot_assets(doc: dict) -> dict:
    out = {}
    for scene in doc.get("scenes") or []:
        for shot in scene.get("shots") or []:
            asset = shot.get("asset") or {}
            out[shot.get("shot_id")] = (asset.get("asset_id"),
                                        asset.get("sha256"),
                                        shot.get("duration_seconds"))
    return out


def _tracks(doc: dict) -> dict:
    return {t.get("track_id"): (t.get("kind"), t.get("asset_id"),
                                t.get("sha256"), t.get("start_seconds"),
                                t.get("duration_seconds"), t.get("volume_db"))
            for t in doc.get("audio_tracks") or []}


def classify_invalidation(prev_doc: dict, new_doc: dict, *,
                          prev_settings: dict | None = None,
                          new_settings: dict | None = None) -> dict:
    """Pure diff over two timeline documents (+ optional render settings).
    Returns the classification consumed by the API and the demo."""
    affected: set[str] = set()
    notes: list[str] = []

    prev_shots, new_shots = _shot_assets(prev_doc), _shot_assets(new_doc)
    if prev_shots != new_shots:
        changed = {sid for sid in set(prev_shots) | set(new_shots)
                   if prev_shots.get(sid) != new_shots.get(sid)}
        structure_only = all(
            prev_shots.get(sid) and new_shots.get(sid)
            and prev_shots[sid][:2] == new_shots[sid][:2]
            and prev_shots[sid][2] != new_shots[sid][2]
            for sid in changed)
        if changed and not structure_only:
            affected.add("VISUAL")
            notes.append(
                f"visual source assets changed for shots {sorted(changed)};"
                " the affected timeline composition is rebuilt")
        elif changed:
            notes.append(
                f"shot durations changed for {sorted(changed)};"
                " composition rebuilt, visual assets themselves unchanged")
        else:
            notes.append("scene/shot structure changed (added/removed shots)")

    prev_t, new_t = _tracks(prev_doc), _tracks(new_doc)
    for tid in set(prev_t) | set(new_t):
        before, after = prev_t.get(tid), new_t.get(tid)
        if before == after:
            continue
        kind = (after or before)[0]
        affected.add(kind)
        if before is None:
            notes.append(f"audio track {tid} ({kind}) added")
        elif after is None:
            notes.append(f"audio track {tid} ({kind}) removed")
        elif before[1:3] != after[1:3]:
            notes.append(
                f"audio track {tid} ({kind}) switched source asset;"
                f" only {kind} material is affected")
        else:
            notes.append(f"audio track {tid} ({kind}) timing/level changed")

    prev_sub, new_sub = prev_doc.get("subtitles"), new_doc.get("subtitles")
    if prev_sub != new_sub:
        affected.add("SUBTITLES")
        if (prev_sub or {}).get("asset_id") != (new_sub or {}).get("asset_id"):
            notes.append("subtitle track changed; no video generation required")
        else:
            notes.append("subtitle configuration changed (format/burn-in)")

    prev_out, new_out = prev_doc.get("output") or {}, new_doc.get("output") or {}
    settings_changed = bool(prev_settings != new_settings and new_settings is not None
                            and prev_settings is not None)
    output_changed = prev_out != new_out
    if settings_changed and not output_changed:
        affected.add("RENDER_SETTINGS")
        notes.append("render settings changed; new render identity,"
                     " no creative regeneration")
    if output_changed:
        geometry = any(prev_out.get(k) != new_out.get(k)
                       for k in ("width", "height", "frame_rate"))
        if geometry:
            affected.add("RENDER_SETTINGS")
            notes.append("output geometry changed; creative assets unchanged,"
                         " a new render identity is produced")
        else:
            affected.add("RENDER_SETTINGS")
            notes.append("encoding settings changed; new render identity,"
                         " no creative regeneration")

    timeline_structure_changed = (
        [s.get("scene_id") for s in prev_doc.get("scenes") or []]
        != [s.get("scene_id") for s in new_doc.get("scenes") or []]
        or len(prev_shots) != len(new_shots))
    if timeline_structure_changed:
        affected.add("TIMELINE_STRUCTURE")
        notes.append("timeline structure changed")

    return {
        "affected_creative_kinds": sorted(affected),
        "timeline_changed": prev_doc.get("scenes") != new_doc.get("scenes")
        or prev_t != new_t or prev_sub != new_sub or output_changed,
        "render_settings_changed": settings_changed,
        "render_identity_changes": True,  # any input diff yields a new identity
        "partial_render_supported": False,
        "scoping": ("M4 renders are full deterministic re-encodes;"
                    ' "affected" lists the creative kinds that changed so'
                    " unrelated assets are NOT regenerated"),
        "notes": notes,
    }
