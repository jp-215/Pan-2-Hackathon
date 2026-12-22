from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel


class SpeciesMeta(BaseModel):
    id: str
    name: str
    legal_status: list[str]
    viewing_rule: dict
    mother_pup_rule: Optional[dict] = None
    scene_description: str
    provenance: Optional[dict] = None
    # "curated": hand-authored profile with sourced viewing rules.
    # "ifaw": scraped directory animal; profile generated on first run,
    #         viewing rule is a MODELLING ASSUMPTION default.
    origin: str = "curated"
    # Descriptive profile fields (curated, or IFAW once generated) for the
    # species card: appearance text + per-behaviour-state visual description.
    animal_appearance: Optional[str] = None
    behavior_visuals: Optional[dict[str, str]] = None


class Assumption(BaseModel):
    value: Any
    note: str


class CatalogResponse(BaseModel):
    species: list[SpeciesMeta]
    branches: list[dict]
    modelling_assumptions: dict[str, Assumption]
