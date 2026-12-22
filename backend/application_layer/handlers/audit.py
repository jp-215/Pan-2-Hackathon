from __future__ import annotations

from fastapi import HTTPException

from ..audit import AUDIT_ASSUMPTIONS, AGENTS, VIOLATION_INFO
from ..models import AuditRequest, JobCreated
from ..orchestrator import orchestrator
from ..species import list_species
from ..species_gen import catalog_entries


def start_audit(req: AuditRequest) -> JobCreated:
    known = set(list_species()) | {e["id"] for e in catalog_entries()}
    if req.species not in known:
        raise HTTPException(status_code=404, detail=f"unknown species {req.species!r}")
    return JobCreated(job_id=orchestrator.submit_audit(req))


def audit_info() -> dict:
    """Static description of the audit for the UI (agents, rule types, assumptions)."""
    return {
        "agents": {k: v["label"] for k, v in AGENTS.items()},
        "violation_types": VIOLATION_INFO,
        "assumptions": AUDIT_ASSUMPTIONS,
    }
