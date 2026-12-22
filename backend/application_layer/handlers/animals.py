from __future__ import annotations

from fastapi import HTTPException

from .. import intelligence
from ..models import AnimalIntel, AnimalListResponse, SpeciesIntelResponse


def _guard_available() -> None:
    try:
        intelligence.data_source()
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e))


def list_animals(endangered: bool = False) -> AnimalListResponse:
    _guard_available()
    animals = intelligence.list_animals(endangered_only=endangered)
    return AnimalListResponse(
        animals=animals,
        total=len(animals),
        endangered_total=sum(1 for a in intelligence.list_animals(endangered_only=True)),
        data_source=intelligence.data_source(),
    )


def get_animal(slug: str) -> AnimalIntel:
    _guard_available()
    intel = intelligence.get_animal(slug)
    if intel is None:
        raise HTTPException(status_code=404, detail=f"no IFAW animal {slug!r}")
    return AnimalIntel(**intel)


def get_species_intel(species_id: str) -> SpeciesIntelResponse:
    _guard_available()
    return SpeciesIntelResponse(**intelligence.species_intel(species_id),
                                data_source=intelligence.data_source())
