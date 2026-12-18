"""Database connections. Nothing connects until a session is first asked for, so the
command line scanner keeps working without a database."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from backend.src.config import get_settings


@lru_cache
def get_engine() -> Engine:
    settings = get_settings()
    return create_engine(
        settings.require_database(),
        pool_pre_ping=True,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
    )


@lru_cache
def session_factory() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False)


def create_session() -> Session:
    return session_factory()()


def get_db() -> Iterator[Session]:
    """FastAPI dependency (phase 4): one session per request, always closed."""
    with create_session() as session:
        yield session


def get_sessions() -> Callable[[], Session]:
    """FastAPI dependency for work that runs after the answer (background tasks): a way to
    open sessions of its own. Tests override it to hand out their own session."""
    return create_session
