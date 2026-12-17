"""Custom errors, all defined in errors.py."""

from backend.src.exceptions.errors import (
    ConfigError,
    DatabaseNotConfigured,
    LocationBlocked,
    NotifierError,
    NotifierNotConfigured,
    PluginDefinitionError,
    PluginError,
    PodiError,
    RequestFailed,
    SourceError,
    UnknownPlugin,
)

__all__ = [
    "ConfigError",
    "DatabaseNotConfigured",
    "LocationBlocked",
    "NotifierError",
    "NotifierNotConfigured",
    "PluginDefinitionError",
    "PluginError",
    "PodiError",
    "RequestFailed",
    "SourceError",
    "UnknownPlugin",
]
