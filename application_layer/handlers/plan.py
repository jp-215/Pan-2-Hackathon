from __future__ import annotations

from fastapi import HTTPException

from ..models import PlanRequest, PlanResponse
from ..scenarios import plan_from_text
from ..species_gen import ensure_species


def create_plan(req: PlanRequest) -> PlanResponse:
    """Free text -> timed action plan, returned for user review before running."""
    try:
        scenario = plan_from_text(req.text, ensure_species(req.species))
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail=f"unknown species {req.species!r}")
    except RuntimeError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return PlanResponse(**scenario)
