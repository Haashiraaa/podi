"""Binance futures REST access, paced to stay under the request weight limit."""

from __future__ import annotations

import logging
import threading
import time
from typing import Any

import requests

BASE_URL = "https://fapi.binance.com"
RETRIES = 4
TIMEOUT_S = 15
WEIGHT_SOFT_LIMIT = 2000  # the hard limit is 2400 per minute per IP
WEIGHT_PAUSE_S = 15

log = logging.getLogger(__name__)


class LocationBlocked(RuntimeError):
    """Binance refuses requests from this server's country (HTTP 451)."""


class BinanceClient:
    """GET requests with a pacer shared by every thread, retries and rate-limit pauses."""

    def __init__(self, min_interval: float = 0.12, base_url: str = BASE_URL) -> None:
        self.min_interval = min_interval
        self.base_url = base_url
        self.lock = threading.Lock()
        self.next_slot = 0.0
        self.session = requests.Session()

    def get(self, path: str, params: dict[str, Any] | None = None) -> Any:  # noqa: ANN401  (JSON)
        last: Exception | None = None
        for attempt in range(RETRIES):
            self._pace()
            try:
                r = self.session.get(self.base_url + path, params=params, timeout=TIMEOUT_S)
            except requests.RequestException as exc:
                last = exc
                backoff(attempt)
                continue
            self._watch_weight(r)
            if r.status_code == 200:
                return r.json()
            last = self._failure(path, r, attempt)
        raise RuntimeError(f"request failed: {last}")

    def _pace(self) -> None:
        with self.lock:
            now = time.time()
            slot = max(now, self.next_slot)
            self.next_slot = slot + self.min_interval
        if slot > now:
            time.sleep(slot - now)

    def _hold(self, seconds: float) -> None:
        """No request leaves for `seconds`, from any thread."""
        with self.lock:
            self.next_slot = max(self.next_slot, time.time() + seconds)

    def _watch_weight(self, r: requests.Response) -> None:
        used = int(r.headers.get("X-MBX-USED-WEIGHT-1M", 0) or 0)
        if used > WEIGHT_SOFT_LIMIT:
            self._hold(WEIGHT_PAUSE_S)

    def _failure(self, path: str, r: requests.Response, attempt: int) -> Exception:
        """Handles one failed response and says what went wrong."""
        if r.status_code in (418, 429):
            wait = int(r.headers.get("Retry-After", 60))
            log.warning("Rate limited (%s). Sleeping %ss", r.status_code, wait)
            self._hold(wait)
        elif r.status_code == 451:
            raise LocationBlocked(
                "Binance refused this server's location (HTTP 451). "
                "Use a VPS in a different country, for example in Europe."
            )
        else:
            backoff(attempt)
        return RuntimeError(f"{path} -> HTTP {r.status_code}: {r.text[:200]}")


def backoff(attempt: int) -> None:
    time.sleep(1.5 * (attempt + 1))
