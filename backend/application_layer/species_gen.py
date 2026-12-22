"""On-demand species profiles for IFAW directory animals.

The three curated profiles in data/species/ were hand-authored with sourced
viewing rules. For the 112 scraped IFAW animals there is no sourced viewing
distance, so any of them can still be simulated by generating a profile on
first use: Claude writes the DESCRIPTIVE fields (scene, appearance, behaviour
visuals, framing) grounded in the animal's scraped IFAW text, and every
rule-like number comes from explicit MODELLING ASSUMPTION defaults — never
passed off as sourced. Generated profiles are cached as JSON in
data/species/generated/ (kept out of list_species(), which only globs the
curated directory).
"""

from __future__ import annotations

import json
import os
import time
from typing import Optional

from pydantic import BaseModel, Field

from . import intelligence
from .species import DATA_DIR, SpeciesProfile, list_species, load_species

GEN_DIR = DATA_DIR / "generated"

# No IFAW page states a legal viewing distance, so generated profiles use this
# default buffer. It is a MODELLING ASSUMPTION (and labeled as such everywhere),
# loosely informed by common agency guidance ranges (e.g. 25 yd for many land
# mammals), not a sourced rule for the specific species. 25 m also keeps the
# preset branches meaningful inside the 30 s sim: the visitor can start outside
# the buffer and still reach close range at walking speed.
DEFAULT_VIEWING_RULE = {
    "min_distance_m": 25.0,
    "tier": "guideline",
    "source": "MODELLING ASSUMPTION — default safe-viewing buffer; no sourced "
              "viewing rule for this species in our data",
    "note": "Pick a curated species (monk seal, green turtle, orca) for legally sourced distances.",
}


class BehaviorVisuals(BaseModel):
    resting: str = Field(description="What the animal visibly does when undisturbed")
    alert: str = Field(description="Visible change when it notices people")
    moving_away: str = Field(description="How it visibly moves off at moderate stress")
    fleeing: str = Field(description="How it visibly flees at high stress")
    defensive: str = Field(description="Visible defensive posture/charge if cornered or with young")
    left_scene: str = Field(description="What the empty scene shows after it has gone")


class GeneratedProfile(BaseModel):
    animal_noun: str = Field(description="Short noun for captions, e.g. 'leopard'")
    visitor_noun: str = Field(description="Plausible human visitor for this habitat: 'hiker', 'tourist', 'snorkeler', 'safari guest'...")
    scene_description: str = Field(description="One-sentence wide scene in the animal's typical wild habitat")
    animal_appearance: str = Field(description="One-sentence visual description of the adult animal, grounded in the provided text")
    pup_appearance: Optional[str] = Field(default=None, description="Visual description of its young, if the text supports one")
    behavior_visuals: BehaviorVisuals
    retreat_destination: str = Field(description="Where it retreats to in this scene, e.g. 'the tree line'")
    lighting: str = Field(description="One-sentence natural lighting for the scene")
    init_frame: str = Field(description="One/two sentences: wide establishing frame with the animal mid-ground and the visitor far away")
    fallback_scene: str = Field(description="One/two sentences: calm documentary scene where the visitor only watches from afar")
    # 30-40 m: outside the 25 m assumption buffer, yet reachable to close range
    # within the 30 s sim at ~1.4 m/s walking speed.
    start_distance_m: float = Field(ge=30, le=40, description="Starting visitor distance in metres (30-40)")
    leave_scene_distance_m: float = Field(ge=5, le=60, description="Distance from its start point at which it has visibly left the scene")
    moving_away_speed_m_s: float = Field(ge=0.1, le=8, description="Plausible unhurried retreat speed, m/s")
    fleeing_speed_m_s: float = Field(ge=0.2, le=20, description="Plausible flight speed, m/s")


