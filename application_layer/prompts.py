"""Sim -> PAN 2 captions. ALL caption-format knowledge lives in this module so it
is easy to adapt when the hosted API's exact expectations are known.

Output entries match inference/prompts/examples.json in github.com/ifm-ai/PAN2:
{type, original_prompt, refined_prompt (JSON string), negative_prompt (JSON
string), duration_sec, relative_path, image_path (i2v only)} where
refined_prompt has keys video_style, lighting, perspective_view,
subjects_lifecycle, init_frame_visual_description, events, quality.
"""

from __future__ import annotations

import json
from pathlib import Path

from .species import SpeciesProfile

CLIP_SECONDS = 10.0
MAX_CLIPS = 3  # plus 1 aftermath clip keeps chains at <= 4 (plan-error compounding)

# Fixed across every branch so branches are visually comparable.
VIDEO_STYLE = ("Photorealistic wildlife documentary footage in one uninterrupted "
               "continuous shot, natural color, handheld-free stability.")
PERSPECTIVE = ("Static wide side shot at eye level from a fixed position, with the "
               "person and the animal both in frame throughout. The camera does not move.")
QUALITY = {
    "video_quality": ("Sharp, natural documentary detail; stable exposure; realistic "
                      "motion of people and animal."),
    "text_logos_overlays": None,
    "artifacts": None,
}
CAMERA_STATIC = [{"time_range_sec": None, "camera_motion": ["static"]}]  # range filled per event

_NEGATIVE_TEMPLATE_PATH = Path(__file__).resolve().parent.parent / "data" / "negative_prompt.json"


def _state_at(result: dict, t: float) -> dict:
    row = result["timeline"][0]
    for r in result["timeline"]:
        if r["t"] <= t:
            row = r
        else:
            break
    return row


def _subjects(species: SpeciesProfile, result: dict, ranger_in_clip: bool) -> list[dict]:
    subs = [
        {
            "subject_id": "<|Subject1|>",
            "display_name": f"The {species.visitor_noun}",
            "subject_attribute": ("An adult in casual beach clothes — shorts, t-shirt, sun hat — "
                                  "carrying a phone" + (", with a medium-sized brown dog on a leash"
                                                        if result["has_dog"] else "")),
        },
        {
            "subject_id": "<|Subject2|>",
            "display_name": f"The {species.animal_noun}",
            "subject_attribute": species.animal_appearance,
        },
    ]
    next_id = 3
    if result["has_dog"]:
        subs.append({
            "subject_id": f"<|Subject{next_id}|>",
            "display_name": "The dog",
            "subject_attribute": "A medium-sized brown dog, initially on a leash held by the visitor.",
        })
        next_id += 1
    if result["has_pup"] and species.pup_appearance:
        subs.append({
            "subject_id": f"<|Subject{next_id}|>",
            "display_name": "The pup",
            "subject_attribute": species.pup_appearance,
        })
        next_id += 1
    if ranger_in_clip:
        subs.append({
            "subject_id": f"<|Subject{next_id}|>",
            "display_name": "The ranger",
            "subject_attribute": "A uniformed wildlife ranger in khaki with a radio.",
        })
    return subs


def _negative_prompt(n_subjects: int, duration: float) -> str:
    with open(_NEGATIVE_TEMPLATE_PATH) as f:
        neg = json.load(f)
    base_subject = neg["subjects_lifecycle"][0]
    neg["subjects_lifecycle"] = [
        {**base_subject, "subject_id": f"<|Subject{i + 1}|>"} for i in range(n_subjects)
    ]
    rng = f"0 to {duration:g}"
    for ev in neg["events"]:
        ev["time_range_sec"] = rng
        for cm in ev.get("camera_motion", []):
            cm["time_range_sec"] = rng
        for ca in ev.get("contained_actions", []):
            ca["time_range_sec"] = rng
            ca["action"] = ca["action"].replace("<|Subject1|>", "Any subject")
    return json.dumps(neg)


