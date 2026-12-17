"""Tests never reach the real database."""

from __future__ import annotations

import os

from sqlalchemy.engine import make_url

from backend.src.config.settings import Settings
from tests.conftest import NOWHERE, REAL_KEY


def test_app_settings_point_at_a_test_database() -> None:
    url = Settings().database_url
    assert url == os.environ["DATABASE_URL"]
    assert url == NOWHERE or (make_url(url).database or "").endswith("_test")


def test_the_real_database_is_never_the_one_in_use() -> None:
    real = os.environ.get(REAL_KEY)
    if real:
        assert make_url(real).database != make_url(Settings().database_url).database
