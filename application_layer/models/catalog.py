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


class Assumption(BaseModel):
    value: Any
    note: str


class CatalogResponse(BaseModel):
    species: list[SpeciesMeta]
    branches: list[dict]
    modelling_assumptions: dict[str, Assumption]
