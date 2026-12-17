"""Binance USDT-M perpetual futures as a DataSource plug-in."""

from __future__ import annotations

from typing import Any

import pandas as pd

from backend.src.schemas import BinanceFuturesSettings, Market, MarketType, Timeframe
from backend.src.sources.base import DataSource, now_ms
from backend.src.sources.binance_futures.client import BinanceClient

DAY_MS = 86_400_000
DEFAULT_TICK = "0.0001"
PRICE_COLUMNS = ("open", "high", "low", "close")

JSON = dict[str, Any]


class BinanceFutures(DataSource):
    """Markets and candles from Binance USDT-M perpetual futures."""

    name = "binance_futures"
    market_type = MarketType.FUTURES
    settings_model = BinanceFuturesSettings
    settings: BinanceFuturesSettings

    def __init__(self, settings: Any = None, client: BinanceClient | None = None) -> None:  # noqa: ANN401
        super().__init__(settings)
        self.client = client or BinanceClient(self.settings.min_request_interval)

    def list_markets(self) -> list[Market]:
        contracts = self.contracts(self.client.get("/fapi/v1/exchangeInfo"))
        tickers = self.client.get("/fapi/v1/ticker/24hr")
        now = now_ms()
        return [to_market(t, contracts[t["symbol"]], now) for t in tickers if t["symbol"] in contracts]

    def fetch_candles(self, symbol: str, timeframe: Timeframe, limit: int) -> pd.DataFrame:
        rows = self.client.get("/fapi/v1/klines", {"symbol": symbol, "interval": timeframe, "limit": limit})
        return klines_to_frame(rows)

    def contracts(self, info: JSON) -> dict[str, JSON]:
        """Trading perpetuals in the quote asset, by symbol, minus the excluded ones."""
        return {s["symbol"]: s for s in info["symbols"] if self.wanted(s)}

    def wanted(self, contract: JSON) -> bool:
        return (
            contract.get("contractType") == "PERPETUAL"
            and contract.get("quoteAsset") == self.settings.quote_asset
            and contract.get("status") == "TRADING"
            and contract["symbol"] not in self.settings.exclude
        )


def tick_size(contract: JSON) -> str:
    filters = contract.get("filters", [])
    return next((f["tickSize"] for f in filters if f["filterType"] == "PRICE_FILTER"), DEFAULT_TICK)


def range_pct(ticker: JSON) -> float:
    """24h high-low as a percent of the last price."""
    last = float(ticker["lastPrice"])
    if not last:
        return 0.0
    return (float(ticker["highPrice"]) - float(ticker["lowPrice"])) / last * 100


def to_market(ticker: JSON, contract: JSON, now: int) -> Market:
    return Market(
        symbol=ticker["symbol"],
        quote_volume=float(ticker["quoteVolume"]),
        range_pct=range_pct(ticker),
        age_days=(now - int(contract.get("onboardDate", 0) or 0)) / DAY_MS,
        tick_size=tick_size(contract),
    )


def klines_to_frame(rows: list[list[Any]]) -> pd.DataFrame:
    """Binance kline rows as a frame: ot, open, high, low, close, ct."""
    df = pd.DataFrame([[r[0], r[1], r[2], r[3], r[4], r[6]] for r in rows],
                      columns=["ot", *PRICE_COLUMNS, "ct"])
    df[list(PRICE_COLUMNS)] = df[list(PRICE_COLUMNS)].astype(float)
    df[["ot", "ct"]] = df[["ot", "ct"]].astype("int64")
    return df
