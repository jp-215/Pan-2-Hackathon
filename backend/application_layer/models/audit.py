from __future__ import annotations

from pydantic import BaseModel, Field


class AuditRequest(BaseModel):
    """Blind audit of one random encounter. The seed fully determines the
    scenario, the sim and (via the render cache) the hosted video."""
    species: str = "monk_seal"
    seed: int = Field(default=42, ge=0)
    render: bool = True   # hosted realistic render (Reactor); cached per species+seed
    mock: bool = False    # local schematic previs instead
