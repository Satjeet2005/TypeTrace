"""Pluggable scorer and renderer: the two seams research experiments swap.

A *scorer* maps ``(observation, render)`` to the objective terms; a *renderer* maps
``(text, font, params)`` to a coverage map. The defaults are the baseline implementations, so an
empty ``[research]`` section changes nothing. Selection is by name from ``config.research``; the
modules in ``research.plugins`` are imported first and register implementations here. Registries
are process-local and populated only by explicit imports (no filesystem or network access).
"""

from __future__ import annotations

import importlib
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from typetrace.config import Config
from typetrace.errors import TypeTraceError

if TYPE_CHECKING:
    from typetrace.fit.objective import Terms

# Signatures (kept loose so plugins can add keyword-only extras):
#   Renderer: (text: str, font: FontInfo, params: RenderParams, config: Config | None,
#              cache: GlyphCache | None) -> RenderResult
#   Scorer:   (obs: Observation, ren: RenderResult, config: Config | None,
#              placed: tuple[Cov, float, float] | None, glyph_off: tuple[int, int] | None) -> Terms
Renderer = Callable[..., Any]
Scorer = Callable[..., "Terms"]

_SCORERS: dict[str, Scorer] = {}
_RENDERERS: dict[str, Renderer] = {}
_LOADED: set[str] = set()


class PluginError(TypeTraceError):
    """An unknown scorer / renderer name or a plugin module that cannot be imported."""


def register_scorer(name: str) -> Callable[[Scorer], Scorer]:
    """Decorator: register ``fn`` as scorer ``name`` (``"default"`` is reserved)."""

    if name == "default":
        raise PluginError("the name 'default' is reserved for the baseline scorer")

    def deco(fn: Scorer) -> Scorer:
        _SCORERS[name] = fn
        return fn

    return deco


def register_renderer(name: str) -> Callable[[Renderer], Renderer]:
    """Decorator: register ``fn`` as renderer ``name`` (``"default"`` is reserved)."""

    if name == "default":
        raise PluginError("the name 'default' is reserved for the baseline renderer")

    def deco(fn: Renderer) -> Renderer:
        _RENDERERS[name] = fn
        return fn

    return deco


def _load(config: Config) -> None:
    for mod in config.research.plugins:
        if mod not in _LOADED:
            try:
                importlib.import_module(mod)
            except ImportError as exc:
                raise PluginError(f"cannot import research plugin {mod!r}: {exc}") from exc
            _LOADED.add(mod)


def get_scorer(config: Config) -> Scorer:
    """The scorer selected by ``config.research.scorer``."""
    name = config.research.scorer
    if name == "default":
        from typetrace.fit.objective import objective

        return objective
    _load(config)
    if name not in _SCORERS:
        raise PluginError(f"unknown scorer {name!r}; registered: {sorted(_SCORERS)}")
    return _SCORERS[name]


def get_renderer(config: Config) -> Renderer:
    """The renderer selected by ``config.research.renderer``."""
    name = config.research.renderer
    if name == "default":
        from typetrace.render import render

        return render
    _load(config)
    if name not in _RENDERERS:
        raise PluginError(f"unknown renderer {name!r}; registered: {sorted(_RENDERERS)}")
    return _RENDERERS[name]
