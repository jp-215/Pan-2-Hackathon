"""API contract for the IFAW animal-intelligence endpoints (/api/animals)."""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel


class AnimalSection(BaseModel):
    heading: Optional[str] = None
    text: str


class AnimalSummary(BaseModel):
    slug: str
    name: str
    url: str
    iucn_status: Optional[str] = None
    endangered: Optional[bool] = None
    retrieved: Optional[str] = None


class KeyFact(BaseModel):
    kind: str  # population | lifespan | size | speed
    text: str  # verbatim sentence from the IFAW page


class AnimalIntel(AnimalSummary):
    source: Optional[str] = None
    status_quote: Optional[str] = None
    behavior: list[AnimalSection] = []
    characteristics: list[AnimalSection] = []
    key_facts: list[KeyFact] = []


class AnimalListResponse(BaseModel):
    animals: list[AnimalSummary]
    total: int
    endangered_total: int
    data_source: str  # "mongodb" | "local-cache"


class PreviewStatus(BaseModel):
    species_id: str
    status: str  # "none" | "running" | "ready" | "error"
    video: Optional[str] = None     # "out/previews/<id>/preview.mp4" when ready
    renderer: Optional[str] = None  # model that rendered it (from the cache marker)
    error: Optional[str] = None


class SpeciesIntelResponse(BaseModel):
    species_id: str
    ifaw_slug: Optional[str] = None
    match_note: Optional[str] = None
    intel: Optional[AnimalIntel] = None
    data_source: str
