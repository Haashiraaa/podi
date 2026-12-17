"""Login tokens and password hashes."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import jwt
import pytest

from backend.src.config import Settings, get_settings
from backend.src.exceptions.errors import ConfigError
from backend.src.security.passwords import hash_password, verify_password
from backend.src.security.tokens import ALGORITHM, create_access_token, decode_access_token


def test_a_token_names_its_user() -> None:
    claims = decode_access_token(create_access_token(42))
    assert claims is not None and claims.user_id == 42


def test_expired_and_forged_tokens_are_refused() -> None:
    old = datetime.now(UTC) - timedelta(minutes=get_settings().jwt_expire_minutes + 1)
    assert decode_access_token(create_access_token(1, now=old)) is None
    forged = jwt.encode({"sub": "1", "iat": 0, "exp": 2**40}, "y" * 40, algorithm=ALGORITHM)
    assert decode_access_token(forged) is None
    assert decode_access_token("garbage") is None


def test_a_short_secret_is_refused() -> None:
    with pytest.raises(ConfigError, match="scripts.setup.jwt_secret"):
        Settings(jwt_secret="short").require_jwt_secret()


def test_passwords_verify_only_when_right() -> None:
    hashed = hash_password("correct horse")
    assert verify_password(hashed, "correct horse")
    assert not verify_password(hashed, "wrong")
    assert not verify_password("not-a-hash", "correct horse")
