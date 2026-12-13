"""ORM models: every completed simulation run is persisted with its clips and
monitor verdicts, so the UI can list run history and replays survive restarts."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


class RunRecord(Base):
    __tablename__ = "runs"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)  # job id
    species: Mapped[str] = mapped_column(String(64), index=True)
    branch: Mapped[str] = mapped_column(String(64), index=True)
    seed: Mapped[int] = mapped_column(Integer)
    renderer: Mapped[str] = mapped_column(String(32))
    out_dir: Mapped[str] = mapped_column(String(255))
    severity: Mapped[str] = mapped_column(String(32))
    closest_approach_m: Mapped[float] = mapped_column(Float)
    seconds_inside_buffer: Mapped[float] = mapped_column(Float)
    risk_flags: Mapped[dict] = mapped_column(JSON)
    summary: Mapped[dict] = mapped_column(JSON)  # full summary.json payload
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc))

    clips: Mapped[list["ClipRecord"]] = relationship(
        back_populates="run", cascade="all, delete-orphan")
    monitor_results: Mapped[list["MonitorRecord"]] = relationship(
        back_populates="run", cascade="all, delete-orphan")


class ClipRecord(Base):
    __tablename__ = "clips"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"), index=True)
    name: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(32))  # rendered|cached|dry_run|fallback_rendered|blocked|error
    video_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    error: Mapped[str | None] = mapped_column(String(512), nullable=True)

    run: Mapped[RunRecord] = relationship(back_populates="clips")


class MonitorRecord(Base):
    __tablename__ = "monitor_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"), index=True)
    clip: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(32))  # verified|unverified|unscored
    regenerations: Mapped[int] = mapped_column(Integer, default=0)
    verdict: Mapped[dict] = mapped_column(JSON)

    run: Mapped[RunRecord] = relationship(back_populates="monitor_results")
