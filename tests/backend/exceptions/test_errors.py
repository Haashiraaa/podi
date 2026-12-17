"""Every custom error comes from errors.py and is a PodiError."""

from __future__ import annotations

import inspect

from backend.src.exceptions import errors


def test_every_error_is_a_podi_error() -> None:
    classes = [c for _, c in inspect.getmembers(errors, inspect.isclass) if c.__module__ == errors.__name__]
    assert len(classes) > 5
    assert all(issubclass(c, errors.PodiError) for c in classes)


def test_unknown_plugin_message_has_no_quotes() -> None:
    assert str(errors.UnknownPlugin("no strategy plug-in named 'x'")) == "no strategy plug-in named 'x'"
