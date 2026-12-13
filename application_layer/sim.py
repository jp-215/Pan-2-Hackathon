"""Tick-based shared-world simulation. THE SIM IS THE SOURCE OF TRUTH —
PAN 2 only renders what this module decides happened.

dt = 0.5 s, ~30 s of sim time per branch, seeded RNG for reproducibility.
"""

from __future__ import annotations

from random import Random
from typing import Optional

from .agents import Animal, Bystanders, Ranger, Visitor, World
from .species import SpeciesProfile

DT = 0.5
SIM_SECONDS = 30.0

# ---------------------------------------------------------------------------
# MODELLING ASSUMPTIONS — none of these numbers are sourced from law or NOAA
# guidance. They are hand-tuned to make the simulation plausible, and are
# labelled as assumptions in the UI. Sourced values (viewing distances, tiers)
# live in data/species/*.json with their citations.
# ---------------------------------------------------------------------------
MODELLING_ASSUMPTIONS: dict[str, dict] = {
    "visitor_speed_m_s": {"value": 1.4, "note": "Default walking/paddling speed of the visitor."},
    "dog_speed_m_s": {"value": 3.0, "note": "Speed of an off-leash dog running at the animal."},
    "dog_standoff_m": {"value": 0.5, "note": "The dog harasses from about this distance rather than making contact."},
    "touch_reach_m": {"value": 1.0, "note": "A touch only lands if the visitor is within arm's reach."},
    "stress_rate_proximity": {"value": 0.065, "note": "Stress/s added when the visitor is inside the buffer, scaled by closeness."},
    "stress_rate_dog": {"value": 0.18, "note": "Stress/s added by a loose dog inside the buffer, scaled by closeness."},
    "stress_rate_crowd": {"value": 0.03, "note": "Stress/s added by a full-size crowd nearby."},
    "stress_spike_touch": {"value": 0.45, "note": "Instant stress jump when the animal is touched."},
    "stress_spike_feed": {"value": 0.2, "note": "Instant stress jump when food is thrown."},
    "stress_spike_selfie": {"value": 0.08, "note": "Instant stress jump from close-range posing/phone flash."},
    "stress_rate_drone": {"value": 0.09, "note": "Stress/s from a drone hovering overhead — the ground buffer gives no protection from aerial disturbance."},
    "stress_spike_drone_launch": {"value": 0.1, "note": "Instant stress jump when the drone launches and first buzzes the animal."},
    "stress_rate_noise": {"value": 0.05, "note": "Stress/s from loud music within earshot (inside noise_range_buffers x buffer)."},
    "stress_spike_music": {"value": 0.1, "note": "Instant stress jump when loud music starts nearby."},
    "noise_range_buffers": {"value": 3.0, "note": "Loud noise carries this many buffer-widths before it stops registering."},
    "stress_decay_per_s": {"value": 0.05, "note": "Exponential stress decay rate when nothing presses on the animal."},
    "pup_stress_multiplier": {"value": 1.6, "note": "Stress multiplier for a mother with a pup."},
    "alert_threshold": {"value": 0.2, "note": "Stress level at which the animal becomes alert."},
    "move_away_threshold": {"value": 0.45, "note": "Stress level at which the animal starts moving away."},
    "flee_threshold": {"value": 0.7, "note": "Stress level at which the animal flees the scene."},
    "pup_defend_bolt_s": {"value": 8.0, "note": "Seconds of sustained close-range defence after which a mother panics and bolts, leaving the pup."},
    "defensive_threat_m": {"value": 5.0, "note": "Threat distance that triggers defence when a pup is present."},
    "crowd_join_p_base": {"value": 0.09, "note": "Per-tick chance a new onlooker joins while the show is on."},
    "crowd_join_p_per_person": {"value": 0.02, "note": "Extra per-tick join chance per onlooker already present (copycat effect)."},
    "crowd_cap": {"value": 12, "note": "Maximum crowd size in 30 s."},
    "crowd_milestones": {"value": [3, 6, 10], "note": "Crowd sizes that are called out as events."},
    "crowd_disperse_p": {"value": 0.2, "note": "Per-tick chance each onlooker leaves once the animal is gone."},
    "report_p_per_tick_per_person": {"value": 0.012, "note": "Per-tick chance per onlooker that someone phones in a report."},
    "ranger_delay_s": {"value": 12.0, "note": "Time from report to ranger arrival (compressed for a 30 s scene)."},
    "season_weeks": {"value": 12, "note": "Length of the season chart."},
    "season_decline_per_point": {"value": 0.06, "note": "Weekly decline in haul-out usage per point of disturbance score."},
}


