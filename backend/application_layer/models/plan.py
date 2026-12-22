from __future__ import annotations

from pydantic import BaseModel, Field


class PlanRequest(BaseModel):
    species: str
    text: str = Field(min_length=1, max_length=2000)


class PlanResponse(BaseModel):
    plan: list[dict]
    has_dog: bool
    has_pup: bool
    group_size: int = 0
    summary: str
