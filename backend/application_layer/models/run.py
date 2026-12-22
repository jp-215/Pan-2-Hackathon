from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


class RunRequest(BaseModel):
    species: str = "monk_seal"
    branch: Optional[str] = None
    scenario: Optional[dict] = None  # reviewed free-text plan {plan, has_dog, has_pup}
    seed: int = 42
    render: bool = False  # hosted realistic render (Reactor)
    mock: bool = False    # local schematic previs
    space: bool = False   # IFM/PAN2 weights via HF Space


class JobCreated(BaseModel):
    job_id: str


class JobStatus(BaseModel):
    status: str  # running | done | error
    summary: Optional[dict] = None
    result: Optional[dict] = None
    error: Optional[str] = None
    audit: Optional[dict] = None  # blind-audit report (audit jobs only)
    stage: Optional[str] = None   # audit jobs while running: audit.AUDIT_STAGES


class ClipOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    name: str
    status: str
    video_path: Optional[str] = None
    error: Optional[str] = None


class MonitorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    clip: str
    status: str
    regenerations: int


class RunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    species: str
    branch: str
    seed: int
    renderer: str
    severity: str
    closest_approach_m: float
    seconds_inside_buffer: float
    risk_flags: dict
    created_at: datetime
    clips: list[ClipOut] = []
    monitor_results: list[MonitorOut] = []


class DebriefOut(BaseModel):
    job_id: str
    text: str                 # ranger-voice explanation grounded in sim + IFAW notes
    sources: list[str] = []   # what the text was grounded in (rule, IFAW url)
