"""Momentum v4 signal descriptions, in plain words."""

from __future__ import annotations

from typing import Any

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


def regimes_text(state: dict[str, Any]) -> str:
    return (
        f"regime {REG_NAME[state['eff_reg']]} (4H {REG_NAME[state['htf_reg']]}, "
        f"1H {REG_NAME[state['h1_reg']]}, chart {REG_NAME[state['chart_reg']]})"
    )


def now_text(state: dict[str, Any]) -> str:
    """Where the market stands on the last candle."""
    return (
        f"Now: {regimes_text(state)}, ADX {state['adx']:.1f}, CHOP {state['chop']:.1f}, "
        f"squeeze lock {state['squeeze_lock']}, next resistance {state['dist_r']:.1f} ATR, "
        f"next support {state['dist_s']:.1f} ATR"
    )


def open_trade_text(state: dict[str, Any]) -> str:
    side = "LONG" if state["trade_dir"] == 1 else "SHORT"
    zone = "IN ZONE" if state["in_zone"] else "late"
    return f"Last signal still open: {side}, {state['trade_dist']:.1f} ATR from entry, {zone}"


def state_lines(state: dict[str, Any]) -> list[str]:
    lines = [now_text(state)]
    if state["trade_dir"]:
        lines.append(open_trade_text(state))
    return lines
