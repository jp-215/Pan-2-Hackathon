import json

from application_layer.pipeline import simulate_branch
from application_layer.species import load_species


def run(branch, seed=42):
    return simulate_branch(load_species("monk_seal"), branch, seed=seed)


def test_deterministic_from_seed():
    a, b = run("selfie", seed=7), run("selfie", seed=7)
    assert json.dumps(a["timeline"]) == json.dumps(b["timeline"])
    assert json.dumps(a["events"]) == json.dumps(b["events"])


def test_different_seeds_still_run():
    assert run("selfie", seed=1)["final"] is not None


def test_respect_branch_no_violation():
    r = run("respect")
    assert r["enforcement"]["severity"] == "none"
    assert r["enforcement"]["seconds_inside_buffer"] == 0
    assert r["final"]["behavior"] == "resting"
    assert not any(r["risk_flags"].values())


def test_selfie_branch_guideline_breach_with_reaction():
    r = run("selfie")
    assert r["enforcement"]["closest_approach_m"] <= 3.5
    assert r["enforcement"]["seconds_inside_buffer"] > 0
    assert r["enforcement"]["animal_reacted"]
    assert r["enforcement"]["severity"] in ("possible_federal", "federal")
    assert not r["risk_flags"]["physical_contact"]


def test_touch_dog_branch_federal_case():
    r = run("touch_dog")
    assert r["risk_flags"]["dog_contact_risk"]
    assert r["enforcement"]["severity"] == "federal"
    assert r["enforcement"]["closest_dog_approach_m"] is not None


def test_mom_pup_branch_defensive_and_separation():
    r = run("mom_pup")
    behaviors = {row["behavior"] for row in r["timeline"]}
    assert "defensive" in behaviors
    assert r["enforcement"]["rule_applied"]["min_distance_m"] == 45.7
    assert r["risk_flags"]["pup_separation_risk"]
    assert r["risk_flags"]["bite_risk"]


def test_stress_bounded_and_timeline_shape():
    r = run("touch_dog")
    for row in r["timeline"]:
        assert 0.0 <= row["stress"] <= 1.0
        assert row["behavior"] in ("resting", "alert", "moving_away", "fleeing", "defensive", "left_scene")
    assert len(r["timeline"]) == 61  # 30 s at dt=0.5 inclusive


def test_state_law_species_outcome():
    sp = load_species("sr_orca")
    r = simulate_branch(sp, "selfie", seed=42)  # kayaker closes to 3 m: deep inside 914 m
    assert r["enforcement"]["rule_applied"]["tier"] == "state_law"
    assert r["enforcement"]["severity"] in ("state", "federal")


def test_all_preset_branches_simulate():
    """Every preset branch (incl. feed/chase/paparazzi) produces a full
    deterministic sim result with enforcement."""
    from application_layer.scenarios import BRANCHES

    for branch in BRANCHES:
        r = run(branch)
        assert r["timeline"], branch
        assert r["enforcement"]["outcome"], branch
        assert run(branch) == r, f"{branch} not deterministic"


def test_chase_is_worse_than_respect():
    chase, respect = run("chase"), run("respect")
    assert chase["enforcement"]["closest_approach_m"] < respect["enforcement"]["closest_approach_m"]
    assert chase["enforcement"]["severity"] != "none"
    assert respect["enforcement"]["severity"] == "none"
