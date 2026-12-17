"""Momentum v4 signal descriptions, in plain words."""

from __future__ import annotations

from backend.src.schemas import SignalEvent
from backend.src.strategies.momentum_v4.strategy import NO_LEVEL, REG_NAME


def condition_text(event: SignalEvent) -> str:
    """The market condition the signal was given in."""
    h4, h1 = REG_NAME[event["h_reg"]], REG_NAME[event["h1_reg"]]
    if event["kind"] == "range":
        return f"Ranging (4H {h4}, range width {event['width']:.1f} ATR)"
    if event["half"]:
        return f"Transition, half size (4H {h4}, 1H {h1})"
    return f"Trend (4H {h4}, 1H {h1})"


def level_distance(dist: float) -> str:
    return f"{dist:.1f} ATR" if dist < NO_LEVEL else "none"


def levels_text(event: SignalEvent) -> str:
    """How far the next resistance and support are."""
    return f"Next resistance {level_distance(event['dist_r'])} | next support {level_distance(event['dist_s'])}"
