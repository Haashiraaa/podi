"""Secrets encrypt, decrypt, survive a key rotation, and never leak in errors."""

from __future__ import annotations

import pytest
from cryptography.fernet import Fernet

from backend.src.exceptions.errors import EncryptionError
from backend.src.security.crypto import Crypto

OLD, NEW = Fernet.generate_key().decode(), Fernet.generate_key().decode()


def test_round_trip_and_rotation() -> None:
    sealed = Crypto(OLD).encrypt("123:token")
    assert "123:token" not in sealed
    rotated = Crypto(f"{NEW},{OLD}")
    assert rotated.decrypt(sealed) == "123:token"
    assert Crypto(NEW).decrypt(rotated.rotate(sealed)) == "123:token"


def test_a_wrong_key_fails_without_the_secret_in_the_message() -> None:
    sealed = Crypto(OLD).encrypt("123:token")
    with pytest.raises(EncryptionError) as caught:
        Crypto(NEW).decrypt(sealed)
    assert "123:token" not in str(caught.value) and sealed not in str(caught.value)


def test_bad_or_missing_keys_are_refused() -> None:
    for keys in ("", " , ", "not-a-key"):
        with pytest.raises(EncryptionError):
            Crypto(keys)
