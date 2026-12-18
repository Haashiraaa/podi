"""The shared logger's error log: entries land as JSON lines, and a log failure never raises."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.src import logger as podi_logger
from backend.src.config import get_settings


@pytest.fixture
def log_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    monkeypatch.setattr(get_settings(), "error_log_dir", str(tmp_path))
    podi_logger.get_error_log.cache_clear()
    yield tmp_path
    podi_logger.get_error_log.cache_clear()


def entries(log_dir: Path) -> list[dict[str, object]]:
    return [json.loads(line) for line in (log_dir / "errors_log.jsonl").read_text().splitlines()]


def test_an_error_is_saved_with_its_context(log_dir: Path) -> None:
    try:
        raise ValueError("boom")
    except ValueError as exc:
        podi_logger.report_error("scan failed", exc, "scheduler: setup 1 scan")
    [entry] = entries(log_dir)
    assert "boom" in json.dumps(entry) and "scheduler: setup 1 scan" in json.dumps(entry)


def test_a_broken_log_never_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken() -> object:
        raise OSError("disk full")

    monkeypatch.setattr(podi_logger, "get_error_log", broken)
    podi_logger.report_error("failed", RuntimeError("x"), "anything")  # no exception


def test_an_unhandled_api_error_is_saved_and_answered_500(log_dir: Path) -> None:
    from backend.src.main import create_app

    app = create_app()

    @app.get("/api/explode")
    def explode() -> None:
        raise RuntimeError("kaboom")

    response = TestClient(app, raise_server_exceptions=False).get("/api/explode")
    assert response.status_code == 500 and "kaboom" not in response.text
    assert "GET /api/explode" in json.dumps(entries(log_dir))
