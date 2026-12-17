"""A stand-in for BinanceClient that answers from canned JSON."""

from __future__ import annotations

from typing import Any


class FakeClient:
    def __init__(self, answers: dict[str, Any]) -> None:
        self.answers = answers
        self.calls: list[tuple[str, dict[str, Any] | None]] = []

    def get(self, path: str, params: dict[str, Any] | None = None) -> Any:  # noqa: ANN401
        self.calls.append((path, params))
        return self.answers[path]
