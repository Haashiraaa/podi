"""A real Postgres for the database tests, and only for them.

They run against TEST_DATABASE_URL and skip when it is not set, so the rest of the suite
still runs offline. Safety checks before anything is touched:

* the database name must end in ``_test``;
* it must not be the database DATABASE_URL points at.

Each test runs inside a transaction that is rolled back, so tests never see each other's rows.
With ``pytest -n auto`` every worker gets its own database (podi_gw0_test, ...), created on the
fly if your Postgres user may create databases.
"""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest
from dotenv import dotenv_values
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.orm import Session

from backend.src.db.orm import tables  # noqa: F401  (registers every table)
from backend.src.db.orm.base import Base


def setting(name: str) -> str:
    return os.environ.get(name) or dotenv_values(".env").get(name) or ""


def test_url() -> URL:
    """The checked, per-worker test database URL. Skips when none is configured."""
    raw = setting("TEST_DATABASE_URL")
    if not raw:
        pytest.skip("TEST_DATABASE_URL is not set: database tests skipped")
    url = make_url(raw)
    name = url.database or ""
    if not name.endswith("_test"):
        pytest.exit(f"Refusing to run: the test database name must end in '_test' (got '{name}')", 2)
    real = setting("DATABASE_URL")
    if real and make_url(real).database == name and make_url(real).host == url.host:
        pytest.exit("Refusing to run: TEST_DATABASE_URL is the same database as DATABASE_URL", 2)
    worker = os.environ.get("PYTEST_XDIST_WORKER")
    return url.set(database=f"{name.removesuffix('_test')}_{worker}_test") if worker else url


def ensure_database(url: URL) -> None:
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        found = conn.scalar(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": url.database})
        if not found:
            conn.execute(text(f'CREATE DATABASE "{url.database}"'))
    admin.dispose()


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    url = test_url()
    ensure_database(url)
    eng = create_engine(url)
    Base.metadata.drop_all(eng)
    Base.metadata.create_all(eng)
    yield eng
    eng.dispose()


@pytest.fixture
def db(engine: Engine) -> Iterator[Session]:
    """A session whose work is rolled back after the test, commits included."""
    with engine.connect() as conn:
        outer = conn.begin()
        session = Session(bind=conn, join_transaction_mode="create_savepoint", expire_on_commit=False)
        yield session
        session.close()
        outer.rollback()
