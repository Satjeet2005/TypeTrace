"""Seeds: size from the ink-height ratio (per candidate), outline x-height check, tracking."""

from __future__ import annotations

import itertools
import logging
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from fontTools.pens.boundsPen import BoundsPen
from fontTools.ttLib import TTFont
from numpy.typing import NDArray

from typetrace.config import Config, default_config
from typetrace.fit.plugins import get_renderer
from typetrace.fonts import FontInfo
from typetrace.models import LineMetrics, RenderParams
from typetrace.render import RenderResult
from typetrace.text.metrics import _edge, glyph_components, stroke_width

log = logging.getLogger(__name__)

Cov = NDArray[np.float32]


@dataclass(frozen=True)
class ObsFacts:
    """Facts about the observed line used by every candidate's seed (device px)."""

    ink_h: float
    ink_w: float
    glyphs: tuple[tuple[int, str, float], ...]  # (text index, char, observed ink height)
    x_height: float | None
    n_clusters: int
    stroke_ratio: float | None = None  # mean stroke width / ink height (scale free)
    slant_deg: float | None = None  # dominant stroke angle from vertical (degrees)
    centroids: tuple[tuple[int, float], ...] = ()  # (text index, sub-pixel x centroid) per glyph


def _x_centroid(cov: Cov, x0: float, x1: float) -> float:
    """Intensity centroid (column coordinate, sub-pixel) of columns ``[x0, x1)`` of ``cov``."""
    a, b = max(int(x0), 0), min(int(x1) + 1, cov.shape[1])
    col = cov[:, a:b].sum(axis=0)
    tot = float(col.sum())
    return a + float((col * np.arange(b - a)).sum() / tot) if tot > 0 else float(x0)


def render_centroids(ren: RenderResult) -> dict[int, float]:
    """Sub-pixel x centroid per single-box glyph cluster of a render (device px)."""
    out: dict[int, float] = {}
    seen: dict[int, int] = {}
    for b in ren.glyphs:
        seen[b.cluster] = seen.get(b.cluster, 0) + 1
    for b in ren.glyphs:
        if seen[b.cluster] == 1 and b.char.strip():
            out[b.cluster] = _x_centroid(ren.coverage, b.x0, b.x1)
    return out


def tracking_correction(
    obs_c: tuple[tuple[int, float], ...], ren_c: dict[int, float]
) -> tuple[float, int]:
    """Median per-gap tracking correction (px) from glyph centroid spacings, and the pair count.

    For consecutive matched glyphs ``i < j`` (``j - i <= 3`` clusters) the observed centroid
    spacing minus the rendered one is ``(j - i)`` times the missing tracking.
    """
    pts = [(i, x) for i, x in obs_c if i in ren_c]
    res = [
        ((xb - xa) - (ren_c[b] - ren_c[a])) / (b - a)
        for (a, xa), (b, xb) in itertools.pairwise(pts)
        if 0 < b - a <= 3
    ]
    return (float(np.median(res)), len(res)) if res else (0.0, 0)


def slant_deg(cov: Cov) -> float | None:
    """Dominant near-vertical stroke angle of ``cov`` in degrees (positive = leaning right).

    Gradient-weighted median of the stroke direction over pixels whose gradient is within 35° of
    horizontal (i.e. near-vertical strokes). ``None`` when there is too little edge evidence.
    """
    if cov.shape[0] < 8 or cov.shape[1] < 8:
        return None
    g = cv2.GaussianBlur(cov.astype(np.float32), (0, 0), 0.8)
    gx = cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3)
    mag = np.hypot(gx, gy)
    ang = np.degrees(np.arctan2(gy, np.where(gx == 0, 1e-9, gx)))  # gradient angle from x axis
    # fold to (-90, 90]: a right-leaning stroke has its gradient pointing down-right (ang > 0)
    ang = np.where(ang > 90, ang - 180, np.where(ang <= -90, ang + 180, ang))
    sel = (np.abs(ang) < 35.0) & (mag > 0.25 * float(mag.max()))
    if int(sel.sum()) < 12:
        return None
    a, w = ang[sel], mag[sel] ** 2
    order = np.argsort(a)
    cw = np.cumsum(w[order])
    return float(a[order][int(np.searchsorted(cw, 0.5 * cw[-1]))])


