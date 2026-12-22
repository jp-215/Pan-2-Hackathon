"""Blind audit: random encounter -> video -> blind vision agents -> scored
against the sim's ground truth.

The roles are deliberate:
  * The SIM decides what happened (a seeded random scenario). It is the ground
    truth, exactly as everywhere else in this project.
  * The VIDEO is rendered from the sim (and fidelity-checked by monitor.py).
  * The AGENTS are blind: they get timestamped frames plus the species name —
    never the plan, the timeline, or the rule outcome. They report what the
    person did, how the animal behaved and what the scene shows.
  * The SAME deterministic rule engine (assess_compliance) is applied to the
    agents' observations and to the ground truth, so the verdicts are compared
    like for like. No LLM decides legality, and no LLM produces a fine amount:
    fines come only from sourced `penalties` in data/species/*.json.

Outcomes are always worded "potential" — this is not legal advice.
"""

from __future__ import annotations

import base64
import json
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from random import Random
from typing import Callable, Literal, Optional

from pydantic import BaseModel, Field

from .config import from_root
from .media import duration_s, ffmpeg
from .prompts import CLIP_SECONDS
from .sim import MODELLING_ASSUMPTIONS, SIM_SECONDS
from .species import SpeciesProfile

ACTIONS = ["observe", "approach", "retreat", "selfie", "touch", "feed",
           "dog_off_leash", "drone", "play_music"]
BEHAVIORS = ["resting", "alert", "moving_away", "fleeing", "defensive", "left_scene"]
REACTED = {"alert", "moving_away", "fleeing", "defensive", "left_scene"}

# MODELLING ASSUMPTIONS for the audit itself (badged in the UI like the sim's).
AUDIT_ASSUMPTIONS: dict[str, dict] = {
    "audit_sample_every_s": {"value": 2.0, "note": "Agents see one frame every 2 s of sim time (15 frames for a 30 s encounter)."},
    "audit_frame_width_px": {"value": 768, "note": "Frames are downscaled to this width before the vision agents see them."},
    "audit_distance_tolerance": {"value": 0.5, "note": "A distance estimate within ±50% of the true distance counts as correct (same tolerance as the monitor)."},
    "audit_violation_time_tolerance_s": {"value": 4.0, "note": "A detected violation matches a true one if their time spans overlap within this slack."},
    "audit_dog_harass_m": {"value": 2.0, "note": "A loose dog within this distance of the animal counts as dog harassment (ground truth)."},
    "random_scenario_pup_p": {"value": 0.2, "note": "Chance a random encounter features a mother with a pup (when the species has a pup rule)."},
    "random_scenario_dog_p": {"value": 0.25, "note": "Chance the random visitor brings a dog."},
    "random_scenario_group_p": {"value": 0.3, "note": "Chance the random visitor arrives with friends (2–6)."},
}

DISCLAIMER = "Potential outcomes only; this is not legal advice."


# ---------------------------------------------------------------------------
# 1. Random encounter (hidden from the agents)
# ---------------------------------------------------------------------------

def random_scenario(species: SpeciesProfile, seed: int) -> dict:
    """A seeded random visitor plan in the sim's action vocabulary.

    Same species + seed -> same scenario (so the hosted render is cached).
    Spans the whole range from respectful to illegal: the first approach goes
    to a legal, a breaching or an arm's-reach distance with equal odds.
    """
    rng = Random(f"audit:{species.id}:{seed}")
    a = AUDIT_ASSUMPTIONS
    has_pup = species.mother_pup_rule is not None and rng.random() < a["random_scenario_pup_p"]["value"]
    has_dog = rng.random() < a["random_scenario_dog_p"]["value"]
    group = rng.randint(2, 6) if rng.random() < a["random_scenario_group_p"]["value"] else 0

    start = species.start_distance_m
    buffer_m = species.rule_for(has_pup).min_distance_m

    style = rng.choice(["legal", "breach", "contact"])
    if style == "legal":
        lo, hi = buffer_m * 1.1, min(buffer_m * 1.8, start - 1)
        # Too little room to approach legally (e.g. start barely outside the
        # buffer): a legal visitor just stays roughly where they are.
        target = rng.uniform(lo, hi) if lo < hi else start - 1
    elif style == "contact":
        target = rng.uniform(0.6, 1.0)
    else:
        target = rng.uniform(max(1.5, buffer_m * 0.25), max(2.0, min(buffer_m * 0.9, start - 2)))
    target = round(min(target, start - 1.0), 1)
    speed = round(rng.choice([1.4, 1.4, 2.2, 3.5]), 1)

    plan = [{"t": 0.0, "action": "approach", "params": {"target_m": target, "speed": speed}}]
    t = max(4.0, round((start - target) / speed, 1) + 1.0)

    # Follow-ups: what makes sense at this distance, chosen at random.
    close = target <= 1.0
    pool = ["observe", "selfie", "selfie", "feed", "drone", "play_music", "retreat"]
    if close:
        pool += ["touch", "touch"]
    if has_dog:
        pool += ["dog_off_leash", "dog_off_leash"]
    used: set[str] = set()
    for _ in range(rng.randint(1, 3)):
        if t > SIM_SECONDS - 4:
            break
        choices = [p for p in pool if p not in used or p == "selfie"]
        action = rng.choice(choices)
        used.add(action)
        params = {}
        if action == "retreat":
            params = {"target_m": round(start, 1)}
        plan.append({"t": round(t, 1), "action": action, "params": params})
        if action == "retreat":
            break
        t += rng.uniform(3.0, 7.0)

    return {"plan": plan, "has_pup": has_pup, "has_dog": has_dog, "group_size": group}


