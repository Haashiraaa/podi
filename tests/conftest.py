"""Shared test setup for every test folder. Backend tests are laid out like the plug-ins:

    tests/backend/strategies/<strategy>/   tests/backend/sources/<source>/
    tests/backend/filters/                 tests/backend/enrichers/
    tests/backend/notifiers/<channel>/     tests/backend/engine/

The database: tests only ever use TEST_DATABASE_URL. Before any app module is imported,
DATABASE_URL is replaced with the test database (one copy per xdist worker: podi_gw0_test, ...),
so even app code that opens its own session lands there. The run stops if the test database
name does not end in _test or is the real database. Without TEST_DATABASE_URL, DATABASE_URL
points nowhere and the database tests are skipped.
"""
from __future__ import annotations

import os
import re
from collections.abc import Callable, Iterator
from email.message import EmailMessage

import numpy as np
import pandas as pd
import pytest
from cryptography.fernet import Fernet
from dotenv import dotenv_values
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.orm import Session

NOWHERE = "postgresql+psycopg://no-database-in-tests@invalid.invalid/nowhere_test"
REAL_KEY = "_PODI_REAL_DATABASE_URL"  # the real URL, kept aside for xdist workers


def setting(name: str) -> str:
    return os.environ.get(name) or str(dotenv_values(".env").get(name) or "")


def test_database_url() -> tuple[str, str | None]:
    """The URL tests use, and an error that must stop the run (or None)."""
    raw = setting("TEST_DATABASE_URL")
    if not raw:
        return NOWHERE, None
    url = make_url(raw)
    name = url.database or ""
    real = os.environ.get(REAL_KEY, "")
    if not name.endswith("_test"):
        return NOWHERE, f"Refusing to run: the test database name must end in '_test' (got '{name}')"
    if real and make_url(real).database == name and make_url(real).host == url.host:
        return NOWHERE, "Refusing to run: TEST_DATABASE_URL is the same database as DATABASE_URL"
    worker = os.environ.get("PYTEST_XDIST_WORKER")
    per_worker = url.set(database=f"{name.removesuffix('_test')}_{worker}_test") if worker else url
    return per_worker.render_as_string(hide_password=False), None


def point_app_at_test_database() -> str | None:
    """Runs on import, before any test module imports the app."""
    os.environ.setdefault(REAL_KEY, setting("DATABASE_URL"))
    url, error = test_database_url()
    os.environ["DATABASE_URL"] = url
    return error


CONFIG_ERROR = point_app_at_test_database()
os.environ["JWT_SECRET"] = "tests-only-" + "x" * 32  # never the real one
os.environ["ENCRYPTION_KEY"] = Fernet.generate_key().decode()  # never the real one
os.environ["MAIL_SMTP_HOST"] = ""  # email stays off, even if .env sets it; see the outbox fixture


def pytest_configure(config: pytest.Config) -> None:
    if CONFIG_ERROR:
        pytest.exit(CONFIG_ERROR, returncode=2)


MS = {"30m": 1_800_000, "1h": 3_600_000, "4h": 14_400_000}


def make_candles(interval: str, n: int, seed: int, drift: float) -> pd.DataFrame:
    """A seeded random walk with a trend, in the same columns the Binance source returns."""
    rng = np.random.default_rng(seed)
    step = MS[interval]
    start = 1_700_000_000_000 - (1_700_000_000_000 % step)
    rets = drift + rng.normal(0, 0.004, n)
    close = 100 * np.exp(np.cumsum(rets))
    open_ = np.concatenate(([close[0]], close[:-1]))
    spread = np.abs(rng.normal(0, 0.003, n)) * close
    high = np.maximum(open_, close) + spread
    low = np.minimum(open_, close) - spread
    ot = start + step * np.arange(n, dtype="int64")
    return pd.DataFrame({"ot": ot, "open": open_, "high": high, "low": low,
                         "close": close, "ct": ot + step - 1})


@pytest.fixture
def candles() -> Callable[..., pd.DataFrame]:
    """Factory: candles(interval, n, seed=0, drift=0.0)."""
    def build(interval: str, n: int, seed: int = 0, drift: float = 0.0) -> pd.DataFrame:
        return make_candles(interval, n, seed, drift)
    return build


