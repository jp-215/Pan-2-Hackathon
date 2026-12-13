"""FastAPI backend for the what-if simulator UI.

Run:  uv run uvicorn server:app --reload
Then open http://127.0.0.1:8000/
"""

from __future__ import annotations

import json
import threading
import uuid
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from application_layer.pipeline import OUT_DIR, run_branch
from application_layer.scenarios import BRANCH_INFO, BRANCHES, plan_from_text
from application_layer.sim import MODELLING_ASSUMPTIONS
from application_layer.species import list_species, load_species

app = FastAPI(title="What-if endangered species encounter simulator")

OUT_DIR.mkdir(exist_ok=True)
_jobs: dict[str, dict] = {}
_jobs_lock = threading.Lock()


@app.get("/api/species")
def api_species():
    out = []
    for sid in list_species():
        sp = load_species(sid)
        out.append({
            "id": sp.id,
            "name": sp.name,
            "legal_status": sp.legal_status,
            "viewing_rule": sp.raw["viewing_rule"],
            "mother_pup_rule": sp.raw.get("mother_pup_rule"),
            "scene_description": sp.scene_description,
        })
    return {"species": out, "branches": [{"id": b, "info": BRANCH_INFO[b]} for b in BRANCHES],
            "modelling_assumptions": MODELLING_ASSUMPTIONS}


class PlanRequest(BaseModel):
    species: str
    text: str


@app.post("/api/plan")
def api_plan(req: PlanRequest):
    """Free text -> timed action plan, returned for user review before running."""
    try:
        return plan_from_text(req.text, load_species(req.species))
    except RuntimeError as e:
        raise HTTPException(status_code=400, detail=str(e))


class RunRequest(BaseModel):
    species: str = "monk_seal"
    branch: Optional[str] = None
    scenario: Optional[dict] = None  # reviewed free-text plan {plan, has_dog, has_pup}
    seed: int = 42
    render: bool = False  # True -> hackathon-hosted PAN 2 (needs PAN2_URL)
    mock: bool = False    # True -> local schematic previsualization video
    space: bool = False   # True -> real PAN 2 weights via HF Space (slow, HF quota)


@app.post("/api/run")
def api_run(req: RunRequest):
    if req.branch is None and req.scenario is None:
        raise HTTPException(status_code=400, detail="branch or scenario required")
    job_id = uuid.uuid4().hex[:12]
    with _jobs_lock:
        _jobs[job_id] = {"status": "running"}

    def work():
        try:
            summary = run_branch(req.species, branch=req.branch, scenario=req.scenario,
                                 seed=req.seed, dry_run=not (req.render or req.space),
                                 mock=req.mock, space=req.space)
            timeline = json.loads((Path(summary["out_dir"]) / "timeline.json").read_text())
            with _jobs_lock:
                _jobs[job_id] = {"status": "done", "summary": summary, "result": timeline}
        except Exception as e:  # surfaced to the UI
            with _jobs_lock:
                _jobs[job_id] = {"status": "error", "error": str(e)}

    threading.Thread(target=work, daemon=True).start()
    return {"job_id": job_id}


@app.get("/api/job/{job_id}")
def api_job(job_id: str):
    with _jobs_lock:
        job = _jobs.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="unknown job")
    return job


app.mount("/out", StaticFiles(directory=str(OUT_DIR)), name="out")
app.mount("/", StaticFiles(directory="frontend", html=True), name="web")
