"""The plug-in base: settings validation, registry by name, abstract methods enforced."""

from __future__ import annotations

from abc import abstractmethod
from typing import ClassVar

import pytest
from pydantic import BaseModel, ValidationError

from backend.src.plugins import Plugin


class Widget(Plugin):
    """A throwaway plug-in kind for these tests."""

    kind = "widget"
    registry: ClassVar = {}

    @abstractmethod
    def size(self) -> int: ...


class SpinSettings(BaseModel):
    speed: int = 1


class Spinner(Widget):
    name = "spinner"
    settings_model = SpinSettings

    def size(self) -> int:
        return 2


def test_defining_a_plugin_registers_it() -> None:
    assert Widget.get("spinner") is Spinner
    assert Widget.names() == ["spinner"]


def test_unknown_name_lists_the_known_ones() -> None:
    with pytest.raises(KeyError, match="spinner"):
        Widget.get("nope")


def test_settings_are_validated_with_defaults() -> None:
    assert Spinner().settings == SpinSettings()
    assert Spinner({"speed": 5}).settings == SpinSettings(speed=5)
    with pytest.raises(ValidationError):
        Spinner({"speed": "fast"})


def test_abstract_methods_must_be_written() -> None:
    class Half(Widget):
        name = "half"

    with pytest.raises(TypeError):
        Half()  # type: ignore[abstract]
    assert "half" not in Widget.names()


def test_a_name_is_required() -> None:
    with pytest.raises(TypeError, match="must set a `name`"):

        class Nameless(Widget):
            def size(self) -> int:
                return 0


def test_names_are_unique_per_kind() -> None:
    with pytest.raises(TypeError, match="two widget plug-ins"):

        class Copy(Widget):
            name = "spinner"

            def size(self) -> int:
                return 0
