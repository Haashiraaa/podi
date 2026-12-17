"""Momentum v4: runs the strategy bar by bar and returns every signal and the end state."""

import math

import numpy as np
import pandas as pd

from backend.src.strategies.momentum_v4.indicators import (
    htf_regime_series,
    indicators,
    nearest_level,
    pivot_events,
    shift,
)

REG_NAME = {1: "UP", -1: "DOWN", 0: "RANGE", 2: "TRANSITION"}


def analyze(df30, df4h, df1h, cfg):
    """Runs the strategy over the 30m window. Returns every signal found and the current state."""
    ind = indicators(df30, cfg)
    n = len(df30)
    o, h, lo, c = ind["o"], ind["h"], ind["l"], ind["c"]
    atr, sma, ema = ind["atr"], ind["sma"], ind["ema"]
    ct30 = df30["ct"].to_numpy()

    # chart-timeframe regime with confirmation candles
    raw = ind["raw"]
    chart_reg = np.zeros(n, dtype=int)
    run = 1
    for i in range(n):
        if i > 0:
            run = run + 1 if raw[i] == raw[i - 1] else 1
        chart_reg[i] = raw[i] if run >= cfg["confirm_bars"] else (chart_reg[i - 1] if i > 0 else 0)

    h_reg = htf_regime_series(df30, df4h, cfg)      # 4H
    h1_reg = htf_regime_series(df30, df1h, cfg)     # 1H

    src = cfg["regime_source"]
    if src == "htf":
        eff = h_reg
    elif src == "chart":
        eff = chart_reg
    else:
        eff = np.where(chart_reg == h_reg, chart_reg, 2)

    # Bollinger squeeze with lock until a breakout close with rising ADX
    with np.errstate(divide="ignore", invalid="ignore"):
        cs = pd.Series(c)
        basis = cs.rolling(cfg["bb_len"]).mean()
        dev = cfg["bb_mult"] * cs.rolling(cfg["bb_len"]).std(ddof=0)
        upper = (basis + dev).to_numpy()
        lower = (basis - dev).to_numpy()
        basis = basis.to_numpy()
        bbw = np.where(basis != 0, (upper - lower) / basis, 0.0)
        avg = pd.Series(bbw).rolling(cfg["sq_lookback"]).mean().to_numpy()
        squeeze = bbw < cfg["sq_ratio"] * avg
        adx = ind["adx"]
        release = ((c > upper) | (c < lower)) & (adx > shift(adx, 1))
    sq_lock = np.zeros(n, dtype=bool)
    lock = False
    for i in range(n):
        lock = False if release[i] else (True if squeeze[i] else lock)
        sq_lock[i] = lock

    # entry triggers
    prev_c, prev_ema = shift(c, 1), shift(ema, 1)
    buy_pb = (lo <= ema) & (c > ema) & (c > o)
    sell_pb = (h >= ema) & (c < ema) & (c < o)
    buy_cl = (c > ema) & (prev_c <= prev_ema)
    sell_cl = (c < ema) & (prev_c >= prev_ema)
    mode = cfg["entry_mode"]
    buy_trig = buy_pb if mode == "Pullback" else buy_cl if mode == "Close beyond EMA" else (buy_pb | buy_cl)
    sell_trig = sell_pb if mode == "Pullback" else sell_cl if mode == "Close beyond EMA" else (sell_pb | sell_cl)

    slope_ok_up = (not cfg["use_slope"]) | (sma > shift(sma, cfg["slope_bars"]))
    slope_ok_dn = (not cfg["use_slope"]) | (sma < shift(sma, cfg["slope_bars"]))
    bull = (c > sma) & (c - sma >= cfg["min_gap_atr"] * atr) & slope_ok_up
    bear = (c < sma) & (sma - c >= cfg["min_gap_atr"] * atr) & slope_ok_dn
    not_stretched = np.abs(c - ema) <= cfg["max_stretch"] * atr

    # support / resistance swing points from the 1H chart
    hv, hc, lv, lc = pivot_events(df1h, cfg["sr_left"], cfg["sr_right"])

    # bar by bar state (same order of operations as the Pine script)
    direction, entry, sl, tp1, tp2 = 0, math.nan, math.nan, math.nan, math.nan
    last_end, last_sig = -1000, -1000
    events = []
    dist_r = dist_s = 999.0
    for i in range(n):
        if math.isnan(atr[i]):
            continue
        e = int(eff[i])
        r1 = nearest_level(hv, hc, ct30[i], c[i], True)
        s1 = nearest_level(lv, lc, ct30[i], c[i], False)
        dist_r = (r1 - c[i]) / atr[i] if r1 is not None else 999.0
        dist_s = (c[i] - s1) / atr[i] if s1 is not None else 999.0

        half = cfg["use_regime"] and e == 2 and cfg["trans_half_size"]
        reg_buy = (not cfg["use_regime"]) or e == 1 or half
        reg_sell = (not cfg["use_regime"]) or e == -1 or half
        need_1h = cfg["use_regime"] and cfg["require_1h"]
        conf_buy = (not (need_1h and e == 1)) or int(h1_reg[i]) == 1
        conf_sell = (not (need_1h and e == -1)) or int(h1_reg[i]) == -1
        sq_ok = (not cfg["use_squeeze"]) or (not sq_lock[i])
        cooldown_ok = i - (last_sig if cfg["allow_overlap"] else last_end) > cfg["cooldown_bars"]
        trade_open = direction != 0 and not cfg["allow_overlap"]
        base_ok = (not trade_open) and cooldown_ok and sq_ok
        ready = base_ok and not_stretched[i]
        buy = bool(ready and bull[i] and buy_trig[i] and reg_buy and conf_buy)
        sell = bool(ready and bear[i] and sell_trig[i] and reg_sell and conf_sell)
        if cfg["sr_skip"]:
            buy = buy and not dist_r < cfg["sr_min_dist"]
            sell = sell and not dist_s < cfg["sr_min_dist"]
        kind = "trend"

        # range signals: only when the regime is RANGE and support and resistance are far enough apart
        width = (r1 - s1) / atr[i] if (r1 is not None and s1 is not None) else 0.0
        if (not (buy or sell)) and cfg["range_mode"] and cfg["use_regime"] and e == 0 and base_ok \
                and width >= cfg["range_min_width"]:
            near = cfg["range_near"] * atr[i]
            if abs(lo[i] - s1) <= near and c[i] > o[i] and c[i] > s1:
                buy, kind = True, "range"
            elif abs(h[i] - r1) <= near and c[i] < o[i] and c[i] < r1:
                sell, kind = True, "range"

        if buy or sell:
            entry = c[i]
            if kind == "range":
                sl = (s1 - cfg["range_sl_buffer"] * atr[i]) if buy else (r1 + cfg["range_sl_buffer"] * atr[i])
            else:
                sl = entry - cfg["sl_mult"] * atr[i] if buy else entry + cfg["sl_mult"] * atr[i]
            risk = abs(entry - sl)
            tp1 = entry + cfg["tp1_r"] * risk if buy else entry - cfg["tp1_r"] * risk
            tp2 = entry + cfg["tp2_r"] * risk if buy else entry - cfg["tp2_r"] * risk
            events.append({"i": i, "ot": int(df30["ot"].iloc[i]), "dir": 1 if buy else -1,
                           "entry": entry, "sl": sl, "tp1": tp1, "tp2": tp2,
                           "half": bool(half), "kind": kind, "eff": e,
                           "h_reg": int(h_reg[i]), "h1_reg": int(h1_reg[i]),
                           "width": width, "dist_r": dist_r, "dist_s": dist_s})
            last_sig = i

        ended = (direction == 1 and (lo[i] <= sl or h[i] >= tp2)) or (direction == -1 and (h[i] >= sl or lo[i] <= tp2))
        if ended:
            last_end = i
        direction = (1 if buy else -1) if (buy or sell) else (0 if ended else direction)

    trade_dist = ((c[-1] - entry) / atr[-1] * direction) if direction != 0 and not math.isnan(atr[-1]) else 0.0
    return {
        "events": events,
        "n": n,
        "eff_reg": int(eff[-1]), "chart_reg": int(chart_reg[-1]),
        "htf_reg": int(h_reg[-1]), "h1_reg": int(h1_reg[-1]),
        "adx": float(adx[-1]) if not math.isnan(adx[-1]) else math.nan,
        "chop": float(ind["chop"][-1]),
        "squeeze_lock": bool(sq_lock[-1]),
        "dist_r": dist_r, "dist_s": dist_s,
        "trade_dir": direction, "trade_dist": trade_dist,
        "in_zone": direction != 0 and trade_dist <= cfg["zone_atr"],
    }
