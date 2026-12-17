"""scripts/setup/database.py against a real Postgres, on throwaway databases."""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, make_url

from backend.src.config import Settings
from scripts.setup import database as setup_db
from scripts.setup import env_file


@pytest.fixture(autouse=True)
def no_real_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The script never reads or writes the repository's .env during tests."""
    monkeypatch.setattr(setup_db, "ENV_FILE", tmp_path / ".env")
    monkeypatch.setattr(setup_db.main, "__defaults__", (input, tmp_path / ".env"))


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


def test_missing_urls_are_written_to_the_top_of_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("TEST_DATABASE_URL", raising=False)
    env = tmp_path / ".env"
    env.write_text("TELEGRAM_CHAT_ID=1\nTEST_DATABASE_URL=\n")
    setup_db.write_env_urls(env)
    lines = env.read_text().splitlines()
    main, test = make_url(lines[1].split("=", 1)[1]), make_url(lines[2].split("=", 1)[1])
    assert lines[0].startswith("# Postgres") and lines[-1] == "TELEGRAM_CHAT_ID=1"
    assert (main.database, test.database) == ("podi", "podi_test")
    assert (main.username, test.username) == ("podi", "podi_test")
    assert main.password != test.password
    assert all(len(u.password or "") == 48 and int(u.password or "", 16) for u in (main, test))
    assert "TEST_DATABASE_URL=" not in lines[3:]


def test_existing_url_is_kept_and_its_host_reused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("TEST_DATABASE_URL", raising=False)
    env = tmp_path / ".env"
    env.write_text("DATABASE_URL=postgresql+psycopg://me:secret@db:5433/mine\n")
    setup_db.write_env_urls(env)
    test = make_url(env.read_text().splitlines()[1].split("=", 1)[1])
    assert (test.host, test.port, test.username, test.database) == ("db", 5433, "podi_test", "podi_test")
    assert test.password != "secret"
    before = env.read_text()
    setup_db.write_env_urls(env)
    assert env.read_text() == before


def test_sudo_creates_or_updates_the_user(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[list[str]] = []
    monkeypatch.setattr(setup_db.subprocess, "check_call", calls.append)
    setup_db.sudo_create_role(make_url("postgresql+psycopg://podi:pa'ss@localhost/podi"))
    command = calls[0]
    assert command[:4] == ["sudo", "-u", "postgres", "psql"]
    assert "ALTER ROLE \"podi\"" in command[-1] and "CREATE ROLE \"podi\"" in command[-1]
    assert "PASSWORD 'pa''ss'" in command[-1]
    assert 'ALTER DATABASE "podi" OWNER TO "podi"' in command[-1]


def test_password_falls_back_without_openssl(monkeypatch: pytest.MonkeyPatch) -> None:
    def missing(*args: object, **kwargs: object) -> None:
        raise FileNotFoundError("openssl")

    monkeypatch.setattr(env_file.subprocess, "run", missing)
    assert len(setup_db.new_password()) == 48
