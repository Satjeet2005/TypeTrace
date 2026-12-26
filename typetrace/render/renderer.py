"""``R(font, text, θ)``: HarfBuzz shaping + FreeType rasterisation into a coverage map.

Conventions: image pixels, origin top-left, y down. Coverage maps are ``(H, W) float32`` in
[0, 1] where 1 is full ink. Never uses ``PIL.ImageFont``.
"""

from __future__ import annotations

import math
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import freetype as _freetype
import numpy as np
import uharfbuzz as _hb
from numpy.typing import NDArray

from typetrace.config import Config, default_config
from typetrace.errors import RenderError, UnsupportedGlyphError
from typetrace.fonts.loader import Axis, FontInfo
from typetrace.models import GlyphBox, RenderParams
from typetrace.render.cache import GlyphBitmap, GlyphCache, GlyphKey

# freetype-py and uharfbuzz are (partially) untyped C wrappers: treat them as Any at the boundary.
freetype: Any = _freetype
hb: Any = _hb

_MAX_HANDLES = 16


class _FontHandle:
    """Shaping + raster resources for one font file (not thread-safe)."""

    def __init__(self, path: Path) -> None:
        self.path = path
        data = path.read_bytes()
        self.hb_face = hb.Face(hb.Blob(data))
        self.hb_font = hb.Font(self.hb_face)
        self.ft_face = freetype.Face(str(path))
        self._coords: tuple[tuple[str, float], ...] | None = None

    def set_axes(self, coords: tuple[tuple[str, float], ...], order: tuple[Axis, ...]) -> None:
        """Apply variable-axis coordinates (design-space units) to HarfBuzz and FreeType.

        ``order`` is the font's fvar axis order (FreeType wants coordinates in that order).
        """
        if coords == self._coords:
            return
        if coords:
            by_tag = dict(coords)
            self.hb_font.set_variations(by_tag)
            self.ft_face.set_var_design_coords([by_tag[a.tag] for a in order])
        self._coords = coords


_HANDLES: OrderedDict[Path, _FontHandle] = OrderedDict()
_DEFAULT_CACHES: dict[int, GlyphCache] = {}


def _handle(path: Path) -> _FontHandle:
    h = _HANDLES.get(path)
    if h is None:
        h = _FontHandle(path)
        _HANDLES[path] = h
        while len(_HANDLES) > _MAX_HANDLES:
            _HANDLES.popitem(last=False)
    else:
        _HANDLES.move_to_end(path)
    return h


def _default_cache(cfg: Config) -> GlyphCache:
    size = cfg.render.glyph_cache_size
    cache = _DEFAULT_CACHES.get(size)
    if cache is None:
        cache = _DEFAULT_CACHES[size] = GlyphCache(size)
    return cache


@dataclass(frozen=True)
class RenderResult:
    """Output of :func:`render`.

    ``coverage`` is ``(H, W) float32`` in [0, 1]. ``baseline_px`` is the baseline row
    (image pixels from the top). ``advance_px`` is the total shaped advance including tracking
    between clusters.
    """

    coverage: NDArray[np.float32]
    glyphs: list[GlyphBox] = field(default_factory=list)
    baseline_px: float = 0.0
    advance_px: float = 0.0


def resolve_axes(font: FontInfo, params: RenderParams) -> tuple[tuple[str, float], ...]:
    """Final variable-axis coordinates, sorted by tag, clamped to each axis range.

    ``params.axes`` overrides; otherwise ``wght`` comes from ``params.weight`` (or the axis
    default) and ``opsz`` follows ``size_px / dpr`` (CSS ``font-optical-sizing: auto``).
    Static fonts return ``()``.
    """
    out: list[tuple[str, float]] = []
    for ax in sorted(font.axes, key=lambda a: a.tag):
        if ax.tag in params.axes:
            v = params.axes[ax.tag]
        elif ax.tag == "wght" and params.weight is not None:
            v = params.weight
        elif ax.tag == "opsz":
            v = params.size_px / params.dpr
        else:
            v = ax.default
        out.append((ax.tag, float(min(max(v, ax.min), ax.max))))
    return tuple(out)


def _bucket(frac: float, buckets: int) -> tuple[int, int]:
    """Quantise a fraction in [0, 1) to a bucket. Returns ``(carry, bucket)``."""
    b = round(frac * buckets)
    if b >= buckets:
        return 1, 0
    return 0, b


def _rasterise(
    handle: _FontHandle, gid: int, size_px: float, hinting: str, fx: float, fy: float
) -> GlyphBitmap:
    face = handle.ft_face
    face.set_char_size(round(size_px * 64), 0, 72, 72)
    # fx: shift right; fy: shift down (FreeType y is up) — both in 26.6 units.
    face.set_transform(
        freetype.Matrix(0x10000, 0, 0, 0x10000), freetype.Vector(round(fx * 64), round(-fy * 64))
    )
    flags = freetype.FT_LOAD_NO_BITMAP
    flags |= freetype.FT_LOAD_NO_HINTING if hinting == "none" else freetype.FT_LOAD_TARGET_LIGHT
    face.load_glyph(gid, flags)
    face.glyph.render(freetype.FT_RENDER_MODE_NORMAL)
    bm = face.glyph.bitmap
    if bm.rows == 0 or bm.width == 0:
        return GlyphBitmap(np.zeros((0, 0), np.float32), 0, 0)
    buf = np.array(bm.buffer, dtype=np.uint8).reshape(bm.rows, bm.pitch)[:, : bm.width]
    return GlyphBitmap(
        buf.astype(np.float32) / 255.0, face.glyph.bitmap_left, face.glyph.bitmap_top
    )


