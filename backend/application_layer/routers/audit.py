from fastapi import APIRouter

from .. import handlers
from ..models import AuditRequest, JobCreated

router = APIRouter(tags=["audit"])


@router.post("/audit", response_model=JobCreated)
def audit(req: AuditRequest) -> JobCreated:
    """Random encounter -> render -> blind vision agents -> scored vs the sim.
    Poll GET /api/job/{job_id}; the report is in `audit`."""
    return handlers.start_audit(req)


@router.get("/audit/info")
def audit_info() -> dict:
    return handlers.audit_info()
