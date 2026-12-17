"""Notifier plug-ins: deliver signals to a channel such as Telegram."""

from backend.src.notifiers.console import Console
from backend.src.notifiers.telegram import Telegram

__all__ = ["Console", "Telegram"]