def _scene_sentence(species: SpeciesProfile, state: dict, result: dict) -> str:
    """One sentence describing the frozen scene at a moment (used for init frames)."""
    visuals = species.behavior_visuals[state["behavior"]]
    # The species' full layout line only fits the true starting frame; later
    # moments reuse the camera position without the stale starting distances.
    layout = (species.init_frame if state["t"] == 0.0
              else "The same wide, eye-level view of the scene from the same camera position.")
    parts = [layout]
    parts.append(f"The {species.animal_noun} {visuals}.")
    if state["behavior"] != "left_scene":
        parts.append(
            f"The {species.visitor_noun} is about {max(state['visitor_distance_m'], 1):.0f} metres "
            f"from the {species.animal_noun}."
        )
    if result["has_pup"] and species.pup_appearance:
        parts.append(species.pup_appearance)
    if result["has_dog"]:
        dd = state.get("dog_distance_m")
        parts.append(
            "The dog strains on its leash beside the visitor." if dd is None
            else f"The loose dog is about {max(dd, 1):.0f} metres from the {species.animal_noun}."
        )
    if state["crowd"] > 0:
        parts.append(f"A loose group of {state['crowd']} onlookers stands behind the {species.visitor_noun}.")
    return " ".join(parts)


def _clip_events(result: dict, species: SpeciesProfile, start: float, end: float) -> list[dict]:
    """Convert sim events inside [start, end) into PAN 2 event blocks with
    clip-relative time ranges. Always covers the full clip duration."""
    sim_events = [e for e in result["events"] if start <= e["t"] < end]
    duration = end - start

    # Build segments between event times so descriptions cover the whole clip.
    cut_times = sorted({0.0} | {round(e["t"] - start, 1) for e in sim_events} | {duration})
    events = []
    for i in range(len(cut_times) - 1):
        seg_start, seg_end = cut_times[i], cut_times[i + 1]
        if seg_end - seg_start < 0.4 and i < len(cut_times) - 2:
            cut_times[i + 1] = seg_start  # merge ultra-short segments
            continue
        at = [e for e in sim_events if abs((e["t"] - start) - seg_start) < 0.26]
        state = _state_at(result, start + seg_start + 0.1)
        if at:
            desc = " ".join(e["text"] for e in at)
        else:
            desc = _ongoing_description(species, state, result)
        actions = [
            {"time_range_sec": f"{seg_start:g} to {min(seg_start + 2.0, seg_end):g}",
             "action": _tag_actors(e["text"], species, result)}
            for e in at if e["type"] == "human_action"
        ]
        events.append({
            "event_index": len(events),
            "time_range_sec": f"{seg_start:g} to {seg_end:g}",
            "event_description": desc,
            "camera_motion": [{"time_range_sec": f"{seg_start:g} to {seg_end:g}",
                               "camera_motion": ["static"]}],
            "contained_actions": actions or [
                {"time_range_sec": f"{seg_start:g} to {seg_end:g}",
                 "action": _tag_actors(desc, species, result)}
            ],
        })
    # Merge down to at most 4 events to keep captions compact.
    while len(events) > 4:
        a, b = events[-2], events[-1]
        a["time_range_sec"] = a["time_range_sec"].split(" to ")[0] + " to " + b["time_range_sec"].split(" to ")[1]
        a["event_description"] += " " + b["event_description"]
        a["contained_actions"] += b["contained_actions"]
        events = events[:-1]
    for idx, ev in enumerate(events):
        ev["event_index"] = idx
    return events


def _ongoing_description(species: SpeciesProfile, state: dict, result: dict) -> str:
    noun = species.animal_noun
    vis = species.visitor_noun
    action = state["visitor_action"]
    if state["behavior"] == "left_scene":
        human = f"The {vis} stands looking at the empty spot where the {noun} was."
    elif action == "approach":
        human = f"The {vis} keeps walking toward the {noun}, now about {max(state['visitor_distance_m'],1):.0f} metres away."
    elif action == "retreat":
        human = f"The {vis} keeps backing away from the {noun}."
    else:
        human = f"The {vis} stands still, watching the {noun} from about {max(state['visitor_distance_m'],1):.0f} metres."
    animal = f"The {noun} {species.behavior_visuals[state['behavior']]}."
    return f"{human} {animal}"


