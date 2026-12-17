"""Telegram alert channel: delivery, retries and missing settings, without the network."""

from __future__ import annotations

from typing import Any

import pytest
import requests

from backend.src.exceptions.errors import NotifierNotConfigured
from backend.src.notifiers import telegram
from backend.src.notifiers.base import Notifier
from backend.src.notifiers.telegram import Telegram


class Reply:
    def __init__(self, status: int, body: Any = None) -> None:  # noqa: ANN401
        self.status_code = status
        self.body = body or {}
        self.text = str(body)

    def json(self) -> Any:  # noqa: ANN401
        return self.body


@pytest.fixture
def posts(monkeypatch: pytest.MonkeyPatch) -> list[Reply | Exception]:
    """Replies to hand out, in order; the posted calls are recorded in `sent`."""
    queue: list[Reply | Exception] = []
    sent.clear()

    def post(url: str, json: dict[str, Any], timeout: float) -> Reply:
        sent.append((url, json))
        reply = queue.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    monkeypatch.setattr(telegram.requests, "post", post)
    monkeypatch.setattr(telegram.time, "sleep", slept.append)
    slept.clear()
    return queue


sent: list[tuple[str, dict[str, Any]]] = []
slept: list[float] = []
BOT = Telegram({"bot_token": "123:abc", "chat_id": "42"})


def test_posts_to_the_chat(posts: list[Reply | Exception]) -> None:
    posts.append(Reply(200))
    assert BOT.send("hi")
    assert sent == [("https://api.telegram.org/bot123:abc/sendMessage", {"chat_id": "42", "text": "hi"})]


def test_waits_as_told_when_rate_limited(posts: list[Reply | Exception]) -> None:
    posts += [Reply(429, {"parameters": {"retry_after": 4}}), requests.ConnectionError(), Reply(200)]
    assert BOT.send("hi")
    assert slept == [5, 3, 1.1]


def test_gives_up_after_five_tries(posts: list[Reply | Exception]) -> None:
    posts += [Reply(500, "boom") for _ in range(5)]
    assert not BOT.send("hi")
    assert len(sent) == 5


def test_refuses_without_token_or_chat() -> None:
    with pytest.raises(NotifierNotConfigured, match="bot token"):
        Telegram().send("hi")


def test_token_stays_hidden() -> None:
    assert "123:abc" not in repr(BOT.settings)
    assert Notifier.get("telegram") is Telegram
