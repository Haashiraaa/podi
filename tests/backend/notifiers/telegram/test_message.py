"""Telegram alert channel: message text."""
from __future__ import annotations

from backend.src import scanner


def test_decimals_from_tick() -> None:
    assert scanner.decimals_from_tick("0.0010") == 3
    assert scanner.decimals_from_tick("1") == 0


def test_build_message_lists_levels_with_coin_decimals() -> None:
    ev = {"dir": 1, "kind": "trend", "half": False, "h_reg": 1, "h1_reg": 1,
          "entry": 57.98, "sl": 56.12, "tp1": 59.84, "tp2": 61.7, "dist_r": 2.3, "dist_s": 1.1}
    cfg = dict(scanner.CFG, include_context=True, mexc_tag=True)
    msg = scanner.build_message("SOLUSDT", "30m", ev, 3, cfg, {"SOL_USDT"})
    assert msg.splitlines() == [
        "SOLUSDT LONG 30m",
        "Condition: Trend (4H UP, 1H UP)",
        "Entry 57.980",
        "SL 56.120",
        "TP1 59.840",
        "TP2 61.700",
        "Next resistance 2.3 ATR | next support 1.1 ATR",
        "MEXC: yes",
    ]
