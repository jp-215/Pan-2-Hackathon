from __future__ import annotations

from ..models import CatalogResponse, SpeciesMeta
from ..scenarios import BRANCH_INFO, BRANCHES
from ..sim import MODELLING_ASSUMPTIONS
from ..species import list_species, load_species
from ..species_gen import catalog_entries


def get_catalog() -> CatalogResponse:
    species = []
    for sid in list_species():
        sp = load_species(sid)
        species.append(SpeciesMeta(
            id=sp.id, name=sp.name, legal_status=sp.legal_status,
            viewing_rule=sp.raw["viewing_rule"],
            mother_pup_rule=sp.raw.get("mother_pup_rule"),
            scene_description=sp.scene_description,
            provenance=sp.raw.get("provenance"),
            origin="curated",
            animal_appearance=sp.animal_appearance,
            behavior_visuals=sp.behavior_visuals,
        ))
    species.extend(SpeciesMeta(**e) for e in catalog_entries())
    return CatalogResponse(
        species=species,
        branches=[{"id": b, "info": BRANCH_INFO[b]} for b in BRANCHES],
        modelling_assumptions=MODELLING_ASSUMPTIONS,
    )
