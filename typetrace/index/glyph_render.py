"""Glyph rasterising and normalisation shared by the glyph model's training, prototypes and queries.

Single glyphs are rasterised with FreeType (unhinted or light hinting, linear coverage, sub-pixel
offsets), the same settings as the line renderer. Every glyph crop (training, prototype or an OCR
box of a screenshot) goes through :func:`normalize_glyph`: tight ink box (coverage above
``INK_T``), 1 px margin, scaled so the longer side is ``FIT`` px keeping the aspect ratio, centred
in ``SIDE`` x ``SIDE``. Reads font files only (invariant 3).
"""

from __future__ import annotations

import ctypes
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

import cv2
import freetype as _freetype
import numpy as np
from fontTools.ttLib import TTFont
from numpy.typing import NDArray

if TYPE_CHECKING:
    from typetrace.index.store import FontIndex

freetype: Any = _freetype  # untyped C wrapper: Any at the boundary

CHARSET = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789$%#&+:,.!?@-()/'\""
CHAR_IDX = {c: i for i, c in enumerate(CHARSET)}
SIDE = 48  # px, side of the normalised glyph image
FIT = 40  # px, longer side of the glyph inside it
INK_T = 0.2  # coverage threshold for the ink box

Cov = NDArray[np.float32]
Glyph = NDArray[np.uint8]


@dataclass(frozen=True)
class GlyphInstance:
    """One index instance as the glyph model sees it."""

    idx: int  # row in ``FontIndex.instances``
    slug: str
    group: str
    path: str
    weight: float | None
    axes: tuple[tuple[str, float, float, float], ...]  # (tag, min, default, max)
    chars: tuple[int, ...]  # CHAR_IDX values covered by the font's cmap


def load_glyph_instances(index: FontIndex) -> list[GlyphInstance]:
    """Every index instance with its variable axes and the supported characters."""
    info: dict[str, tuple[tuple[tuple[str, float, float, float], ...], tuple[int, ...]]] = {}
    out: list[GlyphInstance] = []
    for k, inst in enumerate(index.instances):
        p = str(inst.path)
        if p not in info:
            f = TTFont(p, lazy=True)
            axes = (
                tuple(
                    (a.axisTag, float(a.minValue), float(a.defaultValue), float(a.maxValue))
                    for a in f["fvar"].axes
                )
                if "fvar" in f
                else ()
            )
            cmap = f.getBestCmap() or {}
            info[p] = (axes, tuple(CHAR_IDX[c] for c in CHARSET if ord(c) in cmap))
            f.close()
        axes, chars = info[p]
        out.append(GlyphInstance(k, inst.slug, inst.group, p, inst.weight, axes, chars))
    return out


class GlyphRaster:
    """Per-process FreeType face cache and single-glyph rasteriser."""

    def __init__(self) -> None:
        self.faces: dict[str, Any] = {}
        self.coords: dict[str, tuple[float, ...]] = {}

    def _face(self, path: str) -> Any:
        f = self.faces.get(path)
        if f is None:
            f = freetype.Face(path)
            self.faces[path] = f
        return f

    def render(
        self,
        inst: GlyphInstance,
        ch: str,
        size_px: float,
        *,
        hinting: str = "none",
        fx: float = 0.0,
        fy: float = 0.0,
        wght: float | None = None,
        dpr: float = 1.0,
        embolden_px: float = 0.0,
    ) -> Cov:
        """Coverage ``(h, w) float32`` in [0, 1] of one glyph at ``size_px`` device px

        ``opsz`` follows ``size_px / dpr``; ``wght`` defaults to the instance weight.
        """
        face = self._face(inst.path)
        if inst.axes:
            vals = []
            for tag, lo, de, hi in inst.axes:
                if tag == "wght":
                    dw = inst.weight if inst.weight is not None else de
                    v = wght if wght is not None else dw
                elif tag == "opsz":
                    v = size_px / dpr
                else:
                    v = de
                vals.append(float(min(max(v, lo), hi)))
            t = tuple(vals)
            if self.coords.get(inst.path) != t:
                face.set_var_design_coords(list(t))
                self.coords[inst.path] = t
        face.set_char_size(max(1, round(size_px * 64)), 0, 72, 72)
        face.set_transform(
            freetype.Matrix(0x10000, 0, 0, 0x10000),
            freetype.Vector(round(fx * 64), round(-fy * 64)),
        )
        flags = freetype.FT_LOAD_NO_BITMAP
        flags |= freetype.FT_LOAD_NO_HINTING if hinting == "none" else freetype.FT_LOAD_TARGET_LIGHT
        face.load_char(ch, flags)
        if embolden_px > 0:
            outline = face.glyph._FT_GlyphSlot.contents.outline
            freetype.raw.FT_Outline_Embolden(ctypes.byref(outline), round(embolden_px * 64))
        face.glyph.render(freetype.FT_RENDER_MODE_NORMAL)
        bm = face.glyph.bitmap
        rows, width, pitch = bm.rows, bm.width, bm.pitch
        if rows == 0 or width == 0:
            return np.zeros((0, 0), np.float32)
        buf = np.ctypeslib.as_array(bm._FT_Bitmap.buffer, shape=(rows * pitch,))
        return np.asarray(buf.reshape(rows, pitch)[:, :width].astype(np.float32) / 255.0)


def normalize_glyph(cov: Cov) -> Glyph | None:
    """Coverage crop ``(h, w) float32`` in [0, 1] -> ``(SIDE, SIDE) uint8`` (255 = ink), or None."""
    m = cov > INK_T
    if not m.any():
        return None
    ys = np.nonzero(m.any(axis=1))[0]
    xs = np.nonzero(m.any(axis=0))[0]
    y0, y1 = max(ys[0] - 1, 0), min(ys[-1] + 2, cov.shape[0])
    x0, x1 = max(xs[0] - 1, 0), min(xs[-1] + 2, cov.shape[1])
    c = cov[y0:y1, x0:x1]
    h, w = c.shape
    s = FIT / max(h, w)
    nh, nw = max(1, round(h * s)), max(1, round(w * s))
    interp = cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR
    r = cv2.resize(c, (nw, nh), interpolation=interp)
    out = np.zeros((SIDE, SIDE), np.float32)
    oy, ox = (SIDE - nh) // 2, (SIDE - nw) // 2
    out[oy : oy + nh, ox : ox + nw] = r
    return np.asarray(np.clip(np.round(out * 255), 0, 255).astype(np.uint8))


def resolve_path(p: str | Path, root: Path) -> Path:
    """``p`` if absolute, else relative to ``root``."""
    q = Path(p)
    return q if q.is_absolute() else root / q