# ---------------------------------------------------------------------------
# 2. Ground truth at the sampled times (from the sim timeline)
# ---------------------------------------------------------------------------

def sample_times(sim_seconds: float = SIM_SECONDS) -> list[float]:
    step = AUDIT_ASSUMPTIONS["audit_sample_every_s"]["value"]
    n = int(sim_seconds // step)
    return [round(step / 2 + i * step, 2) for i in range(n)]


def _row_at(result: dict, t: float) -> dict:
    rows = result["timeline"]
    return min(rows, key=lambda r: abs(r["t"] - t))


def ground_truth(result: dict, times: list[float]) -> list[dict]:
    """Per-sample truth in the SAME shape the agents report."""
    plan = result["plan"]
    reach = MODELLING_ASSUMPTIONS["touch_reach_m"]["value"]
    dog_m = AUDIT_ASSUMPTIONS["audit_dog_harass_m"]["value"]
    track = []
    for t in times:
        row = _row_at(result, t)
        started = {a["action"] for a in plan if a["t"] <= t}
        visible = row["behavior"] != "left_scene"
        action = row["visitor_action"]
        track.append({
            "t": t,
            "animal_visible": visible,
            "behavior": row["behavior"],
            "action": action,
            "distance_m": row["visitor_distance_m"] if visible else None,
            "touching": action == "touch" and row["visitor_distance_m"] <= reach + 0.05 and visible,
            "feeding": action == "feed",
            "dog_loose": row["dog_distance_m"] is not None,
            "dog_harassing": row["dog_distance_m"] is not None and row["dog_distance_m"] <= dog_m and visible,
            "drone": "drone" in started,
            "loud_music": "play_music" in started,
            "crowd": row["crowd"],
        })
    return track


# ---------------------------------------------------------------------------
# 3. Frames from the rendered chain, stamped with sim time
# ---------------------------------------------------------------------------

def extract_frames(clips: list[dict], times: list[float]) -> list[dict]:
    """One JPEG per sample time. Clip i covers sim [10i, 10i+10); the clip's
    real duration is mapped linearly onto that window."""
    width = int(AUDIT_ASSUMPTIONS["audit_frame_width_px"]["value"])
    frames = []
    for t in times:
        i = int(t // CLIP_SECONDS)
        if i >= len(clips) or not clips[i].get("video"):
            continue
        video = from_root(clips[i]["video"])
        if not video.exists():
            continue
        offset = (t - i * CLIP_SECONDS) / CLIP_SECONDS * duration_s(video)
        jpg = subprocess.run(
            [ffmpeg(), "-loglevel", "error", "-ss", f"{offset:.2f}", "-i", str(video),
             "-frames:v", "1", "-vf", f"scale={width}:-2", "-q:v", "4", "-f", "image2pipe",
             "-vcodec", "mjpeg", "-"],
            check=True, capture_output=True).stdout
        if jpg:
            frames.append({"t": t, "jpeg": jpg})
    return frames


# ---------------------------------------------------------------------------
# 4. Blind vision agents
# ---------------------------------------------------------------------------

class HumanFrame(BaseModel):
    t: float
    action: Literal["observe", "approach", "retreat", "selfie", "touch", "feed",
                    "dog_off_leash", "drone", "play_music"]
    distance_m: Optional[float] = Field(description="Estimated metres between the main visitor and the animal; null if the animal is not visible")
    touching: bool = Field(description="The visitor is physically touching the animal")
    feeding: bool = Field(description="The visitor is offering or throwing food to the animal")
    dog_loose: bool = Field(description="An off-leash dog is in the scene")
    dog_harassing: bool = Field(description="A dog is right at (within ~2 m of) the animal")
    note: str


class HumanReport(BaseModel):
    frames: list[HumanFrame]
    analysis: str = Field(description="3-5 sentences: how the visitor(s) behaved toward the animal over the whole video")
    kid_summary: str = Field(description="ONE short sentence a 7-year-old understands, describing what happened (no numbers, no jargon)")


class AnimalFrame(BaseModel):
    t: float
    animal_visible: bool
    behavior: Literal["resting", "alert", "moving_away", "fleeing", "defensive", "left_scene"]
    note: str


class AnimalReport(BaseModel):
    frames: list[AnimalFrame]
    analysis: str = Field(description="3-5 sentences: the animal's behavioural response over the whole video, and what it suggests about disturbance")
    kid_summary: str = Field(description="ONE short sentence a 7-year-old understands, describing what happened (no numbers, no jargon)")


class SceneFrame(BaseModel):
    t: float
    crowd: int = Field(description="Number of onlookers besides the main visitor")
    drone: bool = Field(description="A drone is flying in the scene")
    loud_music: bool = Field(description="A speaker / loud music source is visibly present and in use")
    ranger: bool = Field(description="A uniformed ranger or officer is visible")
    visible_text: list[str] = Field(description="Any readable text: signs, notices, markers (empty if none)")


class SceneReport(BaseModel):
    frames: list[SceneFrame]
    analysis: str = Field(description="2-3 sentences on the scene: crowding, equipment, signage, enforcement presence")
    kid_summary: str = Field(description="ONE short sentence a 7-year-old understands, describing what happened (no numbers, no jargon)")


AGENTS: dict[str, dict] = {
    "human": {
        "label": "Human-behaviour agent",
        "schema": HumanReport,
        "task": (
            "You are a wildlife-enforcement video analyst. For EVERY frame, classify what the main "
            "visitor is doing right now using exactly one action label: observe (standing/watching), "
            "approach (moving toward the animal), retreat (moving away), selfie (posing/photographing "
            "close up), touch (reaching for / touching the animal), feed (offering food), dog_off_leash "
            "(releasing or having released a dog), drone (operating a drone), play_music (operating a "
            "loud speaker). Estimate the visitor-to-animal distance in metres using the animal's known "
            "size as a scale reference."),
    },
    "animal": {
        "label": "Animal-behaviour agent",
        "schema": AnimalReport,
        "task": (
            "You are a wildlife behaviour analyst. For EVERY frame, classify the animal's behaviour "
            "with exactly one label: resting (relaxed, still), alert (head up, watching people), "
            "moving_away (deliberately moving off), fleeing (fast escape), defensive (rearing, "
            "vocalising or facing the people to protect itself or young), left_scene (the animal is "
            "no longer in frame)."),
    },
    "scene": {
        "label": "Scene & text agent",
        "schema": SceneReport,
        "task": (
            "You are a scene analyst. For EVERY frame, count onlookers other than the main visitor, "
            "note any drone, loud speaker or uniformed ranger, and transcribe any readable text "
            "(signs, notices, distance markers) exactly as written."),
    },
}


def _run_agent(name: str, frames: list[dict], species: SpeciesProfile, model: str) -> dict:
    import anthropic

    spec = AGENTS[name]
    content: list[dict] = []
    for f in frames:
        content.append({"type": "text", "text": f"Frame at t={f['t']} s:"})
        content.append({"type": "image", "source": {
            "type": "base64", "media_type": "image/jpeg",
            "data": base64.standard_b64encode(f["jpeg"]).decode()}})
    content.append({"type": "text", "text": (
        f"These {len(frames)} frames are in time order from one video of people near a "
        f"{species.name} ({species.animal_noun}). Report one entry per frame, using the frame's t. "
        "Judge only what is visible; do not assume anything happened that you cannot see.")})
    client = anthropic.Anthropic()
    response = client.messages.parse(
        model=model, max_tokens=6000, system=spec["task"],
        messages=[{"role": "user", "content": content}],
        output_format=spec["schema"],
    )
    return response.parsed_output.model_dump()


def run_agents(frames: list[dict], species: SpeciesProfile, model: Optional[str] = None) -> dict:
    """Run the three blind agents in parallel. Each returns {frames, analysis}
    or {error}. They never see the plan, the timeline or the rule."""
    model = model or os.environ.get("WHATIF_LLM_MODEL", "claude-opus-5")

    def one(name: str) -> tuple[str, dict]:
        try:
            return name, _run_agent(name, frames, species, model)
        except Exception as e:  # one failed agent must not sink the others
            return name, {"error": f"{type(e).__name__}: {e}"}

    with ThreadPoolExecutor(max_workers=len(AGENTS)) as pool:
        return dict(pool.map(one, AGENTS))


def merge_observations(times: list[float], agents: dict) -> list[dict]:
    """Fold the three agent reports into per-sample predictions shaped like
    ground_truth(). Missing fields stay None (agent failed / skipped frame)."""
    by_t: dict[float, dict] = {t: {"t": t} for t in times}

    def nearest(t: float) -> Optional[float]:
        return min(times, key=lambda x: abs(x - t)) if times else None

    for name in AGENTS:
        for f in agents.get(name, {}).get("frames", []) or []:
            key = nearest(f["t"])
            if key is not None:
                by_t[key].update({k: v for k, v in f.items() if k not in ("t", "note")})
    out = []
    for t in times:
        row = by_t[t]
        if row.get("animal_visible") is False:
            row["distance_m"] = None
        out.append(row)
    return out


# ---------------------------------------------------------------------------
# 5. One rule engine for both tracks
# ---------------------------------------------------------------------------

VIOLATION_INFO = {
    "contact": "Physical contact with the animal",
    "dog_harassment": "Dog harassing the animal",
    "feeding": "Feeding a wild protected animal",
    "buffer_breach": "Inside the legal viewing distance",
    "drone": "Drone flown over the animal",
    "noise": "Loud music aimed at the scene",
}


def _intervals(track: list[dict], pred) -> list[tuple[float, float]]:
    step = AUDIT_ASSUMPTIONS["audit_sample_every_s"]["value"]
    spans, start = [], None
    for row in track:
        if pred(row):
            start = row["t"] if start is None else start
            end = row["t"]
        elif start is not None:
            spans.append((start, end))
            start = None
    if start is not None:
        spans.append((start, end))
    return [(round(a - step / 2, 2), round(b + step / 2, 2)) for a, b in spans]


def assess_compliance(track: list[dict], species: SpeciesProfile, has_pup: bool) -> dict:
    """Strict rule: ANY sample inside the legal distance is a breach; contact,
    feeding and dog harassment are always violations; drone/noise count when
    the animal visibly reacted. Severity and fines come from sourced data."""
    rule = species.rule_for(has_pup)
    inside = lambda r: r.get("distance_m") is not None and r["distance_m"] < rule.min_distance_m  # noqa: E731
    reacted = any(r.get("behavior") in REACTED for r in track)
    checks = {
        "contact": lambda r: bool(r.get("touching")),
        "dog_harassment": lambda r: bool(r.get("dog_harassing")),
        "feeding": lambda r: bool(r.get("feeding")),
        "buffer_breach": inside,
        "drone": lambda r: bool(r.get("drone")) and reacted,
        "noise": lambda r: bool(r.get("loud_music")) and reacted,
    }
    violations = []
    for kind, pred in checks.items():
        for a, b in _intervals(track, pred):
            violations.append({"type": kind, "label": VIOLATION_INFO[kind], "t_start": a, "t_end": b})

    kinds = {v["type"] for v in violations}
    if kinds & {"contact", "dog_harassment", "feeding"}:
        severity = "federal"
        outcome = ("Potential federal harassment / take case: "
                   + ", ".join(VIOLATION_INFO[k].lower() for k in sorted(kinds & {"contact", "dog_harassment", "feeding"}))
                   + ".")
    elif kinds & {"drone", "noise"} or ("buffer_breach" in kinds and reacted):
        severity = "possible_federal"
        outcome = ("Potential harassment: the disturbance visibly changed the animal's behaviour, "
                   "which may amount to harassment under wildlife-protection law.")
    elif "buffer_breach" in kinds and rule.tier == "state_law":
        severity = "state"
        outcome = f"Potential state infraction: inside the {rule.min_distance_m:.0f} m distance required by law."
    elif "buffer_breach" in kinds:
        severity = "education"
        outcome = "Strict-rule breach of the viewing distance without a visible reaction: likely a warning or education."
    else:
        severity = "none"
        outcome = "No violation observed: the visitor stayed outside the legal viewing distance."

    distances = [r["distance_m"] for r in track if r.get("distance_m") is not None]
    return {
        "rule_applied": {"min_distance_m": rule.min_distance_m, "tier": rule.tier,
                         "source": rule.source, "note": rule.note,
                         "provenance": _rule_provenance(species)},
        "violations": violations,
        "closest_approach_m": round(min(distances), 2) if distances else None,
        "animal_reacted": reacted,
        "severity": severity,
        "outcome": outcome,
        "penalties": penalties_for(species, severity),
        "disclaimer": DISCLAIMER,
    }


def _rule_provenance(species: SpeciesProfile) -> str:
    """SOURCED for curated profiles; generated IFAW profiles carry an
    assumption-default viewing rule."""
    method = str((species.raw.get("provenance") or {}).get("method", ""))
    return "assumption" if method.startswith("generated") else "sourced"


def penalties_for(species: SpeciesProfile, severity: str) -> list[dict]:
    """Sourced penalty entries that apply at this severity. Never invents a
    number: species without sourced penalties return an explanatory stub."""
    entries = species.raw.get("penalties") or []
    applicable = [p for p in entries if severity in p.get("applies_to", [])]
    if severity == "none":
        return []
    if not entries:
        return [{"label": "No sourced penalty data", "max_usd": None,
                 "source": None,
                 "note": "No fine is shown because no sourced penalty exists for this species "
                         "or jurisdiction in the project data."}]
    return applicable


# ---------------------------------------------------------------------------
# 6. Prediction vs ground truth
# ---------------------------------------------------------------------------

def _overlaps(a: dict, b: dict, slack: float) -> bool:
    return a["t_start"] <= b["t_end"] + slack and b["t_start"] <= a["t_end"] + slack


def score(pred: list[dict], truth: list[dict], pred_c: dict, truth_c: dict) -> dict:
    tol = AUDIT_ASSUMPTIONS["audit_distance_tolerance"]["value"]
    slack = AUDIT_ASSUMPTIONS["audit_violation_time_tolerance_s"]["value"]

    def rate(pairs: list[bool]) -> Optional[float]:
        return round(sum(pairs) / len(pairs), 3) if pairs else None

    rows = list(zip(pred, truth))
    action = rate([p.get("action") == t["action"] for p, t in rows if p.get("action")])
    behavior = rate([p.get("behavior") == t["behavior"] for p, t in rows if p.get("behavior")])
    dist_pairs = [(p["distance_m"], t["distance_m"]) for p, t in rows
                  if p.get("distance_m") is not None and t.get("distance_m") is not None]
    dist_ok = rate([abs(p - t) <= tol * max(t, 1.0) for p, t in dist_pairs])
    dist_mae = round(sum(abs(p - t) for p, t in dist_pairs) / len(dist_pairs), 2) if dist_pairs else None

    tv, pv = truth_c["violations"], pred_c["violations"]
    tp = [t for t in tv if any(p["type"] == t["type"] and _overlaps(p, t, slack) for p in pv)]
    fp = [p for p in pv if not any(t["type"] == p["type"] and _overlaps(p, t, slack) for t in tv)]
    fn = [t for t in tv if t not in tp]
    precision = round((len(pv) - len(fp)) / len(pv), 3) if pv else (1.0 if not tv else 0.0)
    recall = round(len(tp) / len(tv), 3) if tv else 1.0
    f1 = round(2 * precision * recall / (precision + recall), 3) if precision + recall else 0.0
    verdict_match = pred_c["severity"] == truth_c["severity"]

    parts = [x for x in (action, behavior, dist_ok, f1, 1.0 if verdict_match else 0.0) if x is not None]
    return {
        "action_accuracy": action,
        "behavior_accuracy": behavior,
        "distance_within_tolerance": dist_ok,
        "distance_mae_m": dist_mae,
        "violation_precision": precision,
        "violation_recall": recall,
        "violation_f1": f1,
        "missed_violations": fn,
        "false_alarms": fp,
        "verdict_match": verdict_match,
        "overall": round(sum(parts) / len(parts), 3) if parts else None,
    }


# ---------------------------------------------------------------------------
# 7. The whole audit for one rendered encounter
# ---------------------------------------------------------------------------

def audit_encounter(summary: dict, result: dict, species: SpeciesProfile,
                    use_agents: bool = True, progress: Callable[[str], None] = lambda s: None) -> dict:
    """Build the audit report for an already-run branch (see pipeline.run_branch)."""
    times = sample_times(result["sim_seconds"])
    truth = ground_truth(result, times)
    truth_c = assess_compliance(truth, species, result["has_pup"])
    report: dict = {
        "species": species.id,
        "seed": result["seed"],
        "scenario": {"plan": result["plan"], "has_pup": result["has_pup"],
                     "has_dog": result["has_dog"], "group_size": result["group_size"]},
        "sample_times": times,
        "ground_truth": {"track": truth, "compliance": truth_c},
        "agents": {name: {"label": spec["label"]} for name, spec in AGENTS.items()},
        "prediction": None,
        "scores": None,
        "video_fidelity": [m["status"] for m in summary.get("monitor", [])],
        "renderer": summary.get("renderer"),
        # The schematic previs draws the sim's own numbers (distance, buffer,
        # stress) on screen, so agents can read the answers: not a blind test.
        "leaky_video": summary.get("renderer") == "mock_previs",
        "assumptions": AUDIT_ASSUMPTIONS,
        "disclaimer": DISCLAIMER,
    }
    progress("frames")
    frames = extract_frames(summary["clips"], times)
    if not frames:
        report["status"] = "no_video"
        report["reason"] = "No rendered video to analyse (dry-run without cached clips)."
        return report
    report["frames_analysed"] = len(frames)
    if not use_agents:
        report["status"] = "agents_skipped"
        return report
    if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")):
        report["status"] = "no_llm"
        report["reason"] = "The vision agents need ANTHROPIC_API_KEY."
        return report

    progress("agents")
    agents = run_agents(frames, species)
    for name, out in agents.items():
        report["agents"][name].update(out)
    pred = merge_observations(times, agents)
    pred_c = assess_compliance(pred, species, result["has_pup"])
    report["prediction"] = {"track": pred, "compliance": pred_c}
    progress("scoring")
    report["scores"] = score(pred, truth, pred_c, truth_c)
    report["status"] = "partial" if any("error" in a for a in agents.values()) else "done"
    return report


def _video_key(clips: list[dict]) -> Optional[list]:
    """Identity of the rendered video: each clip's path, size and mtime."""
    key = []
    for c in clips:
        if not c.get("video"):
            return None
        st = from_root(c["video"]).stat()
        key.append([c["video"], st.st_size, int(st.st_mtime)])
    return key


AUDIT_STAGES = ["profile", "render", "frames", "agents", "scoring"]


def run_audit(species_id: str, seed: int = 42, dry_run: bool = False, mock: bool = False,
              use_agents: bool = True, progress: Callable[[str], None] = lambda s: None) -> dict:
    """Random encounter -> sim -> render (cached by seed) -> blind agents ->
    score. Writes out/<species>/audit_<seed>/audit.json. `progress` is told
    each stage in AUDIT_STAGES as it starts (the UI's loader shows it)."""
    from .config import load_env
    from .pipeline import run_branch
    from .species_gen import ensure_species

    load_env()  # CLI/script callers never imported settings; the agents need the key
    progress("profile")
    species = ensure_species(species_id)
    scenario = random_scenario(species, seed)
    progress("render")
    summary = run_branch(species_id, branch=f"audit_{seed}", scenario=scenario, seed=seed,
                         dry_run=dry_run, mock=mock)
    out_dir = from_root(summary["out_dir"])
    result = json.loads((out_dir / "timeline.json").read_text())

    # Agents are LLM calls (cost, and not bit-for-bit repeatable): reuse the
    # previous report while the analysed video files are unchanged.
    key = _video_key(summary["clips"])
    cache = out_dir / "audit.json"
    if key and cache.exists():
        cached = json.loads(cache.read_text())
        if cached.get("video_key") == key and cached.get("status") in ("done", "partial"):
            return {"summary": summary, "result": result, "audit": {**cached, "cached": True}}

    report = audit_encounter(summary, result, species, use_agents=use_agents, progress=progress)
    report["video_key"] = key
    # Never let a degraded run (no key, no video, agents skipped) replace a
    # complete cached analysis of the same encounter.
    previous_ok = cache.exists() and json.loads(cache.read_text()).get("status") in ("done", "partial")
    if report["status"] in ("done", "partial") or not previous_ok:
        cache.write_text(json.dumps(report, indent=2))
    return {"summary": summary, "result": result, "audit": report}
