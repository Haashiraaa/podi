"""scripts/save_fixtures.py, with Binance replaced by generated candles."""
from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import pandas as pd
import pytest

from backend.src import scanner
from backend.src.schemas import Market
from scripts import save_fixtures


class FakeSource:
    """Stands in for Binance: the same candles for every symbol."""

    def __init__(self, frames: dict[str, pd.DataFrame]) -> None:
        self.frames = frames

    def fetch_candles(self, symbol: str, timeframe: str, limit: int) -> pd.DataFrame:
        return self.frames[timeframe].copy()

    def list_markets(self) -> list[Market]:
        return []


def test_record_and_write_round_trip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, candles: Callable[..., pd.DataFrame]
) -> None:
    frames = {"30m": candles("30m", 300, seed=1, drift=0.0006),
              "1h": candles("1h", 300, seed=11, drift=0.0012),
              "4h": candles("4h", 200, seed=21, drift=0.0048)}
    monkeypatch.setattr(scanner, "make_source", lambda cfg: FakeSource(frames))

    assert save_fixtures.main(["--symbols", "TESTUSDT", "--out", str(tmp_path)]) == 0

    data = json.loads((tmp_path / "TESTUSDT.json").read_text())
    assert data["timeframes"] == {"base": "30m", "regime": "4h", "sr": "1h"}
    assert len(data["candles"]["base"]) == 300
    assert data["candles"]["base"][0][0] == int(frames["30m"]["ot"].iloc[0])
    assert data["expected"]["n"] == 300
    assert isinstance(data["expected"]["events"], list)


def test_plain_turns_nan_into_none() -> None:
    assert save_fixtures.plain({"a": float("nan"), "b": [1.5]}) == {"a": None, "b": [1.5]}
