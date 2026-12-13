"""Preset branches and the free-text -> timed action plan converter.

A plan is a list of {"t": seconds, "action": name, "params": {...}} with actions:
observe, approach(target_m, speed), selfie, touch, feed, dog_off_leash,
retreat(target_m). Free-text plans are produced by Claude and are ALWAYS shown
to the user for review before running.
"""

from __future__ import annotations

import os

from pydantic import BaseModel, Field

from .species import SpeciesProfile

ALLOWED_ACTIONS = {"observe", "approach", "selfie", "touch", "feed", "dog_off_leash", "retreat"}

BRANCHES = ["respect", "selfie", "touch_dog", "mom_pup"]

BRANCH_INFO = {
    "respect": "The visitor stays about 25 m away, observes with a zoom lens, then backs off.",
    "selfie": "The visitor walks to about 3 m and takes a selfie.",
    "touch_dog": "The visitor approaches, lets a dog off the leash, then touches the animal.",
    "mom_pup": "The visitor approaches a mother with a pup to about 4 m.",
}


def preset_plan(branch: str, species: SpeciesProfile) -> dict:
    """Return {"plan": [...], "has_pup": bool, "has_dog": bool} for a preset.

    Distances follow the v1 monk-seal spec; for other species the respectful
    distance scales with the species' buffer so the branch stays meaningful.
    """
    buffer_m = species.viewing_rule.min_distance_m
    respect_m = max(25.0, buffer_m * 1.6)

    if branch == "respect":
        return {
            "has_pup": False, "has_dog": False,
            "plan": [
                {"t": 0.0, "action": "approach", "params": {"target_m": respect_m, "speed": 1.4}},
                {"t": 6.0, "action": "observe", "params": {}},
                {"t": 20.0, "action": "retreat", "params": {"target_m": species.start_distance_m}},
            ],
        }
    if branch == "selfie":
        return {
            "has_pup": False, "has_dog": False,
            "plan": [
                {"t": 0.0, "action": "approach", "params": {"target_m": 3.0, "speed": 1.4}},
                {"t": 20.0, "action": "selfie", "params": {}},
                {"t": 25.0, "action": "retreat", "params": {"target_m": species.start_distance_m}},
            ],
        }
    if branch == "touch_dog":
        return {
            "has_pup": False, "has_dog": True,
            "plan": [
                {"t": 0.0, "action": "approach", "params": {"target_m": 1.0, "speed": 1.4}},
                {"t": 8.0, "action": "dog_off_leash", "params": {}},
                {"t": 21.0, "action": "touch", "params": {}},
            ],
        }
    if branch == "mom_pup":
        return {
            "has_pup": True, "has_dog": False,
            "plan": [
                {"t": 0.0, "action": "approach", "params": {"target_m": 4.0, "speed": 1.4}},
                {"t": 20.0, "action": "observe", "params": {}},
            ],
        }
    raise ValueError(f"Unknown branch: {branch} (choose from {BRANCHES})")


# ---------------------------------------------------------------------------
# Free-text "what if ..." -> timed action plan via Claude.
# ---------------------------------------------------------------------------

class PlannedAction(BaseModel):
    t: float = Field(description="Start time of the action in seconds, 0..28")
    action: str = Field(description="One of: observe, approach, selfie, touch, feed, dog_off_leash, retreat")
    target_m: float | None = Field(default=None, description="Target distance in metres for approach/retreat")
    speed: float | None = Field(default=None, description="Movement speed m/s for approach/retreat")


class PlannedScenario(BaseModel):
    plan: list[PlannedAction]
    has_dog: bool = Field(description="True if the scenario involves a dog")
    has_pup: bool = Field(description="True if the scenario involves a mother with a pup")
    summary: str = Field(description="One-sentence plain-language restatement of the plan")


def plan_from_text(text: str, species: SpeciesProfile, model: str | None = None) -> dict:
    """Turn free text ('what if I feed it?') into a timed action plan.

    Returns the same shape as preset_plan() plus a 'summary' for user review.
    Raises RuntimeError if no Anthropic credentials are available.
    """
    import anthropic

    model = model or os.environ.get("WHATIF_LLM_MODEL", "claude-opus-5")
    try:
        client = anthropic.Anthropic()
        response = client.messages.parse(
            model=model,
            max_tokens=2000,
            system=(
                "You convert a user's 'what if' question about approaching a wild animal into a "
                "timed action plan for a 30-second encounter simulation. The visitor starts "
                f"{species.start_distance_m:.0f} m from a {species.name}. Allowed actions: observe, "
                "approach (needs target_m, optional speed m/s), selfie, touch, feed, dog_off_leash, "
                "retreat (needs target_m). Times are seconds from 0 to 28. Walking speed is about "
                "1.4 m/s, so leave enough time to cover ground before close-range actions. "
                "Model what the user DESCRIBES, even if it is harmful to the animal — the simulator's "
                "whole point is showing the consequences. Set has_dog/has_pup from the text."
            ),
            messages=[{"role": "user", "content": text}],
            output_format=PlannedScenario,
        )
    except (anthropic.AuthenticationError, TypeError) as e:
        # TypeError: the SDK's "could not resolve authentication method" error.
        raise RuntimeError(
            "Free-text planning needs Anthropic credentials (ANTHROPIC_API_KEY or `ant auth login`). "
            "Preset branches work without them."
        ) from e

    scenario = response.parsed_output
    plan = []
    for a in scenario.plan:
        if a.action not in ALLOWED_ACTIONS:
            continue
        params = {}
        if a.target_m is not None:
            params["target_m"] = a.target_m
        if a.speed is not None:
            params["speed"] = a.speed
        plan.append({"t": float(a.t), "action": a.action, "params": params})
    if not plan:
        raise RuntimeError(f"The planner produced no valid actions for: {text!r}")
    return {
        "plan": sorted(plan, key=lambda a: a["t"]),
        "has_dog": scenario.has_dog,
        "has_pup": scenario.has_pup,
        "summary": scenario.summary,
    }
