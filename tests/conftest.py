"""Shared test data for every test folder. Backend tests are laid out like the plug-ins:

    tests/backend/strategies/<strategy>/   tests/backend/sources/<source>/
    tests/backend/filters/                 tests/backend/enrichers/
    tests/backend/notifiers/<channel>/

Until the refactor lands they exercise the reference scanner (backend/src/scanner.py);
each test moves to the matching module in backend/src as that module is built.
"""
from __future__ import annotations

from collections.abc import Callable

import numpy as np
import pandas as pd
import pytest

MS = {"30m": 1_800_000, "1h": 3_600_000, "4h": 14_400_000}


def make_candles(interval: str, n: int, seed: int, drift: float) -> pd.DataFrame:
    """A seeded random walk with a trend, in the same columns the Binance source returns."""
    rng = np.random.default_rng(seed)
    step = MS[interval]
    start = 1_700_000_000_000 - (1_700_000_000_000 % step)
    rets = drift + rng.normal(0, 0.004, n)
    close = 100 * np.exp(np.cumsum(rets))
    open_ = np.concatenate(([close[0]], close[:-1]))
    spread = np.abs(rng.normal(0, 0.003, n)) * close
    high = np.maximum(open_, close) + spread
    low = np.minimum(open_, close) - spread
    ot = start + step * np.arange(n, dtype="int64")
    return pd.DataFrame({"ot": ot, "open": open_, "high": high, "low": low,
                         "close": close, "ct": ot + step - 1})


@pytest.fixture
def candles() -> Callable[..., pd.DataFrame]:
    """Factory: candles(interval, n, seed=0, drift=0.0)."""
    def build(interval: str, n: int, seed: int = 0, drift: float = 0.0) -> pd.DataFrame:
        return make_candles(interval, n, seed, drift)
    return build


@pytest.fixture(params=[(1, 0.0006), (2, -0.0006), (3, 0.0)], ids=["up", "down", "flat"])
def frames(request: pytest.FixtureRequest) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """30m, 4h and 1h candles for one market, ending together. Returns (df30, df4h, df1h)."""
    seed, drift = request.param
    df30 = make_candles("30m", 300, seed, drift)
    df1h = make_candles("1h", 300, seed + 10, drift * 2)
    df4h = make_candles("4h", 200, seed + 20, drift * 8)
    end = int(df30["ot"].iloc[-1])
    for df, step in ((df1h, MS["1h"]), (df4h, MS["4h"])):
        shift = end - int(df["ot"].iloc[-1])
        shift -= shift % step
        df["ot"] += shift
        df["ct"] += shift
    return df30, df4h, df1h
