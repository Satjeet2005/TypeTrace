"""HarfBuzz shaping, FreeType rasteriser and glyph cache: ``R(font, text, θ)``."""

from typetrace.render.cache import GlyphCache
from typetrace.render.renderer import RenderResult, render, resolve_axes

__all__ = ["GlyphCache", "RenderResult", "render", "resolve_axes"]
