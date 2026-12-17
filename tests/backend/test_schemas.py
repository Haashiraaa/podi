"""Shared models in backend/src/schemas.py."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from backend.src.schemas import EntryMode, MomentumV4Settings, Regime


def test_settings_defaults_match_the_pine_inputs() -> None:
    s = MomentumV4Settings()
    assert (s.sma_len, s.ema_len, s.sl_mult, s.tp1_r, s.tp2_r) == (50, 9, 1.5, 1.0, 2.0)
    assert s.entry_mode == EntryMode.PULLBACK == "Pullback"


def test_settings_reject_bad_values_and_unknown_names() -> None:
    with pytest.raises(ValidationError):
        MomentumV4Settings(sma_len=0)
    with pytest.raises(ValidationError):
        MomentumV4Settings.model_validate({"sma_lenn": 50})


def test_regime_numbers_match_pine() -> None:
    assert [int(r) for r in (Regime.DOWN, Regime.RANGE, Regime.UP, Regime.TRANSITION)] == [-1, 0, 1, 2]