def _tag_actors(text: str, species: SpeciesProfile, result: dict) -> str:
    out = text.replace(f"The {species.visitor_noun}", "<|Subject1|>")
    out = out.replace(f"the {species.animal_noun}", "<|Subject2|>")
    out = out.replace(f"The {species.animal_noun}", "<|Subject2|>")
    if result["has_dog"]:
        out = out.replace("the dog", "<|Subject3|>").replace("The dog", "<|Subject3|>")
    return out


def _original_prompt(species: SpeciesProfile, result: dict, start: float, end: float) -> str:
    """Plain-text caption: scene -> fixed camera -> actor states -> timeline -> end state."""
    state0 = _state_at(result, start)
    state1 = _state_at(result, end - 0.1)
    lines = [
        f"{species.scene_description}",
        PERSPECTIVE + " Photorealistic documentary.",
        _scene_sentence(species, state0, result),
        f"Timeline ({end - start:g} seconds):",
    ]
    for e in result["events"]:
        if start <= e["t"] < end:
            lines.append(f"[{e['t'] - start:.1f}s] {e['text']}")
    lines.append(f"End state: {_scene_sentence(species, state1, result)}")
    return "\n".join(lines)


def render_caption(result: dict, species: SpeciesProfile, clip_index: int) -> dict:
    """THE single caption-rendering function: one PAN 2 request entry for one clip."""
    start = clip_index * CLIP_SECONDS
    end = min(start + CLIP_SECONDS, result["sim_seconds"])
    duration = end - start
    state0 = _state_at(result, start)
    state1 = _state_at(result, end - 0.1)

    ranger_in_clip = any(
        e["type"] == "ranger" and e["actor"] == "ranger" and start <= e["t"] < end
        for e in result["events"]
    )
    subjects = _subjects(species, result, ranger_in_clip)

    refined = {
        "video_style": VIDEO_STYLE,
        "lighting": species.lighting,
        "perspective_view": PERSPECTIVE,
        "subjects_lifecycle": subjects,
        "init_frame_visual_description": _scene_sentence(species, state0, result),
        "events": _clip_events(result, species, start, end),
        "quality": QUALITY,
    }

    entry = {
        "type": "t2v" if clip_index == 0 else "i2v",
        "original_prompt": _original_prompt(species, result, start, end),
        "refined_prompt": json.dumps(refined),
        "negative_prompt": _negative_prompt(len(subjects), duration),
        "duration_sec": duration,
        "relative_path": f"clip_{clip_index:02d}.mp4",
        # Pipeline metadata (stripped before submission by the client):
        "_clip_index": clip_index,
        "_clip_start": start,
        "_clip_end": end,
        "_end_state": {**state1, "ranger_in_clip": ranger_in_clip},
    }
    if clip_index > 0:
        entry["image_path"] = None  # filled with the previous clip's last frame at render time
    return entry


