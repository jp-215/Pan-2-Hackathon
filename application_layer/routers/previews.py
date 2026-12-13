from fastapi import APIRouter, Request

from .. import handlers
from ..models import PreviewStatus

router = APIRouter(tags=["previews"])


@router.get("/preview/{species_id}", response_model=PreviewStatus)
def preview_status(species_id: str) -> PreviewStatus:
    return handlers.get_preview(species_id)


@router.post("/preview/{species_id}", response_model=PreviewStatus)
def preview_start(species_id: str, request: Request, mock: bool = False) -> PreviewStatus:
    return handlers.start_preview(species_id, request.state.settings, mock=mock)
