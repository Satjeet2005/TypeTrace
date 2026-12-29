"""Objective D(θ) = λ1·L1 + λ2·Chamfer + λ3·(1 - SSIM) between observed and rendered coverage.

All terms are unit-free and lie in [0, 1]. Arrays are ``(H, W) float32`` coverage in [0, 1].
Alignment (integer pre-alignment by baseline and left ink edge, then a sub-pixel centroid
shift limited to a few pixels) is part of the evaluation, so D is evaluated at the best
placement of the render on the observation.
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np
from numpy.typing import NDArray

from typetrace.config import Config, default_config
from typetrace.errors import FitError
from typetrace.fit.plugins import get_renderer, get_scorer
from typetrace.fonts import FontInfo
from typetrace.models import RenderParams
from typetrace.render import GlyphCache, RenderResult

Cov = NDArray[np.float32]

MARGIN_PX = 6
MAX_SHIFT_PX = 3.0
INK_THR = 0.3


@dataclass(frozen=True)
class Observation:
    """The observed line prepared for repeated D evaluations.

    ``cov`` is cropped to the ink box plus ``MARGIN_PX``; ``baseline_px`` is in crop rows
    (``None`` when unknown); ``edges`` / ``edge_dt`` support the chamfer term.
    """

    cov: Cov
    baseline_px: float | None
    ink_x0: float
    ink_y0: float
    ink_y1: float
    edges: NDArray[np.bool_]
    edge_dt: Cov
    mass: float
    dilated: NDArray[np.bool_]
    crop_x0: int = 0  # origin of ``cov`` in the coordinates of the map it was cropped from
    crop_y0: int = 0


def _edges(cov: Cov, thr: float) -> NDArray[np.bool_]:
    gx = cv2.Sobel(cov, cv2.CV_32F, 1, 0, ksize=3) / 8.0
    gy = cv2.Sobel(cov, cv2.CV_32F, 0, 1, ksize=3) / 8.0
    return np.asarray(np.hypot(gx, gy) > thr, dtype=np.bool_)


def _edge_dt(edges: NDArray[np.bool_]) -> Cov:
    inv = np.where(edges, 0, 255).astype(np.uint8)
    return np.asarray(cv2.distanceTransform(inv, cv2.DIST_L2, 3), np.float32)


def ink_box(cov: Cov, thr: float = INK_THR) -> tuple[float, float, float, float]:
    """``(x0, x1, y0, y1)`` of pixels above ``thr`` (x1/y1 exclusive); raises on empty maps."""
    ys, xs = np.nonzero(cov > thr)
    if ys.size == 0:
        raise FitError("no ink in coverage map")
    return float(xs.min()), float(xs.max() + 1), float(ys.min()), float(ys.max() + 1)


def make_observation(
    cov: Cov, baseline_px: float | None = None, config: Config | None = None
) -> Observation:
    """Crop ``cov`` to its ink box ± ``MARGIN_PX`` and precompute the edge data."""
    oc = (config or default_config()).objective
    x0, x1, y0, y1 = ink_box(cov)
    h, w = cov.shape
    cx0, cy0 = max(0, int(x0) - MARGIN_PX), max(0, int(y0) - MARGIN_PX)
    cx1, cy1 = min(w, int(x1) + MARGIN_PX), min(h, int(y1) + MARGIN_PX)
    crop = np.ascontiguousarray(cov[cy0:cy1, cx0:cx1], dtype=np.float32)
    edges = _edges(crop, oc.edge_threshold)
    ink = (crop > 0.05).astype(np.uint8)
    dil = cv2.dilate(ink, np.ones((5, 5), np.uint8)) > 0
    return Observation(
        cov=crop,
        baseline_px=None if baseline_px is None else baseline_px - cy0,
        ink_x0=x0 - cx0,
        ink_y0=y0 - cy0,
        ink_y1=y1 - cy0,
        edges=edges,
        edge_dt=_edge_dt(edges),
        mass=float(crop.sum()),
        dilated=dil,
        crop_x0=cx0,
        crop_y0=cy0,
    )


def integer_offset(obs: Observation, ren: RenderResult) -> tuple[int, int]:
    """Integer ``(ox, oy)`` moving the render onto the observation (left ink edge, baseline)."""
    rx0, _, ry0, ry1 = ink_box(ren.coverage)
    ox = round(obs.ink_x0 - rx0)
    if obs.baseline_px is not None:
        oy = round(obs.baseline_px - ren.baseline_px)
    else:
        oy = round((obs.ink_y0 + obs.ink_y1) / 2 - (ry0 + ry1) / 2)
    return ox, oy


def paste(obs: Observation, ren: RenderResult, ox: int, oy: int) -> Cov:
    """The render copied onto an observation-sized canvas at integer offset ``(ox, oy)``."""
    h, w = obs.cov.shape
    rc = ren.coverage
    canvas = np.zeros((h, w), np.float32)
    sy0, sx0 = max(0, -oy), max(0, -ox)
    dy0, dx0 = max(0, oy), max(0, ox)
    hh = min(rc.shape[0] - sy0, h - dy0)
    ww = min(rc.shape[1] - sx0, w - dx0)
    if hh > 0 and ww > 0:
        canvas[dy0 : dy0 + hh, dx0 : dx0 + ww] = rc[sy0 : sy0 + hh, sx0 : sx0 + ww]
    return canvas


def place(
    obs: Observation, ren: RenderResult, fixed: tuple[int, int] | None = None, warp: bool = True
) -> tuple[Cov, int, int, float, float]:
    """Render placed on the observation canvas.

    Returns ``(canvas, ox, oy, sx, sy)``: integer placement and the sub-pixel residual
    ``(sx, sy)`` measured by centroid shift (the canvas is warped by it when ``warp``).
    """
    h, w = obs.cov.shape
    try:
        ox, oy = fixed if fixed is not None else integer_offset(obs, ren)
    except FitError:
        return np.zeros((h, w), np.float32), 0, 0, 0.0, 0.0
    canvas = paste(obs, ren, ox, oy)
    sx, sy = _centroid_shift(obs, canvas)
    if abs(sx) > MAX_SHIFT_PX or abs(sy) > MAX_SHIFT_PX:
        return canvas, ox, oy, 0.0, 0.0
    if warp and (abs(sx) > 0.02 or abs(sy) > 0.02):
        m = np.array([[1, 0, -sx], [0, 1, -sy]], np.float32)
        canvas = np.asarray(cv2.warpAffine(canvas, m, (w, h), flags=cv2.INTER_LINEAR), np.float32)
    return canvas, ox, oy, float(sx), float(sy)


def _centroid_shift(obs: Observation, canvas: Cov) -> tuple[float, float]:
    """Shift ``(sx, sy)`` of the canvas relative to the observation, from intensity centroids.

    Phase correlation was tried first and measured worse (errors up to 0.5 px, sometimes the
    wrong sign, on renders with a known sub-pixel offset); the centroid difference is accurate
    to about 0.05 px near the true parameters. See docs/DECISIONS.md.
    """
    h, w = canvas.shape
    mb = float(canvas.sum())
    if mb <= 0 or obs.mass <= 0:
        return 0.0, 0.0
    xs = np.arange(w, dtype=np.float32)
    ys = np.arange(h, dtype=np.float32)
    ox = float((obs.cov.sum(axis=0) * xs).sum() / obs.mass)
    oy = float((obs.cov.sum(axis=1) * ys).sum() / obs.mass)
    cx = float((canvas.sum(axis=0) * xs).sum() / mb)
    cy = float((canvas.sum(axis=1) * ys).sum() / mb)
    return cx - ox, cy - oy


def _ssim(a: Cov, b: Cov, mask: NDArray[np.bool_], sigma: float) -> float:
    c1, c2 = 0.01**2, 0.03**2
    k = (0, 0)

    def g(x: Cov) -> Cov:
        return np.asarray(cv2.GaussianBlur(x, k, sigma, borderType=cv2.BORDER_REFLECT), np.float32)

    mu_a, mu_b = g(a), g(b)
    saa, sbb, sab = g(a * a) - mu_a * mu_a, g(b * b) - mu_b * mu_b, g(a * b) - mu_a * mu_b
    s = ((2 * mu_a * mu_b + c1) * (2 * sab + c2)) / ((mu_a**2 + mu_b**2 + c1) * (saa + sbb + c2))
    return float(s[mask].mean()) if mask.any() else 1.0


def _glyph_median_error(
    obs: Observation, canvas: Cov, ren: RenderResult, off: tuple[int, int], shift: int
) -> float | None:
    """Median over glyphs of the L1 error after a per-glyph integer shift of up to ``shift`` px."""
    h, w = canvas.shape
    pad = np.pad(canvas, shift)
    errs: list[float] = []
    for g in ren.glyphs:
        xa = max(int(np.floor(g.x0)) + off[0] - 1, 0)
        xb = min(int(np.ceil(g.x1)) + off[0] + 1, w)
        if xb - xa < 2:
            continue
        a = obs.cov[:, xa:xb]
        sa = float(a.sum())
        best = None
        for dy in range(-shift, shift + 1):
            for dx in range(-shift, shift + 1):
                c = pad[shift + dy : shift + dy + h, shift + xa + dx : shift + xb + dx]
                den = sa + float(c.sum())
                if den < 1e-3:
                    continue
                e = float(np.abs(a - c).sum()) / den
                best = e if best is None or e < best else best
        if best is not None:
            errs.append(best)
    return float(np.median(errs)) if errs else None


@dataclass(frozen=True)
class Terms:
    """Objective terms (each in [0, 1]) and the total D."""

    l1: float
    chamfer: float
    ssim_loss: float
    d: float
    dx: float
    dy: float


def objective(
    obs: Observation,
    ren: RenderResult,
    config: Config | None = None,
    placed: tuple[Cov, float, float] | None = None,
    glyph_off: tuple[int, int] | None = None,
) -> Terms:
    """Evaluate D for ``ren`` against ``obs`` (aligned first).

    With ``objective.glyph_mode`` (and ``glyph_off`` = the integer placement of the render on the
    canvas) the score is ``glyph_median_weight * median_i(e_i) + glyph_line_weight * D_line``
    where ``e_i`` is the L1 error of glyph ``i`` after its own best integer x/y shift within
    ``glyph_shift_px`` (shared size, weight and tracking; local alignment per glyph).
    """
    cfg = config or default_config()
    oc, fc = cfg.objective, cfg.fit
    if placed is None:
        canvas, _, _, dx, dy = place(obs, ren)
    else:
        canvas, dx, dy = placed
    a, b = obs.cov, canvas
    l1 = float(np.abs(a - b).sum() / max(obs.mass + float(b.sum()), 1e-6))
    eb = _edges(b, oc.edge_threshold)
    if obs.edges.any() and eb.any():
        dtb = _edge_dt(eb)
        c1 = np.minimum(dtb[obs.edges], oc.chamfer_clip_px).mean()
        c2 = np.minimum(obs.edge_dt[eb], oc.chamfer_clip_px).mean()
        ch = float(0.5 * (c1 + c2) / oc.chamfer_clip_px)
    else:
        ch = 1.0
    mask = obs.dilated | (cv2.dilate((b > 0.05).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0)
    ss = 1.0 - _ssim(a, b, mask, oc.ssim_sigma)
    ss = min(max(ss, 0.0), 1.0)
    d = fc.lambda_l1 * l1 + fc.lambda_chamfer * ch + fc.lambda_ssim * ss
    if oc.glyph_mode and glyph_off is not None and ren.glyphs:
        med = _glyph_median_error(obs, canvas, ren, glyph_off, oc.glyph_shift_px)
        if med is not None:
            d = oc.glyph_median_weight * med + oc.glyph_line_weight * d
    return Terms(l1, ch, ss, d, dx, dy)


@dataclass(frozen=True)
class Evaluation:
    """One D evaluation: terms, the final render and the parameters actually rendered."""

    terms: Terms
    render: RenderResult
    params: RenderParams


def evaluate(
    obs: Observation,
    font: FontInfo,
    text: str,
    params: RenderParams,
    config: Config | None = None,
    subpixel: bool = True,
    cache: GlyphCache | None = None,
) -> Evaluation:
    """Render ``text`` at ``params`` and score it against ``obs``.

    With ``subpixel`` the render is repeated once with the pen offset set to the centroid
    residual, so alignment is exact to the renderer's 1/4 px buckets instead of an interpolated
    warp (which would blur the render and inflate D at the true parameters).
    """
    cfg = config or default_config()
    rend = get_renderer(cfg)
    ren = rend(text, font, params, cfg, cache)
    canvas, ox, oy, sx, sy = place(obs, ren, warp=not subpixel)
    used = params
    if subpixel and (abs(sx) > 0.1 or abs(sy) > 0.1):
        used = params.model_copy(
            update={"offset_x_px": params.offset_x_px - sx, "offset_y_px": params.offset_y_px - sy}
        )
        ren = rend(text, font, used, cfg, cache)
        canvas = paste(obs, ren, ox, oy)
        sx = sy = 0.0
    score = get_scorer(cfg)
    return Evaluation(score(obs, ren, cfg, (canvas, sx, sy), (ox, oy)), ren, used)
