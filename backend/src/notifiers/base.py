"""What every notifier plug-in looks like."""

from __future__ import annotations

from abc import abstractmethod
from typing import ClassVar

from backend.src.plugins import Plugin
from backend.src.schemas import NotifierSettings, Side, Signal


class Notifier(Plugin):
    """Delivers signals somewhere. A new channel only has to write `send()`."""

    kind = "notifier"
    registry: ClassVar = {}
    settings_model = NotifierSettings

    @property
    def show_notes(self) -> bool:
        return bool(getattr(self.settings, "show_notes", True))

    @abstractmethod
    def send(self, text: str) -> bool:
        """Delivers one message. True when it arrived."""

    def render(self, signal: Signal) -> str:
        """Plain-text message for a signal. Override for a channel's own formatting."""
        lines = [title(signal)]
        if signal.headline:
            lines.append(signal.headline)
        lines += price_lines(signal)
        if self.show_notes:
            lines += signal.notes
        lines += [f"{key}: {value}" for key, value in signal.extras.items()]
        return "\n".join(lines)

    def notify(self, signal: Signal) -> bool:
        return self.send(self.render(signal))


def title(signal: Signal) -> str:
    side = "LONG" if signal.side == Side.LONG else "SHORT"
    return f"{signal.symbol} {side} {signal.timeframe}"


def price(value: float, decimals: int | None) -> str:
    return f"{value:g}" if decimals is None else f"{value:.{decimals}f}"


def price_lines(signal: Signal) -> list[str]:
    d = signal.decimals
    pairs = (("Entry", signal.entry), ("SL", signal.sl), ("TP1", signal.tp1), ("TP2", signal.tp2))
    return [f"{label} {price(value, d)}" for label, value in pairs]
