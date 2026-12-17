"""Binance client: retries, rate limits and the location block, without the network."""

from __future__ import annotations

from typing import Any

import pytest
import requests

from backend.src.exceptions.errors import LocationBlocked, RequestFailed
from backend.src.sources.binance_futures import BinanceClient, client


class Reply:
    def __init__(self, status: int, body: Any = None, headers: dict[str, str] | None = None) -> None:  # noqa: ANN401
        self.status_code = status
        self.body = body
        self.headers = headers or {}
        self.text = str(body)

    def json(self) -> Any:  # noqa: ANN401
        return self.body


class Session:
    """Returns the queued replies in order; an exception in the queue is raised instead."""

    def __init__(self, *replies: Reply | Exception) -> None:
        self.replies = list(replies)
        self.urls: list[str] = []

    def get(self, url: str, params: Any = None, timeout: float = 0) -> Reply:  # noqa: ANN401
        self.urls.append(url)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


@pytest.fixture
def sleeps(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    slept: list[float] = []
    monkeypatch.setattr(client.time, "sleep", slept.append)
    return slept


def make(*replies: Reply | Exception) -> BinanceClient:
    api = BinanceClient(min_interval=0)
    api.session = Session(*replies)  # type: ignore[assignment]
    return api


def test_returns_json_on_success(sleeps: list[float]) -> None:
    api = make(Reply(200, {"ok": 1}))
    assert api.get("/fapi/v1/ping") == {"ok": 1}
    assert api.session.urls == ["https://fapi.binance.com/fapi/v1/ping"]  # type: ignore[attr-defined]


def test_retries_network_errors_and_server_errors(sleeps: list[float]) -> None:
    api = make(requests.ConnectionError("down"), Reply(500, "oops"), Reply(200, [1]))
    assert api.get("/x") == [1]
    assert sleeps == [1.5, 3.0]


def test_rate_limit_holds_every_request(sleeps: list[float]) -> None:
    api = make(Reply(429, "slow down", {"Retry-After": "7"}), Reply(200, "ok"))
    assert api.get("/x") == "ok"
    assert sleeps and 6 < sleeps[0] <= 7


def test_heavy_weight_pauses_the_next_request(sleeps: list[float]) -> None:
    api = make(Reply(200, "a", {"X-MBX-USED-WEIGHT-1M": "2100"}), Reply(200, "b"))
    api.get("/x")
    api.get("/x")
    assert sleeps and sleeps[0] > 14


def test_location_block_stops_at_once(sleeps: list[float]) -> None:
    with pytest.raises(LocationBlocked, match="451"):
        make(Reply(451, "")).get("/x")


def test_gives_up_after_four_tries(sleeps: list[float]) -> None:
    api = make(*(Reply(500, "oops") for _ in range(4)))
    with pytest.raises(RequestFailed, match="HTTP 500"):
        api.get("/x")
