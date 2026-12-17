"""The default notifier behaviour every channel inherits."""

from __future__ import annotations

from typing import ClassVar

from backend.src.notifiers.base import Notifier
from backend.src.schemas import Side, Signal, SignalKind


class Inbox(Notifier):
    name = "test_inbox"
    sent: ClassVar[list[str]] = []

    def send(self, text: str) -> bool:
        self.sent.append(text)
        return True


def signal(**extra: object) -> Signal:
    return Signal.model_validate({
        "symbol": "BTCUSDT", "timeframe": "30m", "side": Side.SHORT, "kind": SignalKind.TREND,
        "entry": 100.5, "sl": 102, "tp1": 99, "tp2": 97.5, "candle_open_time": 0, **extra})


def test_render_without_decimals_or_strategy_lines() -> None:
    text = Inbox().render(signal(extras={"MEXC": "yes"}))
    assert text.splitlines() == ["BTCUSDT SHORT 30m", "Entry 100.5", "SL 102", "TP1 99", "TP2 97.5", "MEXC: yes"]


def test_render_places_headline_and_notes() -> None:
    text = Inbox().render(signal(decimals=2, headline="Condition: X", notes=["Note"]))
    assert text.splitlines() == ["BTCUSDT SHORT 30m", "Condition: X", "Entry 100.50", "SL 102.00",
                                 "TP1 99.00", "TP2 97.50", "Note"]


def test_notify_sends_the_rendered_text() -> None:
    inbox = Inbox()
    assert inbox.notify(signal())
    assert inbox.sent[-1].startswith("BTCUSDT SHORT")
