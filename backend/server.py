"""Thin shim so `uv run uvicorn server:app` keeps working.
The real service lives in application_layer.main."""

from application_layer.main import app  # noqa: F401
