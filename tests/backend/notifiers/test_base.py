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


def signal() -> Signal:
    return Signal(symbol="BTCUSDT", timeframe="30m", side=Side.SHORT, kind=SignalKind.TREND,
                  entry=100.5, sl=102, tp1=99, tp2=97.5, candle_open_time=0, extras={"mexc": "yes"})


def test_render_lists_the_trade_and_extras() -> None:
    text = Inbox().render(signal())
    assert text.splitlines() == ["BTCUSDT SHORT 30m", "Entry 100.5", "SL 102", "TP1 99",
                                 "TP2 97.5", "mexc: yes"]


def test_notify_sends_the_rendered_text() -> None:
    inbox = Inbox()
    assert inbox.notify(signal())
    assert inbox.sent[-1].startswith("BTCUSDT SHORT")
