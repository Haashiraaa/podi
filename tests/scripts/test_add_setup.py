"""scripts/add_setup.py on a real database."""

from __future__ import annotations

import pytest
from sqlalchemy.orm import Session

from backend.src.db import queries
from scripts import add_setup


@pytest.fixture
def stored(db: Session, monkeypatch: pytest.MonkeyPatch) -> Session:
    monkeypatch.setattr(add_setup, "create_session", lambda: db)
    for var in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "TIMEFRAME", "MIN_VOLUME", "TOP_N"):
        monkeypatch.delenv(var, raising=False)
    return db


def test_stores_a_setup_and_creates_the_account(stored: Session) -> None:
    assert add_setup.main(["--email", "Me@Example.com", "--name", "main", "--top", "20", "--dry-run"]) == 0
    user = queries.user_by_email(stored, "me@example.com")
    assert user is not None and user.password_hash == add_setup.NO_LOGIN
    [setup] = queries.enabled_setups(stored)
    config = queries.setup_config(setup)
    assert config.coin_filter.settings == {"top_n": 20} and config.notifier.name == "console"


def test_names_are_unique_per_account(stored: Session) -> None:
    add_setup.main(["--email", "me@example.com", "--name", "main", "--dry-run"])
    with pytest.raises(SystemExit, match="already has a setup named 'main'"):
        add_setup.main(["--email", "me@example.com", "--name", "main", "--dry-run"])


def test_telegram_settings_are_required_without_dry_run(stored: Session) -> None:
    with pytest.raises(SystemExit, match="TELEGRAM_BOT_TOKEN"):
        add_setup.main(["--email", "me@example.com", "--name", "main"])
