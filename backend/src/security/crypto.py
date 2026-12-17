"""Encrypts secrets kept in the database, such as bot tokens (Fernet, with key rotation).

ENCRYPTION_KEY holds one or more keys, newest first: "newkey,oldkey". New values use the first
key; any listed key can still decrypt, so a new key can be added without losing old secrets.
"""

from __future__ import annotations

from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from backend.src.config import get_settings
from backend.src.exceptions.errors import EncryptionError


class Crypto:
    def __init__(self, keys: str) -> None:
        try:
            fernets = [Fernet(key.strip().encode()) for key in keys.split(",") if key.strip()]
        except ValueError:
            raise EncryptionError("ENCRYPTION_KEY is not a valid key list") from None
        if not fernets:
            raise EncryptionError("ENCRYPTION_KEY has no keys")
        self._fernet = MultiFernet(fernets)

    def encrypt(self, plaintext: str) -> str:
        return self._fernet.encrypt(plaintext.encode()).decode()

    def decrypt(self, token: str) -> str:
        try:
            return self._fernet.decrypt(token.encode()).decode()
        except InvalidToken:
            raise EncryptionError("could not decrypt a stored secret (wrong ENCRYPTION_KEY?)") from None

    def rotate(self, token: str) -> str:
        """The same secret, encrypted again with the newest key."""
        try:
            return self._fernet.rotate(token.encode()).decode()
        except InvalidToken:
            raise EncryptionError("could not re-encrypt a stored secret") from None


@lru_cache(maxsize=1)
def get_crypto() -> Crypto:
    return Crypto(get_settings().require_encryption_key())
