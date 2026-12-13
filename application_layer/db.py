"""Database bootstrap (SQLAlchemy). The URL comes from settings (which loads
.env); defaults to a local SQLite file so the service runs with zero setup."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .settings import settings

DATABASE_URL = settings.database_url

if DATABASE_URL.startswith("sqlite:///"):
    Path(DATABASE_URL.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {},
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def init_db() -> None:
    from . import orm  # noqa: F401 — register mappings

    Base.metadata.create_all(engine)


def get_session() -> Session:
    return SessionLocal()
