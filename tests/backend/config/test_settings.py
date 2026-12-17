"""Server settings."""

from __future__ import annotations

import pytest

from backend.src.config.settings import Settings
from backend.src.exceptions.errors import DatabaseNotConfigured


def test_database_url_is_required_only_when_asked() -> None:
    settings = Settings(_env_file=None, database_url="")  # pyright: ignore[reportCallIssue]
    with pytest.raises(DatabaseNotConfigured, match="DATABASE_URL"):
        settings.require_database()


def test_reads_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@h/db")
    monkeypatch.setenv("DB_POOL_SIZE", "3")
    settings = Settings(_env_file=None)  # pyright: ignore[reportCallIssue]
    assert settings.require_database() == "postgresql+psycopg://u:p@h/db"
    assert settings.db_pool_size == 3
