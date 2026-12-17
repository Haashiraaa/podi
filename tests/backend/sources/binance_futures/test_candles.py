"""Binance futures source: candles."""

from __future__ import annotations

from typing import Any, cast

from backend.src.sources.binance_futures import BinanceClient, BinanceFutures
from tests.backend.sources.binance_futures.fakes import FakeClient

KLINES = [
    [1_700_000_000_000, "10.0", "11.5", "9.5", "11.0", "123.4", 1_700_001_799_999, "0", 5, "0", "0", "0"],
    [1_700_001_800_000, "11.0", "12.0", "10.5", "10.75", "99.9", 1_700_003_599_999, "0", 3, "0", "0", "0"],
]


def source(answers: dict[str, Any]) -> tuple[BinanceFutures, FakeClient]:
    client = FakeClient(answers)
    return BinanceFutures(client=cast(BinanceClient, client)), client


def test_fetch_candles_asks_for_the_symbol_timeframe_and_limit() -> None:
    src, client = source({"/fapi/v1/klines": KLINES})
    src.fetch_candles("SOLUSDT", "30m", 300)
    assert client.calls == [("/fapi/v1/klines", {"symbol": "SOLUSDT", "interval": "30m", "limit": 300})]


def test_fetch_candles_keeps_prices_and_times_only() -> None:
    src, _ = source({"/fapi/v1/klines": KLINES})
    df = src.fetch_candles("SOLUSDT", "30m", 2)
    assert list(df.columns) == ["ot", "open", "high", "low", "close", "ct"]
    assert df.iloc[1].tolist() == [1_700_001_800_000, 11.0, 12.0, 10.5, 10.75, 1_700_003_599_999]
    assert str(df["ot"].dtype) == "int64"
    assert str(df["close"].dtype) == "float64"
