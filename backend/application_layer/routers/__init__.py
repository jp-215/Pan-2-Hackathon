"""Route definitions, one router per domain, aggregated under /api."""

from fastapi import APIRouter

from .animals import router as animals_router
from .audit import router as audit_router
from .catalog import router as catalog_router
from .plan import router as plan_router
from .previews import router as previews_router
from .runs import router as runs_router

api_router = APIRouter(prefix="/api")


@api_router.get("/health", tags=["service"])
def health() -> dict:
    return {"status": "ok", "service": "whatif-application-layer"}


api_router.include_router(catalog_router)
api_router.include_router(plan_router)
api_router.include_router(runs_router)
api_router.include_router(animals_router)
api_router.include_router(previews_router)
api_router.include_router(audit_router)

__all__ = ["api_router"]
