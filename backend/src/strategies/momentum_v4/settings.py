"""Momentum v4 settings. The model and its defaults are MomentumV4Settings in backend/src/schemas.py."""
from __future__ import annotations

from backend.src.schemas import MomentumV4Settings

# The strategy functions still read settings as a plain dict, keyed by the Pine input names.
DEFAULTS = MomentumV4Settings().model_dump()
