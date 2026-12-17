"""scripts/setup_db.py against a real Postgres, on throwaway databases."""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, make_url

from backend.src.config import Settings
from scripts import setup_db


@pytest.fixture
def urls(monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[URL, URL]]:
    """Main and test URLs for two scratch databases, dropped again afterwards."""
    raw = os.environ.get("TEST_DATABASE_URL") or Settings().test_database_url
    if not raw:
        pytest.skip("TEST_DATABASE_URL is not set")
    worker = os.environ.get("PYTEST_XDIST_WORKER", "solo")
    base = make_url(raw)
    main, test = (base.set(database=f"podi_script_{worker}_{kind}") for kind in ("main", "test"))
    monkeypatch.setenv("DATABASE_URL", main.render_as_string(hide_password=False))
    monkeypatch.setenv("TEST_DATABASE_URL", test.render_as_string(hide_password=False))
    yield main, test
    setup_db.main(["--drop", "--yes"])


def exists(url: URL) -> bool:
    engine = create_engine(url.set(database="postgres"))
    with engine.connect() as conn:
        found = conn.scalar(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": url.database})
    engine.dispose()
    return bool(found)


def test_creates_both_then_drops_one(urls: tuple[URL, URL]) -> None:
    main, test = urls
    assert setup_db.main([]) == 0
    assert exists(main) and exists(test)
    setup_db.main(["--drop", "--test"])
    assert exists(main) and not exists(test)


def test_create_one_and_run_again_is_harmless(urls: tuple[URL, URL], capsys: pytest.CaptureFixture[str]) -> None:
    main, test = urls
    setup_db.main(["--test"])
    setup_db.main(["--test"])
    assert exists(test) and not exists(main)
    assert "already exists" in capsys.readouterr().out


def test_main_is_kept_unless_its_name_is_typed(urls: tuple[URL, URL]) -> None:
    main, _ = urls
    setup_db.main(["--main"])
    setup_db.main(["--drop", "--main"], ask=lambda prompt: "no")
    assert exists(main)
    setup_db.main(["--drop", "--main"], ask=lambda prompt: str(main.database))
    assert not exists(main)


def test_reset_recreates(urls: tuple[URL, URL]) -> None:
    main, test = urls
    setup_db.main([])
    assert setup_db.main(["--reset", "--yes"]) == 0
    assert exists(main) and exists(test)


def test_test_name_must_end_in_test(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TEST_DATABASE_URL", "postgresql+psycopg://u:p@localhost/podi")
    with pytest.raises(SystemExit, match="must end in _test"):
        setup_db.main(["--test"])


def test_missing_url_is_named(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "")
    with pytest.raises(SystemExit, match="DATABASE_URL not set"):
        setup_db.main(["--main"])
