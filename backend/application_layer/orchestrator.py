"""Orchestrator: owns the run lifecycle. Submits simulation+render jobs to a
worker pool, tracks their status, and persists completed runs (clips + monitor
verdicts) through the ORM. Handlers talk to this; routers never touch threads
or the database engine directly."""

from __future__ import annotations

import json
import logging
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Optional

from .config import from_root
from .db import get_session, init_db
from .orm import ClipRecord, MonitorRecord, RunRecord
from .pipeline import run_branch
from .models import AuditRequest, RunRequest


class Orchestrator:
    def __init__(self, max_workers: int = 4):
        self._jobs: dict[str, dict] = {}
        self._lock = threading.Lock()
        self._pool = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="run")
        init_db()

    # -- job lifecycle ---------------------------------------------------------

    def submit(self, req: RunRequest) -> str:
        job_id = uuid.uuid4().hex[:12]
        with self._lock:
            self._jobs[job_id] = {"status": "running"}
        self._pool.submit(self._execute, job_id, req)
        return job_id

    def submit_audit(self, req: AuditRequest) -> str:
        job_id = uuid.uuid4().hex[:12]
        with self._lock:
            self._jobs[job_id] = {"status": "running"}
        self._pool.submit(self._execute_audit, job_id, req)
        return job_id

    def status(self, job_id: str) -> Optional[dict]:
        with self._lock:
            return self._jobs.get(job_id)

    def _execute(self, job_id: str, req: RunRequest) -> None:
        try:
            summary = run_branch(
                req.species, branch=req.branch, scenario=req.scenario, seed=req.seed,
                dry_run=not (req.render or req.space), mock=req.mock, space=req.space,
            )
            timeline = json.loads((from_root(summary["out_dir"]) / "timeline.json").read_text())
        except Exception as e:  # surfaced verbatim to the UI
            with self._lock:
                self._jobs[job_id] = {"status": "error", "error": str(e)}
            return
        # Persistence must never fail a run that rendered successfully — the
        # artifacts are already on disk; history is best-effort.
        try:
            self._persist(job_id, summary)
        except Exception as e:
            logging.getLogger("whatif").warning("run %s persisted FAILED: %s", job_id, e)
            summary = {**summary, "persist_error": str(e)}
        with self._lock:
            self._jobs[job_id] = {"status": "done", "summary": summary, "result": timeline}

    def _execute_audit(self, job_id: str, req: AuditRequest) -> None:
        from .audit import run_audit

        try:
            def progress(stage: str) -> None:
                with self._lock:
                    self._jobs[job_id] = {"status": "running", "stage": stage}

            out = run_audit(req.species, seed=req.seed, dry_run=not req.render, mock=req.mock,
                            progress=progress)
        except Exception as e:  # surfaced verbatim to the UI
            with self._lock:
                self._jobs[job_id] = {"status": "error", "error": str(e)}
            return
        summary = out["summary"]
        try:
            self._persist(job_id, summary)
        except Exception as e:
            logging.getLogger("whatif").warning("audit %s persisted FAILED: %s", job_id, e)
            summary = {**summary, "persist_error": str(e)}
        with self._lock:
            self._jobs[job_id] = {"status": "done", "summary": summary,
                                  "result": out["result"], "audit": out["audit"]}

    # -- persistence -----------------------------------------------------------

    def _persist(self, job_id: str, summary: dict) -> None:
        enf = summary["enforcement"]
        record = RunRecord(
            id=job_id,
            species=summary["species"],
            branch=summary["branch"],
            seed=summary["seed"],
            renderer=summary["renderer"],
            out_dir=summary["out_dir"],
            severity=enf["severity"],
            closest_approach_m=enf["closest_approach_m"],
            seconds_inside_buffer=enf["seconds_inside_buffer"],
            risk_flags=summary["risk_flags"],
            summary=summary,
        )
        for clip in summary["clips"] + [summary["aftermath"]]:
            record.clips.append(ClipRecord(
                name=clip["entry"], status=clip["status"],
                video_path=clip.get("video"), error=clip.get("error")))
        for m in summary["monitor"]:
            record.monitor_results.append(MonitorRecord(
                clip=m["clip"], status=m["status"],
                regenerations=m.get("regenerations", 0),
                verdict=m.get("verdict", {})))
        with get_session() as session:
            session.add(record)
            session.commit()

    def recent_runs(self, limit: int = 50) -> list[RunRecord]:
        from sqlalchemy.orm import selectinload

        with get_session() as session:
            return list(
                session.query(RunRecord)
                .options(selectinload(RunRecord.clips),
                         selectinload(RunRecord.monitor_results))
                .order_by(RunRecord.created_at.desc())
                .limit(limit)
            )


orchestrator = Orchestrator()
