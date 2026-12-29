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
    gidx: int = 0  # row of ``group`` in the sorted list of designs


def load_glyph_instances(index: FontIndex) -> tuple[list[GlyphInstance], list[str]]:
    """Every index instance with its axes and supported characters, plus the sorted designs."""
    groups = sorted({i.group for i in index.instances})
    gi = {g: n for n, g in enumerate(groups)}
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
        out.append(
            GlyphInstance(k, inst.slug, inst.group, p, inst.weight, axes, chars, gi[inst.group])
        )
    return out, groups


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


def augment(cov: Cov, rng: np.random.Generator) -> Cov:
    """Screenshot-like degradations of a glyph coverage crop ``(h, w) float32`` in [0, 1].

    Downscale, blur, gamma, JPEG, noise, contrast loss and OCR-box truncation, each at random.
    """
    c: Any = np.pad(cov, 3)  # cv2 stubs are loose; Any inside
    if rng.random() < 0.25:
        f = rng.uniform(0.5, 0.95)
        h, w = c.shape
        c = cv2.resize(
            c, (max(1, round(w * f)), max(1, round(h * f))), interpolation=cv2.INTER_AREA
        )
    if rng.random() < 0.3:
        c = cv2.GaussianBlur(c, (0, 0), rng.uniform(0.3, 0.8))
    if rng.random() < 0.8:
        c = np.clip(c, 0, 1) ** np.exp(rng.uniform(np.log(0.7), np.log(1.8)))
    if rng.random() < 0.25:
        q = int(rng.integers(50, 96))
        g = np.clip(np.round((1 - c) * 255), 0, 255).astype(np.uint8)
        ok, enc = cv2.imencode(".jpg", g, [cv2.IMWRITE_JPEG_QUALITY, q])
        dec = cv2.imdecode(enc, cv2.IMREAD_GRAYSCALE) if ok else None
        if dec is not None:
            c = 1 - dec.astype(np.float32) / 255
    if rng.random() < 0.2:
        c = c + rng.normal(0, rng.uniform(0.01, 0.04), c.shape).astype(np.float32)
    if rng.random() < 0.15:
        c = c * rng.uniform(0.7, 1.0)
    c = np.clip(c, 0, 1).astype(np.float32)
    if rng.random() < 0.25:
        h, w = c.shape
        side = int(rng.integers(4))
        k = round(rng.uniform(0, 0.08) * (h if side < 2 else w))
        if k > 0:
            if side == 0:
                c = c[k:]
            elif side == 1:
                c = c[: h - k]
            elif side == 2:
                c = c[:, k:]
            else:
                c = c[:, : w - k]
    return np.asarray(c, dtype=np.float32)


def sample_render(
    gr: GlyphRaster, inst: GlyphInstance, ch: str, rng: np.random.Generator, degrade: bool = True
) -> Glyph | None:
    """One randomly parameterised training glyph ``(SIDE, SIDE) uint8``, or None if it is empty."""
    size = float(np.exp(rng.uniform(np.log(7.0), np.log(110.0))))
    hinting = "none" if rng.random() < 0.7 else "light"
    dpr = float(rng.choice([1.0, 2.0, 3.0]))
    wght = None
    if inst.weight is not None:
        lo, hi = next(((a[1], a[3]) for a in inst.axes if a[0] == "wght"), (inst.weight,) * 2)
        wght = float(np.clip(inst.weight + rng.uniform(-20, 20), lo, hi))
    emb = rng.uniform(0, 0.03) * size if (degrade and rng.random() < 0.2) else 0.0
    try:
        cov = gr.render(
            inst, ch, size, hinting=hinting, fx=rng.random(), fy=rng.random(), wght=wght,
            dpr=dpr, embolden_px=emb,
        )  # fmt: skip
    except Exception:  # freetype raises assorted types on odd glyphs
        return None
    if cov.size == 0:
        return None
    return normalize_glyph(augment(cov, rng) if degrade else cov)
