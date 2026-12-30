"""Regression: static answers report the file's OS/2 weight."""

from __future__ import annotations

from types import SimpleNamespace

from typetrace.pipeline import _file_weight


def test_static_file_weight_comes_from_the_file() -> None:
    """A static answer reported no weight and CSS `font-weight: 400` for every file."""
    static = SimpleNamespace(is_variable=False, os2_weight_class=700)
    variable = SimpleNamespace(is_variable=True, os2_weight_class=400)
    assert _file_weight(None, static) == 700.0  # type: ignore[arg-type]
    assert _file_weight(None, variable) is None  # type: ignore[arg-type]
    assert _file_weight(512.0, variable) == 512.0  # type: ignore[arg-type]
