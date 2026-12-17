"""Momentum v4 strategy: signals and state from candles."""

import math

from backend.src import scanner


def test_analyze_runs_and_reports_state(frames):
    df30, df4h, df1h = frames
    res = scanner.analyze(df30, df4h, df1h, dict(scanner.CFG))
    assert res["n"] == len(df30)
    for key in ("eff_reg", "chart_reg", "htf_reg", "h1_reg"):
        assert res[key] in scanner.REG_NAME
    assert isinstance(res["squeeze_lock"], bool)


def test_signal_levels_follow_risk_rules(frames):
    df30, df4h, df1h = frames
    cfg = dict(scanner.CFG)
    res = scanner.analyze(df30, df4h, df1h, cfg)
    assert res["events"], "the generated candles should produce at least one signal"
    for ev in res["events"]:
        risk = abs(ev["entry"] - ev["sl"])
        assert risk > 0
        sign = ev["dir"]
        assert math.isclose(ev["tp1"], ev["entry"] + sign * cfg["tp1_r"] * risk, rel_tol=1e-9)
        assert math.isclose(ev["tp2"], ev["entry"] + sign * cfg["tp2_r"] * risk, rel_tol=1e-9)
        assert (ev["sl"] < ev["entry"]) if sign == 1 else (ev["sl"] > ev["entry"])
        assert ev["kind"] in ("trend", "range")


def test_analyze_is_deterministic(frames):
    df30, df4h, df1h = frames
    a = scanner.analyze(df30, df4h, df1h, dict(scanner.CFG))
    b = scanner.analyze(df30, df4h, df1h, dict(scanner.CFG))
    assert a["events"] == b["events"]
