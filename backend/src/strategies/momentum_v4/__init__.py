"""Momentum Strategy v4: Python port of the TradingView indicator (Light variant).

SMA 50 trend with EMA 9 pullback entries, a market regime filter (ADX, Choppiness, SMA slope,
4H regime, 1H confirmation), range signals near support and resistance, a Bollinger squeeze
block, and ATR based stop loss, TP1 and TP2.
"""

from backend.src.strategies.momentum_v4.plugin import MomentumV4
from backend.src.strategies.momentum_v4.settings import DEFAULTS
from backend.src.strategies.momentum_v4.strategy import REG_NAME, analyze

__all__ = ["DEFAULTS", "REG_NAME", "MomentumV4", "analyze"]
