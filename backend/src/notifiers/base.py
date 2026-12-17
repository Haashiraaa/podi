"""What every notifier plug-in looks like."""

from __future__ import annotations

from abc import abstractmethod
from typing import ClassVar

from backend.src.plugins import Plugin
from backend.src.schemas import Side, Signal


class Notifier(Plugin):
    """Delivers signals somewhere. A new channel only has to write `send()`."""

    kind = "notifier"
    registry: ClassVar = {}

    @abstractmethod
    def send(self, text: str) -> bool:
        """Delivers one message. True when it arrived."""

    def render(self, signal: Signal) -> str:
        """Plain-text message for a signal. Override for a channel's own formatting."""
        side = "LONG" if signal.side == Side.LONG else "SHORT"
        lines = [
            f"{signal.symbol} {side} {signal.timeframe}",
            f"Entry {signal.entry:g}",
            f"SL {signal.sl:g}",
            f"TP1 {signal.tp1:g}",
            f"TP2 {signal.tp2:g}",
        ]
        lines += [f"{key}: {value}" for key, value in signal.extras.items()]
        return "\n".join(lines)

    def notify(self, signal: Signal) -> bool:
        return self.send(self.render(signal))
