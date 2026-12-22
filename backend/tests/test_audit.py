"""Blind audit: random scenarios, ground truth, the shared rule engine, scoring.
No network: the vision agents are never called here."""

import copy

from application_layer.audit import (ACTIONS, assess_compliance, ground_truth,
                                     merge_observations, penalties_for,
                                     random_scenario, sample_times, score)
from application_layer.pipeline import simulate_branch
from application_layer.species import load_species


def _truth(species_id: str, seed: int):
    sp = load_species(species_id)
    sc = random_scenario(sp, seed)
    r = simulate_branch(sp, f"audit_{seed}", sc, seed)
    tr = ground_truth(r, sample_times())
    return sp, r, tr, assess_compliance(tr, sp, r["has_pup"])


def test_random_scenario_is_deterministic_and_valid():
    sp = load_species("monk_seal")
    for seed in range(30):
        sc = random_scenario(sp, seed)
        assert sc == random_scenario(sp, seed)
        assert all(a["action"] in ACTIONS for a in sc["plan"])
        times = [a["t"] for a in sc["plan"]]
        assert times == sorted(times) and times[-1] <= 28
    assert random_scenario(sp, 1) != random_scenario(sp, 2)


def test_random_scenarios_cover_legal_and_illegal_outcomes():
    sevs = {_truth("monk_seal", s)[3]["severity"] for s in range(40)}
    assert "none" in sevs and "federal" in sevs


def test_perfect_prediction_scores_one():
    for seed in range(10):
        _, _, tr, c = _truth("monk_seal", seed)
        assert score(tr, tr, c, c)["overall"] == 1.0


def test_strict_rule_any_sample_inside_buffer_is_a_breach():
    sp = load_species("monk_seal")
    track = [{"t": t, "distance_m": 40.0, "behavior": "resting"} for t in sample_times()]
    assert assess_compliance(track, sp, False)["severity"] == "none"
    track[3]["distance_m"] = sp.viewing_rule.min_distance_m - 0.1
    c = assess_compliance(track, sp, False)
    assert [v["type"] for v in c["violations"]] == ["buffer_breach"]
    assert c["severity"] == "education"  # guideline breach, no reaction


def test_touch_is_always_federal_with_sourced_penalties():
    sp = load_species("monk_seal")
    track = [{"t": t, "distance_m": 0.8, "touching": t > 10, "behavior": "alert"} for t in sample_times()]
    c = assess_compliance(track, sp, False)
    assert c["severity"] == "federal"
    assert c["penalties"] and all(p["max_usd"] and p["source"] for p in c["penalties"])


def test_no_invented_fines_without_sourced_penalties():
    sp = copy.copy(load_species("monk_seal"))
    object.__setattr__(sp, "raw", {k: v for k, v in sp.raw.items() if k != "penalties"})
    (p,) = penalties_for(sp, "federal")
    assert p["max_usd"] is None and p["source"] is None


def test_agent_errors_are_scored_as_misses_and_false_alarms():
    sp, r, tr, c = _truth("monk_seal", 0)
    # An "agent" that sees a touch everywhere and nothing else.
    pred = [{"t": row["t"], "touching": True, "distance_m": 1.0} for row in tr]
    pc = assess_compliance(pred, sp, r["has_pup"])
    s = score(pred, tr, pc, c)
    assert s["false_alarms"] or s["missed_violations"]
    assert s["overall"] < 1.0


def test_merge_observations_maps_agents_onto_sample_times():
    times = sample_times()
    agents = {
        "human": {"frames": [{"t": times[0] + 0.3, "action": "selfie", "distance_m": 3.0, "note": ""}]},
        "animal": {"frames": [{"t": times[0], "animal_visible": False, "behavior": "left_scene", "note": ""}]},
        "scene": {"error": "boom"},
    }
    merged = merge_observations(times, agents)
    assert merged[0]["action"] == "selfie"
    assert merged[0]["distance_m"] is None  # animal not visible -> no distance
    assert "action" not in merged[1]
