"""Deterministic structured-script builder for the M2 mock text adapter.

M2 runs entirely on mocks (live-call rule): this module produces a complete,
profile-shaped script from the idea + profile definition with NO network and
NO timestamps inside the content, so the same inputs always produce the same
bytes (content-hash stable, reproducible manifests).

It stands in for the Gemini free-tier text lane exactly at the interface
level (provider -> structured JSON); swapping in a live adapter later is a
registry change, not a pipeline change.
"""
from __future__ import annotations


def _split_weights(beats: list[dict], target: float) -> list[float]:
    weights = [max(float(b.get("weight", 1.0)), 0.1) for b in beats]
    total = sum(weights)
    raw = [target * w / total for w in weights]
    out = [round(r, 1) for r in raw]
    # fix rounding drift on the last beat so durations sum exactly to target
    out[-1] = round(out[-1] + (target - sum(out)), 1)
    return out


def _beat_sentence(beat: str, title: str, audience: str) -> str:
    return {
        "hook": f"Open on the most striking image of {title} to stop {audience} scrolling.",
        "escalation": f"Raise the stakes around {title}; tension builds shot by shot.",
        "climax": f"Peak moment of {title} - the decisive action lands.",
        "resolution": f"Resolve {title} and land the takeaway for {audience}.",
        "problem": f"Show the problem {audience} faces every day.",
        "explanation": f"Explain the core idea behind {title} step by step.",
        "example": f"Walk through one concrete example of {title}.",
        "recap": f"Recap the key points about {title}.",
        "call_to_action": f"Tell {audience} exactly what to do next.",
        "setup": f"Establish the world and premise of {title}.",
        "development": f"Develop the story of {title} with escalating detail.",
        "twist": f"Reveal the turn nobody expected in {title}.",
        "payoff": f"Deliver the emotional payoff of {title}.",
        "learning_objectives": f"State what {audience} will be able to do after watching.",
        "concept_1": f"Teach concept one of {title} with a clear diagram.",
        "concept_2": f"Teach concept two of {title} and connect it to concept one.",
        "worked_example": f"Solve one full example of {title} on screen.",
        "summary": f"Summarize the lesson of {title} in three lines.",
        "quiz_recap": f"Quiz {audience} on the key points of {title}.",
        "cold_open": f"Drop {audience} into the most intriguing moment of {title}.",
        "context": f"Give the background needed to understand {title}.",
        "investigation": f"Follow the evidence trail behind {title}.",
        "evidence": f"Present the decisive evidence for {title}.",
        "turning_point": f"The story of {title} changes direction.",
        "conclusion": f"Close {title} with the meaning for {audience}.",
    }.get(beat, f"Advance the story of {title} during the {beat} beat.")


def build_mock_script(payload: dict) -> dict:
    """payload: {"job": {"title", "idea": {...}}, "profile": {definition}}
    returns {"script": <structured script>} - deterministic."""
    job = payload.get("job") or {}
    idea = job.get("idea") or {}
    profile = payload.get("profile") or {}

    title = idea.get("title") or job.get("title") or "Untitled production"
    audience = idea.get("intended_audience") or "the target audience"
    language = idea.get("language") or "en"
    premise = idea.get("description") or "A short video built from this idea."
    creative = idea.get("creative_direction") or "Follow the profile's visual system."

    dc = profile.get("duration_constraints") or {}
    requested = idea.get("target_duration_seconds")
    if requested and dc.get("min_seconds") and dc.get("max_seconds") \
            and dc["min_seconds"] <= requested <= dc["max_seconds"]:
        target = float(requested)
    else:
        target = float(dc.get("target_seconds") or 60)

    sc = profile.get("scene_composition") or {}
    vr = profile.get("visual_requirements") or {}
    ar = profile.get("audio_requirements") or {}
    beats = profile.get("narrative_structure") or [{"beat": "story", "weight": 1}]
    seconds = _split_weights(beats, target)

    requires_characters = bool(sc.get("requires_characters"))
    dialogue_allowed = bool(sc.get("dialogue_allowed"))

    scenes = []
    for i, beat_entry in enumerate(beats):
        beat = beat_entry.get("beat", f"beat_{i+1}")
        dur = seconds[i]
        characters = ["CHARACTER_A"] if requires_characters else []
        dialogue = []
        if dialogue_allowed and requires_characters and beat in {"climax", "conclusion", "call_to_action"}:
            dialogue = [{"line_id": f"l{i+1}_1",
                         "character": characters[0],
                         "text": f"This is the moment for {title}.",
                         "delivery_notes": "measured, confident"}]
        narration_text = _beat_sentence(beat, title, audience)
        scenes.append({
            "scene_ref": f"sc_{i+1}",
            "narrative_purpose": beat,
            "title": f"{beat.replace('_', ' ').title()}",
            "description": narration_text,
            "location": f"Environment {i+1} - {vr.get('style', 'profile style')}",
            "visual_direction": f"{vr.get('style', 'profile style')}; {vr.get('motion', 'profile motion')}",
            "camera_direction": vr.get("motion", "static frame"),
            "characters": characters,
            "dialogue": dialogue,
            "narration": {"text": narration_text, "delivery_notes": ar.get("narration_voice", "narrator")},
            "audio_requirements": {
                "music": ar.get("music", "underscore"),
                "sfx": ar.get("sfx", "none"),
                "loudness_target_lufs": ar.get("loudness_target_lufs", -14),
            },
            "estimated_duration_seconds": dur,
        })

    first, last = scenes[0], scenes[-1]
    script = {
        "script_schema_version": "1.0",
        "title": title,
        "premise": premise,
        "language": language,
        "creative_direction": creative,
        "opening_hook": {
            "text": first["narration"]["text"],
            "visual_direction": first["visual_direction"],
        },
        "narrative_beats": [
            {"beat_id": f"beat_{i+1}", "name": b.get("beat", f"beat_{i+1}"),
             "description": _beat_sentence(b.get("beat", ""), title, audience)}
            for i, b in enumerate(beats)
        ],
        "scenes": scenes,
        "ending": {
            "text": last["narration"]["text"],
            "call_to_action": (
                f"Tell {audience} what to do next regarding {title}."
                if last["narrative_purpose"] in {"call_to_action", "resolution",
                                                 "payoff", "conclusion", "quiz_recap"}
                else last["narration"]["text"]),
        },
        "estimated_duration_seconds": round(sum(s["estimated_duration_seconds"] for s in scenes), 1),
    }
    return {"script": script}
