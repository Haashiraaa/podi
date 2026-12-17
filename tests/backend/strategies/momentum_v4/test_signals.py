"""Momentum v4 strategy: signals and state from candles."""
from __future__ import annotations

import math

import pandas as pd

from backend.src.strategies import momentum_v4


def test_analyze_runs_and_reports_state(frames: tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]) -> None:
    df30, df4h, df1h = frames
    res = momentum_v4.analyze(df30, df4h, df1h, dict(momentum_v4.DEFAULTS))
    assert res["n"] == len(df30)
    for key in ("eff_reg", "chart_reg", "htf_reg", "h1_reg"):
        assert res[key] in momentum_v4.REG_NAME
    assert isinstance(res["squeeze_lock"], bool)


def test_signal_levels_follow_risk_rules(frames: tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]) -> None:
    df30, df4h, df1h = frames
    cfg = dict(momentum_v4.DEFAULTS)
    res = momentum_v4.analyze(df30, df4h, df1h, cfg)
    assert res["events"], "the generated candles should produce at least one signal"
    for ev in res["events"]:
        risk = abs(ev["entry"] - ev["sl"])
        assert risk > 0
        sign = ev["dir"]
        assert math.isclose(ev["tp1"], ev["entry"] + sign * cfg["tp1_r"] * risk, rel_tol=1e-9)
        assert math.isclose(ev["tp2"], ev["entry"] + sign * cfg["tp2_r"] * risk, rel_tol=1e-9)
        assert (ev["sl"] < ev["entry"]) if sign == 1 else (ev["sl"] > ev["entry"])
        assert ev["kind"] in ("trend", "range")


def test_analyze_is_deterministic(frames: tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]) -> None:
    df30, df4h, df1h = frames
    a = momentum_v4.analyze(df30, df4h, df1h, dict(momentum_v4.DEFAULTS))
    b = momentum_v4.analyze(df30, df4h, df1h, dict(momentum_v4.DEFAULTS))
    assert a["events"] == b["events"]
