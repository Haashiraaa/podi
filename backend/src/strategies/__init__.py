"""Strategy plug-ins: each one turns candles into signals."""

from backend.src.strategies.momentum_v4 import MomentumV4

__all__ = ["MomentumV4"]