def assumption_values() -> dict:
    return {k: v["value"] for k, v in MODELLING_ASSUMPTIONS.items()}


def run_sim(
    species: SpeciesProfile,
    plan: list[dict],
    *,
    has_pup: bool = False,
    has_dog: bool = False,
    group_size: int = 0,
    seed: int = 42,
    sim_seconds: float = SIM_SECONDS,
) -> dict:
    """Run one branch and return the full result dict (timeline, events,
    enforcement, risk flags, ecology)."""
    rng = Random(seed)
    params = assumption_values()

    w = World(
        visitor_pos=-species.start_distance_m,
        has_pup=has_pup,
        dog_present=has_dog,
        group_size=group_size,
        crowd=group_size,  # friends count as onlookers from t=0; copycats add on
    )
    if group_size:
        w.emit("crowd", "bystanders",
               f"The {species.visitor_noun} arrives with {group_size} friends, phones already out.")
    visitor = Visitor(plan, species, params, rng)
    bystanders = Bystanders(species, params, rng)
    ranger = Ranger(species, params, rng)
    animal = Animal(species, params, rng)

    rule = species.rule_for(has_pup)
    timeline: list[dict] = []
    closest_m = w.visitor_distance
    closest_dog_m: Optional[float] = None
    seconds_in_buffer = 0.0

    n_ticks = int(sim_seconds / DT)
    for i in range(n_ticks + 1):
        w.t = round(i * DT, 1)
        visitor.update(w, DT)
        animal.update(w, DT, visitor.spike)
        bystanders.update(w, DT)
        ranger.update(w, DT)

        if w.animal_state != "left_scene":
            closest_m = min(closest_m, w.visitor_distance)
            dd = w.dog_distance
            if dd is not None:
                closest_dog_m = dd if closest_dog_m is None else min(closest_dog_m, dd)
            if w.visitor_distance < rule.min_distance_m:
                seconds_in_buffer += DT
        else:
            dd = w.dog_distance

        timeline.append({
            "t": w.t,
            "visitor_distance_m": round(w.visitor_distance, 2),
            "dog_distance_m": round(dd, 2) if dd is not None else None,
            "visitor_pos": round(w.visitor_pos, 2),
            "animal_pos": round(w.animal_pos, 2),
            "dog_pos": round(w.dog_pos, 2) if w.dog_pos is not None else None,
            "stress": round(w.stress, 3),
            "crowd": w.crowd,
            "behavior": w.animal_state,
            "visitor_action": w.visitor_action,
        })

    events = [e.to_dict() for e in w.events]
    risk_flags = _risk_flags(w, closest_dog_m, timeline)
    enforcement = _enforcement(species, w, rule, closest_m, closest_dog_m, seconds_in_buffer, animal.reacted, risk_flags)
    ecology = _ecology(species, w, risk_flags, timeline, params)

    return {
        "species": species.id,
        "seed": seed,
        "has_pup": has_pup,
        "has_dog": has_dog,
        "group_size": group_size,
        "dt": DT,
        "sim_seconds": sim_seconds,
        "plan": plan,
        "timeline": timeline,
        "events": events,
        "enforcement": enforcement,
        "risk_flags": risk_flags,
        "ecology": ecology,
        "final": {
            "behavior": w.animal_state,
            "stress": round(w.stress, 3),
            "crowd": w.crowd,
            "visitor_distance_m": round(w.visitor_distance, 2),
            "ranger_arrived": w.ranger_arrived,
            "ranger_reported": w.ranger_reported,
        },
        "modelling_assumptions": MODELLING_ASSUMPTIONS,
    }


def _risk_flags(w: World, closest_dog_m: Optional[float], timeline: list[dict]) -> dict:
    dog_contact = closest_dog_m is not None and closest_dog_m <= 2.0
    was_defensive = any(row["behavior"] == "defensive" for row in timeline)
    return {
        "physical_contact": w.touch_contact,
        "dog_contact_risk": dog_contact,
        "bite_risk": w.touch_contact or w.feed_attempted or was_defensive,
        "pup_separation_risk": w.has_pup and w.animal_state in ("fleeing", "left_scene"),
        "drone_disturbance": w.drone_airborne,
        "noise_disturbance": w.noise_on,
    }


