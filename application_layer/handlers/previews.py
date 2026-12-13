from __future__ import annotations

from fastapi import HTTPException

from .. import preview
from ..models import PreviewStatus
from ..settings import Settings


def get_preview(species_id: str) -> PreviewStatus:
    job = preview.job_state(species_id)
    if job and job["status"] == "running":
        return PreviewStatus(species_id=species_id, status="running")
    if job and job["status"] == "error":
        return PreviewStatus(species_id=species_id, status="error", error=job.get("error"))
    return PreviewStatus(**preview.preview_state(species_id))


def start_preview(species_id: str, settings: Settings, mock: bool = False) -> PreviewStatus:
    if not mock and not settings.pan2_api_key:
        raise HTTPException(status_code=503,
                            detail="Hosted rendering is not configured (PAN2_API_KEY missing); "
                                   "use ?mock=true for a schematic preview.")
    state = preview.submit_preview(species_id, mock=mock)
    return PreviewStatus(**state)
