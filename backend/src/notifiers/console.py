"""Prints signals instead of sending them: for dry runs and local checks."""

from __future__ import annotations

from backend.src.notifiers.base import Notifier


class Console(Notifier):
    """Writes each message to standard output."""

    name = "console"

    def send(self, text: str) -> bool:
        print("\n" + text)
        return True
