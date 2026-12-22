"""Project configuration: loads the gitignored .env into os.environ.

Stdlib-only dotenv: accepts `KEY=value` and `KEY: value` lines, normalizes
dashes to underscores, never overwrites variables already set in the real
environment. REACTOR_API_KEY is aliased to PAN2_API_KEY so every client finds
it; the legacy hackathon line `REFACTOR-API-KEY: rk_...` (a typo carried over
from the original key handout) is still accepted. See .env-template.

Recognized variables (all optional unless noted):
  REACTOR_API_KEY / PAN2_API_KEY   hosted renderer key (legacy: REFACTOR-API-KEY)
  PAN2_URL              hosted renderer base URL (default https://api.reactor.inc)
  PAN2_MODEL            generation model (default reactor/fast-h3-omni)
  ANTHROPIC_API_KEY     free-text planner + vision monitor
  WHATIF_LLM_MODEL      Claude model override (default claude-opus-5)
  PAN2_SPACE            HF Space for real PAN 2 weights (default akhaliq/PAN2)
  PAN2_SPACE_STEPS      diffusion steps for the Space renderer
  PAN2_SPACE_MAX_FRAMES frame cap for the Space renderer
  HF_TOKEN              Hugging Face token for the Space renderer
"""

from __future__ import annotations

import os
from pathlib import Path

# Anchor everything to the repo root so the service behaves identically no
# matter which directory it is launched from. Layout:
#   <repo>/backend/application_layer/config.py   (this file)
#   <repo>/data/      shared species + IFAW data
#   <repo>/client/    React frontend (built to client/dist)
#   <repo>/out/       runtime artifacts (gitignored)
#   <repo>/.env       secrets (gitignored)
BACKEND_ROOT = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_ROOT.parent
DATA_DIR = PROJECT_ROOT / "data"
CLIENT_DIST = PROJECT_ROOT / "client" / "dist"
OUT_DIR = PROJECT_ROOT / "out"
ENV_PATH = PROJECT_ROOT / ".env"


def from_root(path: str | Path) -> Path:
    """Resolve a possibly-relative artifact path against the project root."""
    p = Path(path)
    return p if p.is_absolute() else PROJECT_ROOT / p

_ALIASES = {
    "REFACTOR_API_KEY": ["PAN2_API_KEY", "REACTOR_API_KEY"],  # legacy typo
    "REACTOR_API_KEY": ["PAN2_API_KEY"],
}


def load_env(path: Path = ENV_PATH) -> dict[str, str]:
    """Parse .env and fill os.environ (existing env vars win). Idempotent."""
    if not path.exists():
        return {}
    loaded: dict[str, str] = {}
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        sep = "=" if "=" in line and (":" not in line or line.index("=") < line.index(":")) else ":"
        if sep not in line:
            continue
        key, _, value = line.partition(sep)
        key = key.strip().upper().replace("-", "_")
        value = value.strip().strip('"').strip("'")
        if not key or not value:
            continue
        loaded[key] = value
        os.environ.setdefault(key, value)
        for alias in _ALIASES.get(key, []):
            os.environ.setdefault(alias, value)
    return loaded
