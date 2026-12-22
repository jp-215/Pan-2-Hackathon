from fastapi import APIRouter, Query

from .. import handlers
from ..models import DebriefOut, JobCreated, JobStatus, RunOut, RunRequest

router = APIRouter(tags=["runs"])


@router.post("/run", response_model=JobCreated)
def run(req: RunRequest) -> JobCreated:
    return handlers.start_run(req)


@router.get("/job/{job_id}", response_model=JobStatus)
def job(job_id: str) -> JobStatus:
    return handlers.get_job(job_id)


@router.get("/runs", response_model=list[RunOut])
def runs(limit: int = Query(default=50, ge=1, le=500)) -> list[RunOut]:
    return handlers.list_runs(limit)


@router.post("/job/{job_id}/debrief", response_model=DebriefOut)
def debrief(job_id: str) -> DebriefOut:
    return handlers.create_debrief(job_id)
