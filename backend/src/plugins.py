"""The base every plug-in kind builds on: settings, and a registry of plug-ins by name.

Each kind (Strategy, DataSource, CoinFilter, Enricher, Notifier) is an abstract subclass of
Plugin with its own `registry`. A concrete plug-in sets `name` (and `settings_model` if it
has settings); defining the class registers it, so a scan setup can refer to it by name.
"""

from __future__ import annotations

import inspect
from abc import ABC
from collections.abc import Mapping
from typing import Any, ClassVar, Self

from pydantic import BaseModel, SecretStr

from backend.src.exceptions.errors import PluginDefinitionError, UnknownPlugin
from backend.src.schemas import NoSettings, PluginChoice


class Plugin(ABC):
    """Base of every plug-in kind."""

    kind: ClassVar[str] = "plugin"
    name: ClassVar[str]
    settings_model: ClassVar[type[BaseModel]] = NoSettings
    registry: ClassVar[dict[str, type[Plugin]]] = {}

    def __init__(self, settings: BaseModel | Mapping[str, Any] | None = None) -> None:
        self.settings = self.settings_model.model_validate(settings or {})

    def __init_subclass__(cls, **kwargs: Any) -> None:  # noqa: ANN401
        super().__init_subclass__(**kwargs)
        if inspect.isabstract(cls):
            return
        name = cls.__dict__.get("name")
        if not name:
            raise PluginDefinitionError(f"{cls.__name__} must set a `name` to be registered")
        if name in cls.registry:
            raise PluginDefinitionError(f"two {cls.kind} plug-ins are named {name!r}")
        cls.registry[name] = cls

    @classmethod
    def get(cls, name: str) -> type[Self]:
        """The registered plug-in class of this kind with that name."""
        try:
            return cls.registry[name]  # type: ignore[return-value]
        except KeyError:
            known = ", ".join(sorted(cls.registry)) or "none"
            raise UnknownPlugin(f"no {cls.kind} plug-in named {name!r} (known: {known})") from None

    @classmethod
    def names(cls) -> list[str]:
        return sorted(cls.registry)

    @classmethod
    def secret_settings(cls) -> set[str]:
        """Settings typed SecretStr (bot tokens and the like): stored encrypted, never shown."""
        fields = cls.settings_model.model_fields
        return {name for name, f in fields.items() if f.annotation is SecretStr}

    @classmethod
    def from_choice(cls, choice: PluginChoice) -> Self:
        """A ready plug-in of this kind, from a name and settings in a scan setup."""
        return cls.get(choice.name)(choice.settings)
