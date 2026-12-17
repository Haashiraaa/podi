"""Momentum v4 settings and their defaults. The names follow the Pine inputs."""

DEFAULTS = {
    # trend and entry
    "sma_len": 50, "ema_len": 9, "slope_bars": 5, "use_slope": True, "min_gap_atr": 0.5,
    "entry_mode": "Pullback",                        # Pullback | Close beyond EMA | Both
    "max_stretch": 3.0, "cooldown_bars": 3, "allow_overlap": True, "zone_atr": 0.5,
    "atr_len": 14, "sl_mult": 1.5, "tp1_r": 1.0, "tp2_r": 2.0,
    # regime
    "use_regime": True,
    "regime_source": "htf",                          # htf | chart | both
    "regime_tf": "4h",
    "require_1h": True,                              # trend signals also need the 1H regime to match the 4H one
    "reg_adx_len": 14, "reg_adx_smooth": 1,
    "adx_trend": 25.0, "adx_range": 20.0,
    "chop_len": 14, "chop_high": 61.0,
    "reg_slope": 8, "flat_slope_atr": 0.3,
    "tangle_bars": 20, "tangle_cross": 4,
    "confirm_bars": 2,
    "trans_half_size": False,                        # True = also signal in TRANSITION, marked half size
    # squeeze
    "use_squeeze": True, "bb_len": 20, "bb_mult": 2.0, "sq_lookback": 100, "sq_ratio": 0.7,
    # support / resistance (swing points on the 1H chart)
    "sr_tf": "1h", "sr_left": 5, "sr_right": 5,
    "sr_skip": False, "sr_min_dist": 1.0,            # True = skip trend signals when the next level is closer than this (ATR)
    # range signals (buy near support, sell near resistance, only when the 4H regime is RANGE)
    "range_mode": True,
    "range_near": 0.5,                               # entry must be within this many ATR of the level
    "range_min_width": 3.0,                          # support to resistance distance needed, in ATR
    "range_sl_buffer": 0.5,                          # stop sits this many ATR beyond the level
}
