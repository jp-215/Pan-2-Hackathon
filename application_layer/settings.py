"""Typed application settings.

`config.load_env()` appends everything in .env to os.environ (with the
REFACTOR-API-KEY -> PAN2_API_KEY aliasing); this module then freezes those
values into one typed Settings object. The settings middleware in main.py
attaches the instance to every request (`request.state.settings`), so routes
and handlers never reach into os.environ directly.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

from .config import OUT_DIR, load_env


def _csv(value: str) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


@dataclass(frozen=True)
class Settings:
    # Hosted renderer (Reactor generations API)
    pan2_url: str = "https://api.reactor.inc"
    pan2_api_key: str = ""
    pan2_model: str = "reactor/fast-h3-omni"
    # LLM features (free-text planner, vision monitor, ingestion extraction)
    anthropic_api_key: str = ""
    llm_model: str = "claude-opus-5"
    # Species-data ingestion
    apify_token: str = ""
    # Animal intelligence (scraped IFAW data; falls back to data/ifaw/ cache)
    mongo_connection_string: str = ""
    # Persistence (default is anchored to the project root, not the cwd)
    database_url: str = ""
    # HTTP
    cors_origins: list[str] = field(default_factory=lambda: [
        "http://localhost:5173", "http://127.0.0.1:5173",
    ])

    @classmethod
    def from_env(cls) -> "Settings":
        load_env()  # .env -> os.environ first; real env vars win
        env = os.environ
        return cls(
            pan2_url=env.get("PAN2_URL", cls.pan2_url),
            pan2_api_key=env.get("PAN2_API_KEY", ""),
            pan2_model=env.get("PAN2_MODEL", cls.pan2_model),
            anthropic_api_key=env.get("ANTHROPIC_API_KEY", ""),
            llm_model=env.get("WHATIF_LLM_MODEL", cls.llm_model),
            apify_token=env.get("APIFY_TOKEN", ""),
            mongo_connection_string=env.get("MONGO_DB_CONNECTION_STRING", ""),
            database_url=env.get("DATABASE_URL") or f"sqlite:///{OUT_DIR / 'whatif.db'}",
            cors_origins=_csv(env["CORS_ORIGINS"]) if "CORS_ORIGINS" in env
            else cls().cors_origins,
        )

    def key_report(self) -> dict[str, bool]:
        """Which optional capabilities are configured (never the values)."""
        return {
            "PAN2_API_KEY (Reactor hosted rendering)": bool(self.pan2_api_key),
            "ANTHROPIC_API_KEY (planner + monitor)": bool(self.anthropic_api_key),
            "APIFY_TOKEN (species-data ingestion)": bool(self.apify_token),
            "MONGO_DB_CONNECTION_STRING (animal intelligence)": bool(self.mongo_connection_string),
        }


settings = Settings.from_env()
