"""MEXC listing enricher."""

from __future__ import annotations

from typing import Any

import pytest

from backend.src.enrichers import mexc
from backend.src.enrichers.base import Enricher
from backend.src.enrichers.mexc import MexcListing, load_listing, on_mexc
from backend.src.schemas import Side, Signal, SignalKind


def signal(symbol: str) -> Signal:
    return Signal(symbol=symbol, timeframe="30m", side=Side.LONG, kind=SignalKind.TREND,
                  entry=1, sl=0.9, tp1=1.1, tp2=1.2, candle_open_time=0)


def test_on_mexc_matches_names_and_multipliers() -> None:
    listed = {"BTC_USDT", "PEPE_USDT"}
    assert on_mexc("BTCUSDT", listed) is True
    assert on_mexc("1000PEPEUSDT", listed) is True
    assert on_mexc("XYZUSDT", listed) is False


def test_on_mexc_unknown_when_list_missing() -> None:
    assert on_mexc("BTCUSDT", None) is None


class Body:
    def __init__(self, body: Any) -> None:  # noqa: ANN401
        self.body = body

    def json(self) -> Any:  # noqa: ANN401
        return self.body


@pytest.fixture
def loads(monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    """MEXC answers to hand out in order; an exception is raised instead."""
    queue: list[Any] = []

    def get(url: str, timeout: float) -> Body:
        answer = queue.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return Body(answer)

    monkeypatch.setattr(mexc.requests, "get", get)
    return queue


def test_load_listing_reads_symbols(loads: list[Any]) -> None:
    loads += [{"data": [{"symbol": "BTC_USDT"}, {"other": 1}]}, {"data": {"symbol": "ETH_USDT"}}, {"data": []}]
    assert load_listing("u") == {"BTC_USDT"}
    assert load_listing("u") == {"ETH_USDT"}
    assert load_listing("u") is None


def test_enrich_says_yes_or_not_listed(loads: list[Any]) -> None:
    loads.append({"data": [{"symbol": "BTC_USDT"}]})
    tag = MexcListing()
    assert tag.enrich(signal("BTCUSDT")) == {"MEXC": "yes"}
    assert tag.enrich(signal("XYZUSDT")) == {"MEXC": "not listed (Binance only)"}


def test_nothing_added_when_mexc_is_down(loads: list[Any]) -> None:
    loads.append(ConnectionError("down"))
    assert MexcListing().enrich(signal("BTCUSDT")) == {}


def test_failed_refresh_keeps_the_last_list(loads: list[Any], monkeypatch: pytest.MonkeyPatch) -> None:
    clock = [0.0]
    monkeypatch.setattr(mexc.time, "time", lambda: clock[0])
    loads += [{"data": [{"symbol": "BTC_USDT"}]}, ValueError("bad json")]
    tag = MexcListing({"refresh_hours": 1})
    assert tag.listed("BTCUSDT") is True
    clock[0] = 3600
    assert tag.listed("BTCUSDT") is True
    assert not loads
    assert Enricher.get("mexc") is MexcListing