def render_aftermath_caption(result: dict, species: SpeciesProfile) -> dict:
    """The 'hours later' clip: one short scene chosen from the sim outcome."""
    fled = result["final"]["behavior"] in ("fleeing", "left_scene")
    if fled and result["final"]["ranger_reported"]:
        scene = (f"{species.scene_description} Hours later: the spot where the {species.animal_noun} "
                 "rested is empty. A uniformed ranger hammers a small protective-area sign into the "
                 "sand and strings a line of small flags around the spot.")
        subjects = [{"subject_id": "<|Subject1|>", "display_name": "The ranger",
                     "subject_attribute": "A uniformed wildlife ranger in khaki with a radio."}]
        events = [{
            "event_index": 0, "time_range_sec": "0 to 10",
            "event_description": "The ranger plants the sign, steps back, and looks out at the water.",
            "camera_motion": [{"time_range_sec": "0 to 10", "camera_motion": ["static"]}],
            "contained_actions": [{"time_range_sec": "0 to 8",
                                   "action": "<|Subject1|> plants a protective sign in the sand and steps back."}],
        }]
    elif fled:
        scene = (f"{species.scene_description} Hours later: the beach is empty where the "
                 f"{species.animal_noun} rested; only a drag mark in the sand leads to the water.")
        subjects = []
        events = [{
            "event_index": 0, "time_range_sec": "0 to 10",
            "event_description": "The empty beach. Gentle surf. The drag mark slowly fades as waves reach it.",
            "camera_motion": [{"time_range_sec": "0 to 10", "camera_motion": ["static"]}],
            "contained_actions": [{"time_range_sec": "0 to 10", "action": "Waves wash the sand; nothing else moves."}],
        }]
    else:
        scene = (f"{species.scene_description} Hours later: the {species.animal_noun} "
                 f"{species.behavior_visuals['resting']}, undisturbed.")
        subjects = [{"subject_id": "<|Subject1|>", "display_name": f"The {species.animal_noun}",
                     "subject_attribute": species.animal_appearance}]
        events = [{
            "event_index": 0, "time_range_sec": "0 to 10",
            "event_description": f"The {species.animal_noun} rests peacefully; small waves wash in.",
            "camera_motion": [{"time_range_sec": "0 to 10", "camera_motion": ["static"]}],
            "contained_actions": [{"time_range_sec": "0 to 10", "action": "<|Subject1|> rests, breathing slowly."}],
        }]

    refined = {
        "video_style": VIDEO_STYLE,
        "lighting": species.lighting,
        "perspective_view": PERSPECTIVE,
        "subjects_lifecycle": subjects,
        "init_frame_visual_description": scene,
        "events": events,
        "quality": QUALITY,
    }
    return {
        "type": "t2v",
        "original_prompt": scene,
        "refined_prompt": json.dumps(refined),
        "negative_prompt": _negative_prompt(max(len(subjects), 1), 10.0),
        "duration_sec": 10.0,
        "relative_path": "aftermath.mp4",
        "_clip_index": "aftermath",
        "_end_state": None,
    }


def render_fallback_caption(species: SpeciesProfile, clip_index) -> dict:
    """Toned-down caption used when the PAN 2 safety checker blocks a prompt."""
    refined = {
        "video_style": VIDEO_STYLE,
        "lighting": species.lighting,
        "perspective_view": PERSPECTIVE,
        "subjects_lifecycle": [],
        "init_frame_visual_description": species.fallback_scene,
        "events": [{
            "event_index": 0, "time_range_sec": "0 to 10",
            "event_description": species.fallback_scene,
            "camera_motion": [{"time_range_sec": "0 to 10", "camera_motion": ["static"]}],
            "contained_actions": [{"time_range_sec": "0 to 10", "action": "The scene stays calm."}],
        }],
        "quality": QUALITY,
    }
    name = clip_index if isinstance(clip_index, str) else f"{clip_index:02d}"
    return {
        "type": "t2v",
        "original_prompt": species.fallback_scene,
        "refined_prompt": json.dumps(refined),
        "negative_prompt": _negative_prompt(1, 10.0),
        "duration_sec": 10.0,
        "relative_path": f"clip_{name}_fallback.mp4",
        "_clip_index": clip_index,
        "_fallback": True,
        "_end_state": None,
    }


def build_captions(result: dict, species: SpeciesProfile) -> dict:
    """All captions for one branch: chained clips (seconds) + aftermath (hours)."""
    n_clips = min(MAX_CLIPS, int(result["sim_seconds"] // CLIP_SECONDS))
    return {
        "clips": [render_caption(result, species, i) for i in range(n_clips)],
        "aftermath": render_aftermath_caption(result, species),
    }
