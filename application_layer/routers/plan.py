from fastapi import APIRouter

from .. import handlers
from ..models import PlanRequest, PlanResponse

router = APIRouter(tags=["plan"])


@router.post("/plan", response_model=PlanResponse)
def plan(req: PlanRequest) -> PlanResponse:
    return handlers.create_plan(req)