def _enforcement(species, w: World, rule, closest_m, closest_dog_m, seconds_in_buffer, reacted, risk_flags) -> dict:
    """Outcome wording is always 'potential' — this is not legal advice."""
    if risk_flags["physical_contact"] or risk_flags["dog_contact_risk"]:
        outcome = ("Potential federal harassment case under the MMPA/ESA: physical contact "
                   "or dog contact with a protected animal.")
        severity = "federal"
    elif (risk_flags["drone_disturbance"] or risk_flags["noise_disturbance"]) and reacted:
        how = "a drone flown over the animal" if risk_flags["drone_disturbance"] else "loud noise aimed at the scene"
        outcome = (f"Potential harassment: {how} visibly disturbed the animal even "
                   "without entering the buffer — disturbance may amount to harassment "
                   "under the MMPA/ESA, and many parks prohibit drones outright.")
        severity = "possible_federal"
    elif seconds_in_buffer == 0:
        outcome = "No violation: the visitor never entered the buffer."
        severity = "none"
    elif rule.tier == "state_law":
        outcome = (f"Potential state infraction: time inside the {rule.min_distance_m:.0f} m "
                   f"distance required by state law. {rule.note or ''}").strip()
        severity = "state"
    elif reacted:
        outcome = ("Potential harassment: the breach of the viewing guideline visibly disturbed "
                   "the animal, and disturbance may amount to harassment under the MMPA/ESA.")
        severity = "possible_federal"
    else:
        outcome = "Likely education or a warning: guideline breach, but the animal did not visibly react."
        severity = "education"
    return {
        "rule_applied": {
            "min_distance_m": rule.min_distance_m,
            "tier": rule.tier,
            "source": rule.source,
            "note": rule.note,
        },
        "closest_approach_m": round(closest_m, 2),
        "closest_dog_approach_m": round(closest_dog_m, 2) if closest_dog_m is not None else None,
        "seconds_inside_buffer": round(seconds_in_buffer, 1),
        "animal_reacted": reacted,
        "reported": w.ranger_reported,
        "ranger_arrived": w.ranger_arrived,
        "severity": severity,
        "outcome": outcome,
        "disclaimer": "Potential outcomes only; this is not legal advice.",
    }


def _ecology(species, w: World, flags: dict, timeline: list[dict], params: dict) -> dict:
    """Consequences hours to days later and over a season. MODELLING ASSUMPTIONS."""
    peak_stress = max(row["stress"] for row in timeline)
    fled = w.animal_state in ("fleeing", "left_scene")
    noun = species.animal_noun

    disturbance = peak_stress
    if flags["physical_contact"]:
        disturbance += 0.5
    if flags["dog_contact_risk"]:
        disturbance += 0.5
    if flags["pup_separation_risk"]:
        disturbance += 0.7
    if fled:
        disturbance += 0.3
    disturbance = round(min(disturbance, 2.5), 2)

    if fled and flags["pup_separation_risk"]:
        hours = (f"The pup is alone on the beach calling for its mother. Hours of separation "
                 f"raise the risk the pup is not reunited and must be rescued and hand-reared.")
    elif fled:
        hours = (f"The {noun} does not return to this spot today. "
                 + ("A ranger posts a protective sign and cordons the area."
                    if w.ranger_reported else "The beach stands empty where it rested."))
    elif flags["physical_contact"] or flags["bite_risk"]:
        hours = (f"The {noun} stays but remains vigilant for hours, losing rest it needs. "
                 "Officials follow up on reports of the contact.")
    elif peak_stress >= 0.2:
        hours = f"The {noun} settles again within the hour and resumes resting, though it lost rest time."
    else:
        hours = f"The {noun} rests undisturbed through the afternoon."

    if disturbance >= 1.0:
        days = (f"Repeated incidents like this teach the {noun} to avoid this haul-out. "
                "Officials may close the area or station volunteers.")
    elif disturbance >= 0.4:
        days = f"If this repeats daily, the {noun} will use this beach less and lose resting habitat."
    else:
        days = "Respectful viewing leaves the site usable; no behavioural change expected."

    weeks = params["season_weeks"]
    usage = 1.0
    series = []
    for wk in range(1, weeks + 1):
        usage = max(0.0, usage - params["season_decline_per_point"] * disturbance)
        series.append({"week": wk, "haulout_usage_index": round(usage, 3)})
    season_text = (
        f"Modelled season effect: with one encounter like this per week, the {noun}'s use of this "
        f"site falls to {series[-1]['haulout_usage_index']:.0%} of baseline after {weeks} weeks."
        if disturbance > 0.05 else
        f"Modelled season effect: site use stays near baseline across {weeks} weeks."
    )

    return {
        "disturbance_score": disturbance,
        "hours": hours,
        "days": days,
        "season": {"text": season_text, "series": series},
        "note": "MODELLING ASSUMPTION: illustrative consequence model, not biological prediction.",
    }
