"""Says whether a coin can also be traded on MEXC futures."""

from __future__ import annotations

import logging
import re
import time
from typing import Any

import requests

from backend.src.enrichers.base import Enricher
from backend.src.schemas import MexcSettings, Signal

MULTIPLIER = re.compile(r"^(1000000|100000|10000|1000|1M)")
TIMEOUT_S = 15

log = logging.getLogger(__name__)


class MexcListing(Enricher):
    """Adds `MEXC: yes` or `MEXC: not listed (Binance only)`; nothing when the list is unknown."""

    name = "mexc"
    settings_model = MexcSettings
    settings: MexcSettings

    def __init__(self, settings: Any = None) -> None:  # noqa: ANN401
        super().__init__(settings)
        self.symbols: set[str] | None = None
        self.loaded_at = -float("inf")

    def enrich(self, signal: Signal) -> dict[str, Any]:
        listed = self.listed(signal.symbol)
        if listed is None:
            return {}
        return {"MEXC": "yes" if listed else "not listed (Binance only)"}

    def listed(self, symbol: str) -> bool | None:
        """True or False, or None when the MEXC list could not be loaded."""
        if time.time() - self.loaded_at >= self.settings.refresh_hours * 3600:
            self.refresh()
        return on_mexc(symbol, self.symbols)

    def refresh(self) -> None:
        """Reloads the list. A failed load keeps the last good one."""
        self.loaded_at = time.time()
        self.symbols = load_listing(self.settings.url) or self.symbols


def load_listing(url: str) -> set[str] | None:
    """MEXC futures symbols such as BTC_USDT, or None if the list could not be loaded."""
    try:
        return symbols_in(requests.get(url, timeout=TIMEOUT_S).json()) or None
    except Exception as exc:  # any failure only means no MEXC line
        log.warning("Could not load the MEXC list: %s", type(exc).__name__)
        return None


def symbols_in(body: dict[str, Any]) -> set[str]:
    data = body.get("data", [])
    if isinstance(data, dict):
        data = [data]
    return {d["symbol"] for d in data if "symbol" in d}


def on_mexc(symbol: str, listed: set[str] | None) -> bool | None:
    """Matches BTCUSDT to BTC_USDT and 1000PEPEUSDT to PEPE_USDT."""
    if listed is None:
        return None
    base = symbol.removesuffix("USDT")
    candidates = {base, MULTIPLIER.sub("", base)}
    return any(f"{b}_USDT" in listed for b in candidates)
