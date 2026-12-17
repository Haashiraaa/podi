"""Notifier plug-ins: deliver signals to a channel such as Telegram."""

from backend.src.notifiers.telegram import Telegram

__all__ = ["Telegram"]
