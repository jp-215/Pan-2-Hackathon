"""Species habitat-preview clips: one ambient 10 s render per species.

Selecting a species in the UI can trigger a single Reactor render of the
animal behaving naturally in its habitat (no visitor, no scenario) so the
page shows the species instead of a wall of text. One clip per species,
seed 42 like everything else, cached forever by pan2_client's request-marker
cache under out/previews/<species_id>/ — re-selecting a species never spends
render capacity again. This is NOT a sim branch: no timeline, no monitor,
no enforcement. The clip chain rule (≤4) is untouched; previews are single
clips.
"""

from __future__ import annotations

import json
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Optional

from .pipeline import OUT_DIR
from .prompts import PERSPECTIVE, QUALITY, VIDEO_STYLE, _negative_prompt
from .species import SpeciesProfile
from .species_gen import ensure_species

PREVIEWS_DIR = OUT_DIR / "previews"


def preview_caption(species: SpeciesProfile) -> dict:
    """Ambient t2v caption: the animal at rest in its habitat, briefly alert,
    settling again. Built from the same profile fields the sim clips use."""
    visuals = species.behavior_visuals
    narration = (
        f"{species.scene_description} {species.animal_appearance} "
        f"The {species.animal_noun} {visuals['resting']}. Midway it {visuals['alert']}, "
        f"then relaxes and {visuals['resting']}. No people are present. "
        f"{species.lighting}"
    )
    refined = {
        "video_style": VIDEO_STYLE,
        "lighting": species.lighting,
        "perspective_view": PERSPECTIVE,
        "subjects_lifecycle": [{
            "subject_id": "animal_0",
            "subject_description": species.animal_appearance,
            "enter_time_sec": 0, "exit_time_sec": 10,
        }],
        "init_frame_visual_description": (
            f"A wide documentary establishing shot. {species.scene_description} "
            f"The {species.animal_noun} rests in the mid-ground. No people anywhere."),
        "events": [{
            "event_index": 0, "time_range_sec": "0 to 10",
            "event_description": narration,
            "camera_motion": [{"time_range_sec": "0 to 10", "camera_motion": ["slow push in"]}],
            "contained_actions": [
                {"time_range_sec": "0 to 5", "action": f"The {species.animal_noun} {visuals['resting']}."},
                {"time_range_sec": "5 to 7", "action": f"The {species.animal_noun} {visuals['alert']}."},
                {"time_range_sec": "7 to 10", "action": f"The {species.animal_noun} settles again."},
            ],
        }],
        "quality": QUALITY,
    }
    return {
        "type": "t2v",
        "original_prompt": narration,
        "refined_prompt": json.dumps(refined),
        "negative_prompt": _negative_prompt(1, 10.0) + ", people, humans, person",
        "duration_sec": 10.0,
        "relative_path": "preview.mp4",
    }


def preview_paths(species_id: str) -> tuple[Path, Path]:
    out_dir = PREVIEWS_DIR / species_id
    return out_dir / "preview.mp4", out_dir / "preview.rendered.json"


def preview_state(species_id: str) -> dict:
    """Disk truth for one species' preview (job state is layered on by the handler)."""
    video, marker = preview_paths(species_id)
    if video.exists() and marker.exists():
        renderer = json.loads(marker.read_text()).get("model", "unknown")
        return {"species_id": species_id, "status": "ready",
                "video": str(video.relative_to(OUT_DIR.parent)), "renderer": renderer}
    return {"species_id": species_id, "status": "none", "video": None, "renderer": None}


def _render_mock(species: SpeciesProfile, entry: dict, out_dir: Path) -> Path:
    """Schematic stand-in when hosted rendering is unavailable: a watermarked
    title card clip (the sim-timeline mock renderer needs a sim result, which
    previews don't have)."""
    import time as _time

    from PIL import Image, ImageDraw

    from .mock_renderer import FPS, H, W, _encode, _font

    SECONDS = 4

    def frames():
        for i in range(FPS * SECONDS):
            img = Image.new("RGB", (W, H), (18, 46, 56))
            d = ImageDraw.Draw(img)
            d.text((24, 110), species.name, font=_font(30), fill=(235, 245, 245))
            d.text((24, 160), "HABITAT PREVIEW — SIM PREVIS (not a hosted render)",
                   font=_font(14), fill=(160, 200, 200))
            d.text((24, 190), entry["original_prompt"][:90] + "…", font=_font(12),
                   fill=(120, 170, 170))
            d.ellipse((W - 90 + (i % 12), 250, W - 40 + (i % 12), 300), outline=(235, 245, 245), width=3)
            yield img

    dest = out_dir / entry["relative_path"]
    out_dir.mkdir(parents=True, exist_ok=True)
    video = _encode(dest, frames())
    (out_dir / "preview.rendered.json").write_text(json.dumps(
        {"model": "mock_previs", "ts": _time.time(), "bytes": video.stat().st_size}))
    (out_dir / "preview.request.json").write_text(json.dumps(
        {k: v for k, v in entry.items() if not k.startswith("_")}, indent=2))
    return video


def render_preview(species_id: str, mock: bool = False) -> dict:
    """Render (or reuse from cache) the ambient preview clip. Blocking; run it
    on a worker thread. May generate the species profile first (IFAW animals)."""
    from .pan2_client import Pan2Client

    species = ensure_species(species_id)
    entry = preview_caption(species)
    out_dir = PREVIEWS_DIR / species_id
    if mock:
        _render_mock(species, entry, out_dir)
    else:
        if Pan2Client().generate(entry, out_dir) is None:
            raise RuntimeError("preview render produced no video")
    return preview_state(species_id)


# -- tiny job layer (previews are not runs: no persistence, no monitor) --------

_jobs: dict[str, dict] = {}   # species_id -> {"status": "running"|"error", "error"?}
_jobs_lock = threading.Lock()
_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="preview")


def job_state(species_id: str) -> Optional[dict]:
    with _jobs_lock:
        return _jobs.get(species_id)


def submit_preview(species_id: str, mock: bool = False) -> dict:
    """Idempotent: an already-rendered preview or in-flight job is returned as-is.
    Exception: a hosted (non-mock) request upgrades an existing mock preview."""
    state = preview_state(species_id)
    if state["status"] == "ready" and not (not mock and state["renderer"] == "mock_previs"):
        return state
    with _jobs_lock:
        job = _jobs.get(species_id)
        if job and job["status"] == "running":
            return {"species_id": species_id, "status": "running", "video": None, "renderer": None}
        _jobs[species_id] = {"status": "running"}

    def work() -> None:
        try:
            render_preview(species_id, mock=mock)
            with _jobs_lock:
                _jobs.pop(species_id, None)   # disk is now the source of truth
        except Exception as e:
            with _jobs_lock:
                _jobs[species_id] = {"status": "error", "error": str(e)}

    _pool.submit(work)
    return {"species_id": species_id, "status": "running", "video": None, "renderer": None}
