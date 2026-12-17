"""Volume filter: 24h volume, daily range, listing age and top N."""

from __future__ import annotations

from backend.src.filters.base import CoinFilter
from backend.src.filters.volume import VolumeFilter
from backend.src.schemas import Market

MARKETS = [
    Market("AAAUSDT", quote_volume=50e6, range_pct=3.0, age_days=400),
    Market("BBBUSDT", quote_volume=20e6, range_pct=0.5, age_days=400),  # too quiet
    Market("CCCUSDT", quote_volume=5e6, range_pct=4.0, age_days=400),  # too little volume
    Market("DDDUSDT", quote_volume=90e6, range_pct=6.0, age_days=5),  # too new
    Market("EEEUSDT", quote_volume=15e6, range_pct=2.0, age_days=30),
]


def test_applies_every_rule_and_sorts_by_volume() -> None:
    assert VolumeFilter({"top_n": 0}).select(MARKETS) == ["AAAUSDT", "EEEUSDT"]


def test_caps_at_top_n() -> None:
    assert VolumeFilter({"top_n": 1}).select(MARKETS) == ["AAAUSDT"]


def test_thresholds_come_from_settings() -> None:
    loose = VolumeFilter({"min_quote_volume": 0, "min_range_pct": 0, "min_listing_days": 0})
    assert loose.select(MARKETS) == ["DDDUSDT", "AAAUSDT", "BBBUSDT", "EEEUSDT", "CCCUSDT"]


def test_registered_by_name() -> None:
    assert CoinFilter.get("volume") is VolumeFilter
