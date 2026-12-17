"""Binance futures source: the list of markets."""

from __future__ import annotations

from typing import Any, cast

import pytest

from backend.src.schemas import Market, MarketType
from backend.src.sources.base import DataSource
from backend.src.sources.binance_futures import BinanceClient, BinanceFutures, source
from tests.backend.sources.binance_futures.fakes import FakeClient

NOW = 1_700_000_000_000
DAY = 86_400_000


def contract(symbol: str, **overrides: Any) -> dict[str, Any]:  # noqa: ANN401
    base = {"symbol": symbol, "contractType": "PERPETUAL", "quoteAsset": "USDT", "status": "TRADING",
            "onboardDate": NOW - 30 * DAY,
            "filters": [{"filterType": "LOT_SIZE"}, {"filterType": "PRICE_FILTER", "tickSize": "0.010"}]}
    return base | overrides


def ticker(symbol: str, last: str = "100") -> dict[str, str]:
    return {"symbol": symbol, "lastPrice": last, "highPrice": "104", "lowPrice": "100", "quoteVolume": "2500000.5"}


ANSWERS = {
    "/fapi/v1/exchangeInfo": {"symbols": [
        contract("AAAUSDT"),
        contract("BBBUSDT", contractType="CURRENT_QUARTER"),
        contract("CCCUSDC", quoteAsset="USDC"),
        contract("DDDUSDT", status="SETTLING"),
        contract("EEEUSDT"),
        contract("FFFUSDT", filters=[]),
    ]},
    "/fapi/v1/ticker/24hr": [ticker("AAAUSDT"), ticker("BBBUSDT"), ticker("CCCUSDC"), ticker("DDDUSDT"),
                             ticker("EEEUSDT"), ticker("FFFUSDT", last="0"), ticker("ZZZUSDT")],
}


@pytest.fixture
def markets(monkeypatch: pytest.MonkeyPatch) -> dict[str, Market]:
    monkeypatch.setattr(source, "now_ms", lambda: NOW)
    src = BinanceFutures({"exclude": ["EEEUSDT"]}, client=cast(BinanceClient, FakeClient(ANSWERS)))
    return {m.symbol: m for m in src.list_markets()}


def test_only_trading_usdt_perpetuals_minus_excluded(markets: dict[str, Market]) -> None:
    assert sorted(markets) == ["AAAUSDT", "FFFUSDT"]


def test_market_numbers(markets: dict[str, Market]) -> None:
    assert markets["AAAUSDT"] == Market("AAAUSDT", quote_volume=2500000.5, range_pct=4.0,
                                        age_days=30.0, tick_size="0.010")


def test_defaults_when_price_or_tick_missing(markets: dict[str, Market]) -> None:
    assert markets["FFFUSDT"].range_pct == 0.0
    assert markets["FFFUSDT"].tick_size == "0.0001"


def test_registered_as_a_futures_source() -> None:
    assert DataSource.get("binance_futures") is BinanceFutures
    src = BinanceFutures(client=cast(BinanceClient, FakeClient({})))
    assert src.market_type == MarketType.FUTURES
    assert src.supports_short
