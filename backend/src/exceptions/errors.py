"""Every custom error in podi. Catch PodiError to catch them all.

Each one also subclasses the built-in error it replaces, so `except KeyError` and the like
keep working.
"""

from __future__ import annotations


class PodiError(Exception):
    """Base of every podi error."""


# --------------------------------------------------------------------------------------
# Settings
# --------------------------------------------------------------------------------------
class ConfigError(PodiError, RuntimeError):
    """A required server setting is missing or wrong."""


class DatabaseNotConfigured(ConfigError):
    """DATABASE_URL is not set."""


class EncryptionError(PodiError):
    """A secret could not be encrypted or decrypted (missing or wrong ENCRYPTION_KEY).
    Its message never includes the secret."""


# --------------------------------------------------------------------------------------
# Plug-ins
# --------------------------------------------------------------------------------------
class PluginError(PodiError):
    """A plug-in is defined or picked wrongly."""


class PluginDefinitionError(PluginError, TypeError):
    """A plug-in class has no name, or its name is already taken in its kind."""


class UnknownPlugin(PluginError, KeyError):
    """No plug-in of that kind is registered under that name."""

    def __str__(self) -> str:  # KeyError would wrap the message in quotes
        return str(self.args[0]) if self.args else ""


# --------------------------------------------------------------------------------------
# Data sources
# --------------------------------------------------------------------------------------
class SourceError(PodiError, RuntimeError):
    """An exchange did not give the data."""


class LocationBlocked(SourceError):
    """The exchange refuses requests from this server's country (Binance: HTTP 451)."""


class RequestFailed(SourceError):
    """A request still failed after every retry."""


# --------------------------------------------------------------------------------------
# Notifiers
# --------------------------------------------------------------------------------------
class NotifierError(PodiError, RuntimeError):
    """A channel cannot deliver messages."""


class NotifierNotConfigured(NotifierError):
    """A channel is missing what it needs to send, such as a bot token."""


# --------------------------------------------------------------------------------------
# Email to users
# --------------------------------------------------------------------------------------
class MailError(PodiError):
    """An email could not be sent (the mail server refused it, or the network failed)."""


class MailNotConfigured(MailError):
    """The MAIL_* settings are not all filled in, so email to users is off."""


# --------------------------------------------------------------------------------------
# API
# --------------------------------------------------------------------------------------
class RequestRateLimited(PodiError):
    """A caller made too many attempts (the API answers 429 with Retry-After)."""

    def __init__(self, retry_after: int) -> None:
        self.retry_after = retry_after
        super().__init__(f"Too many attempts. Try again in {wait_text(retry_after)}.")


def wait_text(seconds: int) -> str:
    if seconds < 60:
        return f"{seconds} second{'s' if seconds != 1 else ''}"
    minutes = (seconds + 59) // 60
    return f"{minutes} minute{'s' if minutes != 1 else ''}"