def render(
    text: str,
    font: FontInfo,
    params: RenderParams,
    config: Config | None = None,
    cache: GlyphCache | None = None,
) -> RenderResult:
    """Render ``text`` with ``font`` at θ = ``params``.

    Returns the coverage map (``(H, W) float32`` in [0, 1]) and glyph boxes. Kerning and
    standard ligatures follow the config; ligatures are dropped when tracking is non-zero
    (CSS/Chromium behaviour). Tracking is added after every cluster except the last. The first
    pen position is ``padding_px + offset_x_px`` and the baseline row is
    ``padding_px + ceil(ascender_px) + offset_y_px``. Raises :class:`RenderError` subclasses.
    """
    cfg = config or default_config()
    rc = cfg.render
    cache = cache if cache is not None else _default_cache(cfg)
    if not text:
        raise RenderError("cannot render empty text")
    missing = sorted({c for c in text if ord(c) not in font.codepoints})
    if missing:
        raise UnsupportedGlyphError(f"{font.font_id} has no glyph for {missing!r}")
    hinting = params.hinting

    try:
        handle = _handle(font.path)
        coords = resolve_axes(font, params)
        handle.set_axes(coords, font.axes)

        upem = font.units_per_em
        handle.hb_font.scale = (upem, upem)
        buf = hb.Buffer()
        buf.add_str(text)
        buf.guess_segment_properties()
        liga = rc.use_ligatures and abs(params.tracking_px) < 1e-9
        hb.shape(handle.hb_font, buf, {"kern": rc.use_kerning, "liga": liga, "clig": liga})
    except Exception as exc:  # freetype/harfbuzz raise assorted types
        raise RenderError(f"{font.font_id}: shaping failed: {exc}") from exc

    scale = params.size_px / upem
    infos, poss = buf.glyph_infos, buf.glyph_positions
    n = len(infos)
    pad = rc.padding_px
    asc = math.ceil(font.hhea_ascender * scale)
    desc = math.ceil(-font.hhea_descender * scale)
    base_y = pad + asc + params.offset_y_px
    base_iy = math.floor(base_y)
    cy, by = _bucket(base_y - base_iy, rc.subpixel_buckets)
    base_iy += cy

    placed: list[tuple[GlyphBitmap, int, int, int, int]] = []  # bitmap, x0, y0, cluster, glyph idx
    pen = pad + params.offset_x_px
    for i, (info, pos) in enumerate(zip(infos, poss, strict=True)):
        gx = pen + pos.x_offset * scale
        gix = math.floor(gx)
        cx, bx = _bucket(gx - gix, rc.subpixel_buckets)
        gix += cx
        key: GlyphKey = (
            str(font.path),
            round(params.size_px, 4),
            coords,
            hinting,
            info.codepoint,
            bx,
            by,
        )
        bmp = cache.get(key)
        if bmp is None:
            try:
                bmp = _rasterise(
                    handle,
                    info.codepoint,
                    params.size_px,
                    hinting,
                    bx / rc.subpixel_buckets,
                    by / rc.subpixel_buckets,
                )
            except Exception as exc:
                raise RenderError(
                    f"{font.font_id}: rasterising gid {info.codepoint}: {exc}"
                ) from exc
            cache.put(key, bmp)
        iy = base_iy - round(pos.y_offset * scale)
        placed.append((bmp, gix + bmp.left, iy - bmp.top, info.cluster, i))
        adv = pos.x_advance * scale
        if params.advance_mode == "integer":
            unit = params.dpr  # whole CSS px, in device px
            adv = round(adv / unit) * unit
        last_in_cluster = i + 1 == n or infos[i + 1].cluster != info.cluster
        if last_in_cluster and i + 1 < n:
            adv += params.tracking_px
        pen += adv

    # Canvas bounds: metric box, widened to fit any glyph overhang.
    x_min = min([0, *(p[1] - pad for p in placed if p[0].coverage.size)])
    shift = -x_min  # integer shift keeps sub-pixel fractions intact
    ink_right = max([0.0, *(p[1] + p[0].coverage.shape[1] for p in placed if p[0].coverage.size)])
    top_min = min([0, *(p[2] for p in placed if p[0].coverage.size)])
    bot_max = max(
        [base_iy + desc, *(p[2] + p[0].coverage.shape[0] for p in placed if p[0].coverage.size)]
    )
    shift_y = -top_min if top_min < 0 else 0
    width = math.ceil(max(pen, ink_right)) + shift + pad
    height = int(bot_max) + shift_y + pad
    canvas = np.zeros((height, width), dtype=np.float32)

    boxes: list[GlyphBox] = []
    cluster_ends = [*sorted({p[3] for p in placed}), len(text)]
    for bmp, x0, y0, cluster, _ in placed:
        if not bmp.coverage.size:
            continue
        h, w = bmp.coverage.shape
        xs, ys = x0 + shift, y0 + shift_y
        region = canvas[ys : ys + h, xs : xs + w]
        region += bmp.coverage - region * bmp.coverage  # src-over: 1-(1-a)(1-b)
        nxt = cluster_ends[cluster_ends.index(cluster) + 1]
        boxes.append(
            GlyphBox(char=text[cluster:nxt], cluster=cluster, x0=xs, y0=ys, x1=xs + w, y1=ys + h)
        )

    np.clip(canvas, 0.0, 1.0, out=canvas)
    if rc.gamma != 1.0:
        np.power(canvas, rc.gamma, out=canvas)
    return RenderResult(
        coverage=canvas,
        glyphs=boxes,
        baseline_px=float(base_iy + shift_y),
        advance_px=float(pen - pad - params.offset_x_px),
    )
