"""Offline plug-ins for engine and command line tests, fed with the recorded SOL candles."""

from __future__ import annotations

import json
from pathlib import Path
from typing import ClassVar

import pandas as pd

from backend.src.engine import Plugins
from backend.src.enrichers.base import Enricher
from backend.src.filters.volume import VolumeFilter
from backend.src.notifiers.base import Notifier
from backend.src.schemas import Market, MarketType, ScanConfig, Signal, Timeframe
from backend.src.sources.base import DataSource
from backend.src.strategies.momentum_v4 import MomentumV4

RECORDED = Path(__file__).resolve().parents[1] / "fixtures" / "candles" / "SOLUSDT.json"
COLUMNS = ["ot", "open", "high", "low", "close", "ct"]


def recorded_frames() -> dict[str, pd.DataFrame]:
    """SOL candles by timeframe, the base cut so its last candle carries the last signal."""
    data = json.loads(RECORDED.read_text())
    frames = {data["timeframes"][role]: pd.DataFrame(rows, columns=COLUMNS)
              for role, rows in data["candles"].items()}
    cut = data["expected"]["events"][-1]["i"] + 1
    frames["30m"] = frames["30m"].iloc[:cut].reset_index(drop=True)
    return frames


class Recorded(DataSource):
    """Answers every symbol with the recorded SOL candles; 'BADUSDT' raises."""

    name = "test_recorded"
    market_type = MarketType.FUTURES
    frames: ClassVar[dict[str, pd.DataFrame]] = {}

    def list_markets(self) -> list[Market]:
        return [Market("SOLUSDT", 5e8, 3.0, 900, "0.010"), Market("ETHUSDT", 9e8, 2.0, 900, "0.01"),
                Market("TINYUSDT", 1e5, 3.0, 900)]

    def fetch_candles(self, symbol: str, timeframe: Timeframe, limit: int) -> pd.DataFrame:
        if symbol == "BADUSDT":
            raise ConnectionError("no answer")
        if not self.frames:
            type(self).frames = recorded_frames()
        return self.frames[timeframe].copy()


class Tag(Enricher):
    name = "test_tag"

    def enrich(self, signal: Signal) -> dict[str, str]:
        return {"Tag": signal.symbol.lower()}


class Inbox(Notifier):
    name = "test_engine_inbox"

    def __init__(self) -> None:
        super().__init__()
        self.sent: list[str] = []

    def send(self, text: str) -> bool:
        self.sent.append(text)
        return True


def plugins() -> Plugins:
    return Plugins(source=Recorded(), coin_filter=VolumeFilter(), strategy=MomentumV4(),
                   enrichers=[Tag()], notifier=Inbox())


def config() -> ScanConfig:
    """Defaults, with room for the shortened recorded window."""
    return ScanConfig(min_bars=100)


def replay_clock() -> float:
    """A clock for scans of the recorded candles: early enough that their signals are fresh."""
    return 0.0
