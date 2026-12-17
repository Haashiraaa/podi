"""Notifier channels: a notifier plug-in with its settings, secrets encrypted in the database.

Not imported by notifiers/__init__.py, so the plug-ins stay free of the database.
"""

from __future__ import annotations

import json
from typing import Any

from backend.src.db.orm.tables import NotifierChannel
from backend.src.notifiers.base import Notifier
from backend.src.schemas import PluginChoice
from backend.src.security.crypto import get_crypto


def split_settings(kind: str, settings: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """(public, secret) halves of a channel's settings. Empty secrets are left out."""
    secret_names = Notifier.get(kind).secret_settings()
    public = {k: v for k, v in settings.items() if k not in secret_names}
    secret = {k: v for k, v in settings.items() if k in secret_names and v}
    return public, secret


def seal(secret: dict[str, Any]) -> str:
    return get_crypto().encrypt(json.dumps(secret))


def unseal(token: str) -> dict[str, Any]:
    return json.loads(get_crypto().decrypt(token))


def channel_choice(channel: NotifierChannel) -> PluginChoice:
    """The channel as a notifier choice for a scan, secrets decrypted (memory only)."""
    return PluginChoice(name=channel.kind, settings={**channel.settings, **unseal(channel.secrets)})


def secrets_set(channel: NotifierChannel) -> list[str]:
    """Names of the secrets the channel has, never their values."""
    return sorted(unseal(channel.secrets))