def _generate(slug: str, intel: dict, model: Optional[str] = None) -> dict:
    """One Claude call: IFAW text -> descriptive profile fields."""
    import anthropic

    model = model or os.environ.get("WHATIF_LLM_MODEL", "claude-opus-5")
    corpus = "\n".join(
        [f"ANIMAL: {intel['name']} (IFAW page: {intel['url']})",
         f"IUCN status: {intel.get('iucn_status') or 'not stated'}",
         "", "BEHAVIOUR (verbatim IFAW):"]
        + [f"- {s['text'][:900]}" for s in intel["behavior"][:6]]
        + ["", "CHARACTERISTICS (verbatim IFAW):"]
        + [f"- {s['text'][:900]}" for s in intel["characteristics"][:8]]
    )
    client = anthropic.Anthropic()
    response = client.messages.parse(
        model=model,
        max_tokens=3000,
        system=(
            "You write the visual profile a wildlife-encounter video simulator needs for one "
            "animal: scene, appearance, and what each stress state LOOKS like on camera. Ground "
            "every description in the provided IFAW text where it covers the topic; where it "
            "does not, describe typical, uncontroversial visuals for the species. Purely "
            "descriptive — no distances or rules beyond the numeric movement fields requested, "
            "and keep those physically plausible for the species."
        ),
        messages=[{"role": "user", "content": corpus}],
        output_format=GeneratedProfile,
    )
    g = response.parsed_output

    legal_status = (
        [f"IUCN Red List: {intel['iucn_status']} (per IFAW, {intel['url']})"]
        if intel.get("iucn_status") else
        ["No sourced legal status in our data for this species"]
    )
    return {
        "id": slug,
        "name": intel["name"],
        "animal_noun": g.animal_noun,
        "visitor_noun": g.visitor_noun,
        "legal_status": legal_status,
        "scene_description": g.scene_description,
        "animal_appearance": g.animal_appearance,
        "pup_appearance": g.pup_appearance,
        "behavior_visuals": g.behavior_visuals.model_dump(),
        "retreat_destination": g.retreat_destination,
        "viewing_rule": DEFAULT_VIEWING_RULE,
        "mother_pup_rule": None,
        "start_distance_m": g.start_distance_m,
        "leave_scene_distance_m": g.leave_scene_distance_m,
        "animal_speed_m_s": {"moving_away": g.moving_away_speed_m_s, "fleeing": g.fleeing_speed_m_s},
        "lighting": g.lighting,
        "init_frame": g.init_frame,
        "fallback_scene": g.fallback_scene,
        "provenance": {
            "method": "generated_from_ifaw_intel + claude",
            "urls": [intel["url"]],
            "retrieved": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "note": "Descriptive fields AI-written from the IFAW page text. The viewing rule "
                    "and all distances/speeds are MODELLING ASSUMPTIONS, not sourced rules.",
        },
    }


def ensure_species(species_id: str) -> SpeciesProfile:
    """Curated profile if one exists; otherwise the cached generated profile;
    otherwise generate one now from the IFAW intelligence (one Claude call)."""
    if (DATA_DIR / f"{species_id}.json").exists():
        return load_species(species_id)
    if (GEN_DIR / f"{species_id}.json").exists():
        return load_species(species_id, data_dir=GEN_DIR)

    intel = intelligence.get_animal(species_id)
    if intel is None:
        raise FileNotFoundError(f"unknown species {species_id!r}")
    profile = _generate(species_id, intel)
    GEN_DIR.mkdir(parents=True, exist_ok=True)
    (GEN_DIR / f"{species_id}.json").write_text(
        json.dumps(profile, indent=2, ensure_ascii=False) + "\n")
    return load_species(species_id, data_dir=GEN_DIR)


def catalog_entries() -> list[dict]:
    """SpeciesMeta dicts for every IFAW animal not already curated — enough for
    the dropdown + sources panel without generating the full profile yet."""
    curated = set(list_species())
    entries = []
    try:
        animals = intelligence.list_animals()
    except RuntimeError:
        return []
    for a in animals:
        if a["slug"] in curated:
            continue
        generated = (GEN_DIR / f"{a['slug']}.json").exists()
        entries.append({
            "id": a["slug"],
            "name": a["name"],
            "legal_status": (
                [f"IUCN Red List: {a['iucn_status']} (per IFAW)"] if a.get("iucn_status")
                else ["No sourced legal status in our data for this species"]
            ),
            "viewing_rule": DEFAULT_VIEWING_RULE,
            "mother_pup_rule": None,
            "scene_description": "IFAW directory animal — the cinematic profile is "
                                 + ("cached from a previous run." if generated
                                    else "generated on the first run."),
            "provenance": {"method": "ifaw_scrape + on-demand profile generation",
                           "retrieved": a.get("retrieved")},
            "origin": "ifaw",
        })
        if generated:  # descriptive fields for the species card, once they exist
            try:
                prof = json.loads((GEN_DIR / f"{a['slug']}.json").read_text())
                entries[-1]["animal_appearance"] = prof.get("animal_appearance")
                entries[-1]["behavior_visuals"] = prof.get("behavior_visuals")
            except (OSError, ValueError):
                pass
    return sorted(entries, key=lambda e: e["name"].lower())
