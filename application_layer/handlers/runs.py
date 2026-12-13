from __future__ import annotations

from fastapi import HTTPException

from ..models import JobCreated, JobStatus, RunOut, RunRequest
from ..orchestrator import orchestrator
from ..scenarios import BRANCHES


def start_run(req: RunRequest) -> JobCreated:
    if req.branch is None and req.scenario is None:
        raise HTTPException(status_code=400, detail="branch or scenario required")
    if req.branch is not None and req.branch not in BRANCHES:
        raise HTTPException(status_code=400, detail=f"unknown branch {req.branch!r}")
    return JobCreated(job_id=orchestrator.submit(req))


def get_job(job_id: str) -> JobStatus:
    job = orchestrator.status(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="unknown job")
    return JobStatus(**job)


def list_runs(limit: int = 50) -> list[RunOut]:
    return [RunOut.model_validate(r) for r in orchestrator.recent_runs(limit)]
