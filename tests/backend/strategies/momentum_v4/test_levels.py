"""Momentum v4 strategy: swing points and support / resistance levels."""
from __future__ import annotations

import numpy as np
import pandas as pd

from backend.src.strategies.momentum_v4 import indicators


def test_pivot_events_finds_a_single_peak() -> None:
    high = [1, 2, 3, 9, 3, 2, 1]
    low = [h - 0.5 for h in high]
    df = pd.DataFrame({"high": high, "low": low, "ct": range(100, 107)})
    hv, hc, _, _ = indicators.pivot_events(df, 2, 2)
    assert list(hv) == [9]
    assert list(hc) == [105]          # confirmed two candles after the peak


def test_nearest_level_only_uses_confirmed_points() -> None:
    vals = np.array([10.0, 12.0, 15.0])
    conf = np.array([100, 200, 300])
    assert indicators.nearest_level(vals, conf, 250, 11.0, above=True) == 12.0
    assert indicators.nearest_level(vals, conf, 350, 13.0, above=True) == 15.0
    assert indicators.nearest_level(vals, conf, 350, 13.0, above=False) == 12.0
    assert indicators.nearest_level(vals, conf, 50, 11.0, above=True) is None
