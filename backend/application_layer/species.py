"""Species profiles loaded from data/species/*.json.

All legally sourced values (viewing distances, tiers, statutes) live in the JSON
files with their source strings. Nothing rule-like is hard-coded here.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from .config import DATA_DIR as _DATA_ROOT

DATA_DIR = _DATA_ROOT / "species"


@dataclass(frozen=True)
class ViewingRule:
    min_distance_m: float
    tier: str  # "guideline" | "state_law" | "federal_law"
    source: str
    note: Optional[str] = None


@dataclass(frozen=True)
class SpeciesProfile:
    id: str
    name: str
    animal_noun: str
    visitor_noun: str
    legal_status: list[str]
    scene_description: str
    animal_appearance: str
    behavior_visuals: dict[str, str]
    retreat_destination: str
    viewing_rule: ViewingRule
    mother_pup_rule: Optional[ViewingRule]
    pup_appearance: Optional[str]
    start_distance_m: float
    leave_scene_distance_m: float
    animal_speed_m_s: dict[str, float]
    lighting: str
    init_frame: str
    fallback_scene: str
    raw: dict = field(repr=False, default_factory=dict)

    def rule_for(self, has_pup: bool) -> ViewingRule:
        if has_pup and self.mother_pup_rule is not None:
            return self.mother_pup_rule
        return self.viewing_rule


def _rule(d: Optional[dict]) -> Optional[ViewingRule]:
    if d is None:
        return None
    return ViewingRule(
        min_distance_m=float(d["min_distance_m"]),
        tier=d["tier"],
        source=d["source"],
        note=d.get("note"),
    )


def load_species(species_id: str, data_dir: Path = DATA_DIR) -> SpeciesProfile:
    path = data_dir / f"{species_id}.json"
    with open(path) as f:
        d = json.load(f)
    return SpeciesProfile(
        id=d["id"],
        name=d["name"],
        animal_noun=d["animal_noun"],
        visitor_noun=d["visitor_noun"],
        legal_status=d["legal_status"],
        scene_description=d["scene_description"],
        animal_appearance=d["animal_appearance"],
        behavior_visuals=d["behavior_visuals"],
        retreat_destination=d["retreat_destination"],
        viewing_rule=_rule(d["viewing_rule"]),
        mother_pup_rule=_rule(d.get("mother_pup_rule")),
        pup_appearance=d.get("pup_appearance"),
        start_distance_m=float(d["start_distance_m"]),
        leave_scene_distance_m=float(d["leave_scene_distance_m"]),
        animal_speed_m_s=d["animal_speed_m_s"],
        lighting=d["lighting"],
        init_frame=d["init_frame"],
        fallback_scene=d["fallback_scene"],
        raw=d,
    )


def list_species(data_dir: Path = DATA_DIR) -> list[str]:
    return sorted(p.stem for p in data_dir.glob("*.json"))