def stroke_ratio_of(cov: Cov, ink_h: float) -> float | None:
    """Mean stroke width over ink height, or ``None`` when it cannot be measured."""
    if ink_h <= 0:
        return None
    sw = stroke_width(cov)
    return sw / ink_h if sw > 0 else None


def observed_facts(
    cov: Cov, text: str, metrics: LineMetrics, config: Config | None = None
) -> ObsFacts:
    """Whole-line ink size and per-glyph heights of the matched glyphs of ``cov``."""
    comps = glyph_components(cov, text, config)
    glyphs = tuple((i, ch, float(c.bottom - c.top)) for i, ch, c in comps)
    centroids = tuple(
        (i, _x_centroid(cov, c.x0, c.x1)) for i, _, c in comps if cov[:, c.x0 : c.x1].sum() > 0
    )
    return ObsFacts(
        ink_h=metrics.ink_y1_px - metrics.ink_y0_px,
        ink_w=metrics.ink_x1_px - metrics.ink_x0_px,
        glyphs=glyphs,
        x_height=metrics.x_height_px,
        n_clusters=max(len(text.replace(" ", "")), 1),
        stroke_ratio=stroke_ratio_of(cov, metrics.ink_y1_px - metrics.ink_y0_px),
        slant_deg=slant_deg(cov),
        centroids=centroids,
    )


def ink_extent(cov: Cov) -> tuple[float, float, float, float]:
    """Sub-pixel ``(x0, x1, y0, y1)`` of the ink using the same edge rule as the metrics."""
    col, row = cov.max(axis=0), cov.max(axis=1)
    return _edge(col, True), _edge(col, False), _edge(row, True), _edge(row, False)


def glyph_height(ren: RenderResult, index: int, ch: str) -> float | None:
    """Rendered ink height of the glyph for ``text[index]`` (device px), or ``None``."""
    boxes = [b for b in ren.glyphs if b.cluster == index]
    if len(boxes) != 1 or boxes[0].char != ch:
        return None
    b = boxes[0]
    xa, xb = max(int(b.x0), 0), min(int(b.x1) + 1, ren.coverage.shape[1])
    if xb <= xa:
        return None
    row = ren.coverage[:, xa:xb].max(axis=1)
    if float(row.max()) <= 0.3:
        return None
    h = float(_edge(row, False) - _edge(row, True))  # same sub-pixel rule as the observation
    return h if h > 0 else None


@dataclass(frozen=True)
class SizeSeed:
    """Per-candidate size seed and companions at one weight."""

    size_px: float
    tracking_px: float
    method: str  # "glyph_median" | "line"
    ref_ink_w: float  # rendered ink width at the reference size, zero tracking
    x_seed_px: float | None
    warning: str | None
    spread: float | None = None  # MAD/median of the per-glyph size ratios (glyph_median only)
    n_glyphs: int = 0
    stroke_ratio: float | None = None  # of the reference render
    slant_deg: float | None = None  # of the reference render


@lru_cache(maxsize=512)
def outline_height_em(path: str, ch: str, weight: float | None, opsz: float | None) -> float | None:
    """Height of the ``ch`` outline (em) at the given variable location, or ``None``."""
    font = TTFont(path, lazy=True)
    loc: dict[str, float] = {}
    if "fvar" in font:
        for a in font["fvar"].axes:
            v = a.defaultValue
            if a.axisTag == "wght" and weight is not None:
                v = weight
            if a.axisTag == "opsz" and opsz is not None:
                v = opsz
            loc[a.axisTag] = min(max(float(v), a.minValue), a.maxValue)
    gs = font.getGlyphSet(location=loc) if loc else font.getGlyphSet()
    name = (font.getBestCmap() or {}).get(ord(ch))
    if name is None:
        return None
    pen = BoundsPen(gs)  # type: ignore[no-untyped-call]
    gs[name].draw(pen)
    if pen.bounds is None:
        return None
    return float(pen.bounds[3]) / float(font["head"].unitsPerEm)  # type: ignore[attr-defined]


