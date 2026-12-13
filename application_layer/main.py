"""Application-layer entrypoint: the access point to the routers.

Order matters: settings (which appends every .env variable to the process
environment — Reactor/PAN2, Anthropic, Apify, DATABASE_URL) is imported FIRST,
before the database engine, orchestrator, or any route exists. The settings
middleware then attaches the frozen Settings object to every request.

Run:  uv run uvicorn server:app --port 8000
Dev:  cd frontend && npm run dev   (Vite proxies /api and /out here)
"""

from __future__ import annotations

import logging
from pathlib import Path

# Allow running this file directly (`python main.py` from inside
# application_layer/, or `uvicorn main:app`): put the project root on
# sys.path and claim our package so the relative imports below resolve.
if __package__ in (None, ""):
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    __package__ = "application_layer"

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware

from .settings import settings  # environment is loaded HERE, before anything else

from .db import init_db          # noqa: E402
from .pipeline import OUT_DIR    # noqa: E402
from .routers import api_router  # noqa: E402

log = logging.getLogger("whatif")

FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"


class SettingsMiddleware(BaseHTTPMiddleware):
    """Attaches the typed settings to every request (request.state.settings),
    so routes and handlers never read os.environ directly."""

    async def dispatch(self, request: Request, call_next):
        request.state.settings = settings
        return await call_next(request)


def create_app() -> FastAPI:
    app = FastAPI(title="What-if endangered species encounter simulator",
                  version="2.0.0")
    app.state.settings = settings

    app.add_middleware(SettingsMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"], allow_headers=["*"],
    )

    init_db()
    app.include_router(api_router)

    OUT_DIR.mkdir(exist_ok=True)
    app.mount("/out", StaticFiles(directory=str(OUT_DIR)), name="out")
    if FRONTEND_DIST.exists():
        app.mount("/", StaticFiles(directory=str(FRONTEND_DIST), html=True), name="frontend")
    else:
        log.warning("frontend/dist not found — build it with `cd frontend && npm run build`")

    @app.on_event("startup")
    def report_config() -> None:
        for key, present in settings.key_report().items():
            log.info("config: %s %s", key, "configured" if present else "MISSING (feature degrades)")
        log.info("config: DATABASE_URL %s", settings.database_url)

    return app


app = create_app()


if __name__ == "__main__":
    import os

    import uvicorn

    uvicorn.run("application_layer.main:app",
                host="127.0.0.1", port=int(os.environ.get("PORT", "8000")))
