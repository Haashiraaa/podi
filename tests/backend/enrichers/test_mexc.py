"""MEXC listing enricher."""
from __future__ import annotations

from backend.src import scanner


def test_on_mexc_matches_names_and_multipliers() -> None:
    listed = {"BTC_USDT", "PEPE_USDT"}
    assert scanner.on_mexc("BTCUSDT", listed) is True
    assert scanner.on_mexc("1000PEPEUSDT", listed) is True
    assert scanner.on_mexc("XYZUSDT", listed) is False


def test_on_mexc_unknown_when_list_missing() -> None:
    assert scanner.on_mexc("BTCUSDT", None) is None
