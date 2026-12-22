"""Monitor: checks that each rendered clip matches what the SIM says happened.
The sim is the source of truth — a drifting clip is regenerated, never believed.

After each clip we sample ~3 frames near the end and ask a vision LLM a
checklist built from the sim state at the end of the clip. If no Anthropic
credentials are set, the checklist is emitted unscored.
"""

from __future__ import annotations

import base64
import json
import os
import subprocess
from pathlib import Path
from typing import Optional

from pydantic import BaseModel

from .media import ffmpeg
from .species import SpeciesProfile

MAX_REGENERATIONS = 2


def build_checklist(end_state: dict, species: SpeciesProfile, result: dict) -> list[dict]:
    """Yes/no questions derived from the sim state at the end of a clip."""
    behavior = end_state["behavior"]
    checks = [
        {"id": "animal_present",
         "question": f"Is a {species.animal_noun} visible in the frames?",
         "expected": behavior != "left_scene"},
        {"id": "behavior_matches",
         "question": (f"Does the {species.animal_noun}'s behaviour match this description: "
                      f"\"{species.behavior_visuals[behavior]}\"?"),
         "expected": True},
    ]
    if behavior != "left_scene":
        d = max(end_state["visitor_distance_m"], 1.0)
        checks.append({
            "id": "distance_about_right",
            "question": (f"Is the person roughly {d:.0f} metres from the {species.animal_noun} "
                         f"(anywhere between {d * 0.5:.0f} and {d * 1.5:.0f} metres counts as yes)?"),
            "expected": True})
    checks.append({"id": "dog_present", "question": "Is there a dog in the frames?",
                   "expected": bool(result["has_dog"])})
    crowd = end_state["crowd"]
    if crowd > 0:
        checks.append({"id": "crowd_about_right",
                       "question": f"Is there a group of roughly {crowd} onlookers (half to double that counts as yes)?",
                       "expected": True})
    else:
        checks.append({"id": "no_crowd", "question": "Is the scene free of a gathered crowd of onlookers?",
                       "expected": True})
    checks.append({"id": "ranger_present", "question": "Is a uniformed ranger visible?",
                   "expected": bool(end_state.get("ranger_in_clip"))})
    return checks


def sample_frames(video_path: Path, n: int = 3) -> list[bytes]:
    """Sample n JPEG frames near the end of the clip via ffmpeg."""
    frames = []
    for i in range(n):
        offset = 0.4 + i * 1.2  # seconds from the end: 0.4, 1.6, 2.8
        out = video_path.with_suffix(f".monitor{i}.jpg")
        subprocess.run(
            [ffmpeg(), "-y", "-loglevel", "error", "-sseof", f"-{offset}", "-i", str(video_path),
             "-frames:v", "1", "-q:v", "4", "-update", "1", str(out)],
            check=True,
        )
        frames.append(out.read_bytes())
        out.unlink(missing_ok=True)
    return frames


class ChecklistAnswer(BaseModel):
    id: str
    answer: bool
    note: str


class ChecklistResult(BaseModel):
    answers: list[ChecklistAnswer]


def score_checklist(frames: list[bytes], checklist: list[dict], model: Optional[str] = None) -> Optional[dict]:
    """Ask a vision LLM the checklist. Returns None if no credentials are usable."""
    import anthropic

    model = model or os.environ.get("WHATIF_LLM_MODEL", "claude-opus-5")
    content: list[dict] = [
        {"type": "image",
         "source": {"type": "base64", "media_type": "image/jpeg",
                    "data": base64.standard_b64encode(fr).decode()}}
        for fr in frames
    ]
    questions = "\n".join(f"- id={c['id']}: {c['question']}" for c in checklist)
    content.append({"type": "text", "text":
                    "These frames are from the end of a generated wildlife video. Answer each "
                    f"question with a boolean and a short note:\n{questions}"})
    try:
        client = anthropic.Anthropic()
        response = client.messages.parse(
            model=model,
            max_tokens=2000,
            messages=[{"role": "user", "content": content}],
            output_format=ChecklistResult,
        )
    except (anthropic.AuthenticationError, TypeError):
        # TypeError: the SDK's "could not resolve authentication method" error.
        return None
    answers = {a.id: a for a in response.parsed_output.answers}
    items, ok = [], True
    for c in checklist:
        a = answers.get(c["id"])
        match = a is not None and a.answer == c["expected"]
        ok = ok and match
        items.append({**c, "answer": a.answer if a else None,
                      "note": a.note if a else "unanswered", "match": match})
    return {"scored": True, "pass": ok, "items": items}


def check_clip(video_path: Optional[Path], end_state: Optional[dict],
               species: SpeciesProfile, result: dict) -> dict:
    """Monitor verdict for one clip. Unscored when there's no video (dry-run),
    no end-state expectation (aftermath/fallback), or no vision-LLM key."""
    if end_state is None:
        return {"scored": False, "reason": "no sim expectation for this clip"}
    checklist = build_checklist(end_state, species, result)
    if video_path is None or not Path(video_path).exists():
        return {"scored": False, "reason": "no video (dry-run)", "checklist": checklist}
    try:
        frames = sample_frames(Path(video_path))
    except (subprocess.CalledProcessError, FileNotFoundError) as e:
        return {"scored": False, "reason": f"frame sampling failed: {e}", "checklist": checklist}
    scored = score_checklist(frames, checklist)
    if scored is None:
        return {"scored": False, "reason": "no vision LLM credentials", "checklist": checklist}
    return scored


def verify_chain(client, entries: list[dict], chain_results: list[dict], out_dir: Path,
                 species: SpeciesProfile, result: dict) -> list[dict]:
    """Verify each rendered clip; regenerate a drifting clip up to
    MAX_REGENERATIONS times, then mark it 'unverified'."""
    verdicts = []
    for entry, cr in zip(entries, chain_results):
        video = Path(cr["video"]) if cr["video"] else None
        verdict = check_clip(video, entry.get("_end_state"), species, result)
        attempts = 0
        while verdict.get("scored") and not verdict.get("pass") and attempts < MAX_REGENERATIONS:
            attempts += 1
            try:
                video = client.generate(entry, out_dir)
                cr["video"] = str(video)
            except Exception as e:  # keep the last good clip on regen failure
                verdict["regen_error"] = str(e)
                break
            verdict = check_clip(video, entry.get("_end_state"), species, result)
        status = ("verified" if verdict.get("pass")
                  else "unverified" if verdict.get("scored")
                  else "unscored")
        verdicts.append({"clip": cr["entry"], "status": status,
                         "regenerations": attempts, "verdict": verdict})
    return verdicts
