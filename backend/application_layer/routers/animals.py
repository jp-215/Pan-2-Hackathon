from fastapi import APIRouter

from .. import handlers
from ..models import AnimalIntel, AnimalListResponse, SpeciesIntelResponse

router = APIRouter(tags=["animal-intelligence"])


@router.get("/animals", response_model=AnimalListResponse)
def animals(endangered: bool = False) -> AnimalListResponse:
    return handlers.list_animals(endangered=endangered)


@router.get("/animals/{slug}", response_model=AnimalIntel)
def animal(slug: str) -> AnimalIntel:
    return handlers.get_animal(slug)


@router.get("/species/{species_id}/intel", response_model=SpeciesIntelResponse)
def species_intel(species_id: str) -> SpeciesIntelResponse:
    return handlers.get_species_intel(species_id)
