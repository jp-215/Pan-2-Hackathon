import json

from application_layer.pipeline import simulate_branch
from application_layer.prompts import CLIP_SECONDS, build_captions, render_fallback_caption
from application_layer.species import load_species

ENTRY_KEYS = {"type", "original_prompt", "refined_prompt", "negative_prompt",
              "duration_sec", "relative_path"}
REFINED_KEYS = {"video_style", "lighting", "perspective_view", "subjects_lifecycle",
                "init_frame_visual_description", "events", "quality"}


def captions(branch="selfie"):
    species = load_species("monk_seal")
    result = simulate_branch(species, branch, seed=42)
    return build_captions(result, species), species


def test_entries_match_pan2_examples_format():
    caps, _ = captions()
    for entry in caps["clips"] + [caps["aftermath"]]:
        assert ENTRY_KEYS <= set(entry.keys())
        refined = json.loads(entry["refined_prompt"])
        assert set(refined.keys()) == REFINED_KEYS
        negative = json.loads(entry["negative_prompt"])
        assert set(negative.keys()) == REFINED_KEYS
        for ev in refined["events"]:
            assert {"event_index", "time_range_sec", "event_description",
                    "camera_motion", "contained_actions"} <= set(ev.keys())


def test_chaining_types_and_durations():
    caps, _ = captions()
    clips = caps["clips"]
    assert len(clips) <= 3  # + aftermath stays within the 4-clip chain cap
    assert clips[0]["type"] == "t2v"
    assert all(c["type"] == "i2v" for c in clips[1:])
    assert all(c["duration_sec"] <= 20.0 for c in clips)
    assert sum(c["duration_sec"] for c in clips) == 30.0


def test_scene_and_camera_fixed_across_branches():
    (a, sa), (b, _) = captions("respect"), captions("touch_dog")
    ra = json.loads(a["clips"][0]["refined_prompt"])
    rb = json.loads(b["clips"][0]["refined_prompt"])
    assert ra["perspective_view"] == rb["perspective_view"]
    assert ra["video_style"] == rb["video_style"]
    assert ra["lighting"] == rb["lighting"]
    assert sa.scene_description in a["clips"][0]["original_prompt"]


def test_timeline_lines_in_plain_caption():
    caps, _ = captions("touch_dog")
    text = caps["clips"][0]["original_prompt"]
    assert "Timeline (10 seconds):" in text
    assert "[8.0s] The beachgoer unclips the dog's leash" in text
    assert text.strip().splitlines()[-1].startswith("End state:")


def test_events_cover_full_clip():
    caps, _ = captions("mom_pup")
    for clip in caps["clips"]:
        events = json.loads(clip["refined_prompt"])["events"]
        assert events[0]["time_range_sec"].startswith("0 to")
        assert events[-1]["time_range_sec"].endswith(f"to {clip['duration_sec']:g}")
        assert len(events) <= 4


def test_fallback_caption_is_tame():
    species = load_species("monk_seal")
    fb = render_fallback_caption(species, 1)
    assert fb["_fallback"]
    assert species.fallback_scene in fb["original_prompt"]
