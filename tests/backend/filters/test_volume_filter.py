"""Coin filter: volume, daily range, listing age and top N."""
from __future__ import annotations

from backend.src import scanner


def rows() -> list[dict[str, float | str]]:
    return [
        {"symbol": "AAAUSDT", "volume": 50e6, "range_pct": 3.0, "age_days": 400},
        {"symbol": "BBBUSDT", "volume": 20e6, "range_pct": 0.5, "age_days": 400},   # too quiet
        {"symbol": "CCCUSDT", "volume": 5e6, "range_pct": 4.0, "age_days": 400},    # too little volume
        {"symbol": "DDDUSDT", "volume": 90e6, "range_pct": 6.0, "age_days": 5},     # too new
        {"symbol": "EEEUSDT", "volume": 15e6, "range_pct": 2.0, "age_days": 30},
    ]


def test_select_symbols_applies_filters_and_sorts_by_volume() -> None:
    cfg = dict(scanner.CFG, min_quote_volume=10e6, min_range_pct=1.0, min_listing_days=20, top_n=0)
    assert scanner.select_symbols(rows(), cfg) == ["AAAUSDT", "EEEUSDT"]


def test_select_symbols_caps_at_top_n() -> None:
    cfg = dict(scanner.CFG, min_quote_volume=10e6, min_range_pct=1.0, min_listing_days=20, top_n=1)
    assert scanner.select_symbols(rows(), cfg) == ["AAAUSDT"]