def size_seed(
    font: FontInfo,
    text: str,
    facts: ObsFacts,
    weight: float | None,
    dpr: float,
    config: Config | None = None,
) -> tuple[SizeSeed, int]:
    """Ink-height-ratio size seed for ``font`` at ``weight``; returns ``(seed, renders_used)``.

    Reference render at ``ref_size_px`` (hinting none, ``opsz = size / dpr``). The ratio is the
    median of per-glyph observed/rendered heights over matched glyphs, falling back to the
    whole-line ink height. If the font has an ``opsz`` axis and ``opsz(size0)`` differs from the
    reference, the reference is re-rendered once at ``size0``.
    """
    cfg = config or default_config()
    sc = cfg.search
    ref = sc.ref_size_px
    renders = 1
    ren = get_renderer(cfg)(text, font, RenderParams(size_px=ref, weight=weight, dpr=dpr), cfg)

    stats: dict[str, float] = {}

    def ratio(r: RenderResult, at: float) -> tuple[float, str, float]:
        _, _, ry0, ry1 = ink_extent(r.coverage)
        rx0, rx1, _, _ = ink_extent(r.coverage)
        line_h = ry1 - ry0
        vals = []
        for i, ch, oh in facts.glyphs:
            rh = glyph_height(r, i, ch)
            if rh is not None and rh >= 0.3 * line_h and oh > 0:
                vals.append(oh / rh)
        line_ratio = facts.ink_h / max(line_h, 1e-6)
        if len(vals) >= 3:
            med = float(np.median(vals))
            spread = float(np.median(np.abs(np.array(vals) - med)) / med)
            stats["spread"] = spread
            stats["n"] = float(len(vals))
            # Per-glyph matches are unreliable when the ratios scatter or the median contradicts
            # the whole-line ink height: fall back to the line seed (needs no glyph matching).
            reliable = spread <= sc.seed_spread_max and (
                abs(med / line_ratio - 1.0) <= sc.seed_line_disagree
            )
            if reliable or not sc.seed_fallback:
                return at * med, "glyph_median", rx1 - rx0
            return at * line_ratio, "line_fallback", rx1 - rx0
        stats.pop("spread", None)
        stats["n"] = 0.0
        return at * line_ratio, "line", rx1 - rx0

    size0, method, ref_w = ratio(ren, ref)
    ref_at = ref
    ax = font.axis("opsz")
    if ax is not None:
        lo, hi = ax.min, ax.max
        if abs(min(max(size0 / dpr, lo), hi) - min(max(ref / dpr, lo), hi)) > 0.5:
            renders += 1
            ren = get_renderer(cfg)(
                text, font, RenderParams(size_px=size0, weight=weight, dpr=dpr), cfg
            )
            ref_at = size0
            size0, method, ref_w = ratio(ren, size0)
    n = max(facts.n_clusters - 1, 1)
    ink_w_at_size0 = ref_w * size0 / ref_at
    tracking = (facts.ink_w - ink_w_at_size0) / n
    x_seed = None
    warn = None
    if facts.x_height:
        opsz = min(max(size0 / dpr, ax.min), ax.max) if ax else None
        xe = outline_height_em(str(font.path), "x", weight, opsz)
        if xe:
            x_seed = facts.x_height / xe
            if abs(x_seed - size0) / size0 > sc.seed_warn_rel:
                warn = f"size seeds disagree: ink-height {size0:.1f} px vs x-height {x_seed:.1f} px"
    rc = ren.coverage
    _, _, ry0, ry1 = ink_extent(rc)
    return (
        SizeSeed(
            size0,
            tracking,
            method,
            ink_w_at_size0,
            x_seed,
            warn,
            stats.get("spread"),
            int(stats.get("n", 0)),
            stroke_ratio_of(rc, ry1 - ry0) if sc.staged or sc.stroke_filter else None,
            slant_deg(rc) if sc.slant_filter else None,
        ),
        renders,
    )


def clamp_tracking_px(tracking_px: float, size_px: float, config: Config | None = None) -> float:
    """Clamp tracking to the hard bounds ``[min_em, max_em] * size_px``."""
    fc = (config or default_config()).fit
    return float(min(max(tracking_px, fc.tracking_min_em * size_px), fc.tracking_max_em * size_px))


def font_file_key(font: FontInfo) -> str:
    return str(Path(font.path))
