from fastapi import APIRouter

from .. import handlers
from ..models import CatalogResponse

router = APIRouter(tags=["catalog"])


@router.get("/species", response_model=CatalogResponse)
def catalog() -> CatalogResponse:
    return handlers.get_catalog()
