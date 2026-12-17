"""Telegram alert channel: the message text matches what the scanner always sent."""

from __future__ import annotations

from typing import cast

from backend.src.notifiers.telegram import Telegram
from backend.src.schemas import SignalEvent
from backend.src.strategies.momentum_v4.plugin import to_signal

EVENT = cast(SignalEvent, {
    "i": 0, "ot": 0, "dir": 1, "kind": "trend", "half": False, "eff": 1, "h_reg": 1, "h1_reg": 1,
    "width": 0.0, "entry": 57.98, "sl": 56.12, "tp1": 59.84, "tp2": 61.7, "dist_r": 2.3, "dist_s": 999.0,
})


def test_message_lists_levels_with_coin_decimals() -> None:
    signal = to_signal("SOLUSDT", "30m", EVENT)
    signal.decimals = 3
    signal.extras["MEXC"] = "yes"
    assert Telegram().render(signal).splitlines() == [
        "SOLUSDT LONG 30m",
        "Condition: Trend (4H UP, 1H UP)",
        "Entry 57.980",
        "SL 56.120",
        "TP1 59.840",
        "TP2 61.700",
        "Next resistance 2.3 ATR | next support none",
        "MEXC: yes",
    ]


def test_notes_can_be_switched_off() -> None:
    text = Telegram({"show_notes": False}).render(to_signal("SOLUSDT", "30m", EVENT))
    assert "Next resistance" not in text
