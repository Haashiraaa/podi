"""Checks a setup's plug-in choices, and keeps secret settings (bot tokens) out of the API.

A secret is any plug-in setting typed SecretStr. Until notifier channels store them
encrypted, the API refuses a setup that carries one and never shows a stored one.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, SecretStr, ValidationError

from backend.src.engine import Plugins
from backend.src.enrichers.base import Enricher
from backend.src.exceptions.errors import UnknownPlugin
from backend.src.filters.base import CoinFilter
from backend.src.notifiers.base import Notifier
from backend.src.plugins import Plugin
from backend.src.schemas import PluginChoice, ScanConfig
from backend.src.sources.base import DataSource
from backend.src.strategies.base import Strategy

KINDS: dict[str, type[Plugin]] = {
    "source": DataSource,
    "coin_filter": CoinFilter,
    "strategy": Strategy,
    "enricher": Enricher,
    "notifier": Notifier,
}


def secret_fields(model: type[BaseModel]) -> set[str]:
    return {name for name, field in model.model_fields.items() if field.annotation is SecretStr}


def choices(config: ScanConfig) -> list[tuple[type[Plugin], PluginChoice]]:
    """Every plug-in choice in a setup, with its kind."""
    single = [(KINDS[k], getattr(config, k)) for k in ("source", "coin_filter", "strategy", "notifier")]
    return single + [(Enricher, choice) for choice in config.enrichers]


def plugin_problem(config: ScanConfig) -> str | None:
    """Why the setup can't run (an unknown plug-in or wrong settings), or None."""
    try:
        Plugins.from_config(config)
    except UnknownPlugin as exc:
        return str(exc)
    except ValidationError as exc:
        return f"wrong plug-in settings: {exc.errors(include_url=False)}"
    return None


def secret_in(config: ScanConfig) -> str | None:
    """The first secret setting the setup sets, named as kind.setting, or None."""
    for kind, choice in choices(config):
        model = kind.get(choice.name).settings_model
        for name in secret_fields(model) & choice.settings.keys():
            if choice.settings[name]:
                return f"{kind.kind}.{name}"
    return None


def without_secrets(raw: dict[str, Any]) -> dict[str, Any]:
    """A stored config as the API shows it: secret settings left out."""
    config = dict(raw)
    for key in ("source", "coin_filter", "strategy", "notifier", "enrichers"):
        if key in config:
            config[key] = strip(config[key])
    return config


def strip(value: Any) -> Any:  # noqa: ANN401  (a choice, or a list of them, as stored JSON)
    if isinstance(value, list):
        return [strip(item) for item in value]
    if not isinstance(value, dict) or "settings" not in value:
        return value
    settings = {k: v for k, v in value["settings"].items() if k not in SECRET_NAMES}
    return {**value, "settings": settings}


def all_secret_names() -> set[str]:
    return {name for kind in KINDS.values() for cls in kind.registry.values()
            for name in secret_fields(cls.settings_model)}


SECRET_NAMES = all_secret_names()