@pytest.fixture(params=[(1, 0.0006), (2, -0.0006), (3, 0.0)], ids=["up", "down", "flat"])
def frames(request: pytest.FixtureRequest) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """30m, 4h and 1h candles for one market, ending together. Returns (df30, df4h, df1h)."""
    seed, drift = request.param
    df30 = make_candles("30m", 300, seed, drift)
    df1h = make_candles("1h", 300, seed + 10, drift * 2)
    df4h = make_candles("4h", 200, seed + 20, drift * 8)
    end = int(df30["ot"].iloc[-1])
    for df, step in ((df1h, MS["1h"]), (df4h, MS["4h"])):
        shift = end - int(df["ot"].iloc[-1])
        shift -= shift % step
        df["ot"] += shift
        df["ct"] += shift
    return df30, df4h, df1h


# --------------------------------------------------------------------------------------
# Database
# --------------------------------------------------------------------------------------
def ensure_database(url: URL) -> None:
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        found = conn.scalar(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": url.database})
        if not found:
            conn.execute(text(f'CREATE DATABASE "{url.database}"'))
    admin.dispose()


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    """The test database with every table, fresh for the run. Skips without TEST_DATABASE_URL."""
    from backend.src.db.orm import tables  # noqa: F401  (registers every table)
    from backend.src.db.orm.base import Base

    if os.environ["DATABASE_URL"] == NOWHERE:
        pytest.skip("TEST_DATABASE_URL is not set: database tests skipped")
    url = make_url(os.environ["DATABASE_URL"])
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


@pytest.fixture
def client(db: Session) -> Iterator[TestClient]:
    """A test client of the API whose requests use the test's own database session."""
    from backend.src.db.session import get_db, get_sessions
    from backend.src.main import app
    from backend.src.security.ratelimit import RateLimiter, get_limiter

    def same_session() -> Iterator[Session]:
        yield db

    app.dependency_overrides[get_db] = same_session
    app.dependency_overrides[get_limiter] = lambda: RateLimiter(lambda: db)
    app.dependency_overrides[get_sessions] = lambda: lambda: db  # background work too
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


# --------------------------------------------------------------------------------------
# Email
# --------------------------------------------------------------------------------------
class Outbox:
    """Every email the app 'sent' during a test. Nothing leaves the machine: the SMTP
    connection is replaced by a fake that files each message here."""

    def __init__(self) -> None:
        self.messages: list[EmailMessage] = []
        self.logins: list[tuple[str, str]] = []
        self.error: Exception | None = None  # set it to make sending fail

    def to(self, address: str) -> list[EmailMessage]:
        return [m for m in self.messages if m["To"] == address]

    def token_in(self, message: EmailMessage) -> str:
        """The token from the link in an email."""
        found = re.search(r"#token=([A-Za-z0-9_-]+)", str(message.get_content()))
        assert found, "no link with a token in the email"
        return found.group(1)


class FakeSmtp:
    def __init__(self, outbox: Outbox) -> None:
        self.outbox = outbox

    def __enter__(self) -> FakeSmtp:
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def login(self, user: str, password: str) -> None:
        self.outbox.logins.append((user, password))

    def send_message(self, message: EmailMessage) -> None:
        if self.outbox.error is not None:
            raise self.outbox.error
        self.outbox.messages.append(message)


@pytest.fixture
def outbox(monkeypatch: pytest.MonkeyPatch) -> Outbox:
    """Turns email on, with made-up MAIL_* values, and catches what is sent."""
    from backend.src.config import get_settings
    from backend.src.mail import sender

    box = Outbox()
    settings = get_settings()
    for name, value in {"mail_smtp_host": "smtp.test", "mail_smtp_user": "me@podi.test",
                        "mail_smtp_password": "mail-password", "mail_from": "podi <me@podi.test>",
                        "app_base_url": "https://podi.test/"}.items():
        monkeypatch.setattr(settings, name, value)
    monkeypatch.setattr(sender, "connect", lambda config: FakeSmtp(box))
    return box
