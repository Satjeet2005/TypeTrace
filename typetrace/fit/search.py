"""Candidate fitting: weight screen, size line search, grid + Powell refinement, trace.

Stages per font file (all use :func:`typetrace.fit.objective.evaluate`):

1. ``screen_font``: for every coarse weight (and DPR hypothesis for ``opsz`` fonts) seed the size
   and tracking and evaluate D once.
2. ``line_search``: 5-point size search around the seed (tracking follows analytically to keep
   the ink width), for the best weights.
3. ``refine``: size grid ±6% in 1% steps, then Powell over (size, tracking, weight) inside the hard
   bounds, then the discrete choices hinting {none, light} and advance_mode {linear, integer}.

Every evaluation is appended to the trace (a list of JSON-serialisable dicts) and counted against
the per-candidate render budget.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import numpy as np
from scipy.optimize import minimize

from typetrace.config import Config, default_config
from typetrace.errors import FitError, RenderError
from typetrace.fit.objective import Evaluation, Observation, evaluate
from typetrace.fit.plugins import get_renderer
from typetrace.fit.seed import (
    ObsFacts,
    SizeSeed,
    clamp_tracking_px,
    ink_extent,
    render_centroids,
    size_seed,
    tracking_correction,
)
from typetrace.fonts import FontInfo, load_font_info
from typetrace.index.corpus import weight_values
from typetrace.models import AdvanceMode, Hinting, RenderParams

log = logging.getLogger(__name__)

BAD_D = 3.0  # returned when a render fails (worse than any real D)


@dataclass(frozen=True)
class Point:
    """A parameter point with its objective. ``size0``/``ink_w0``/``n_gaps`` carry the seed."""

    path: str
    size_px: float
    tracking_px: float
    weight: float | None
    hinting: Hinting
    advance_mode: AdvanceMode
    dpr: float
    d: float
    l1: float = 0.0
    chamfer: float = 0.0
    ssim_loss: float = 0.0
    size0: float = 0.0
    tracking0: float = 0.0
    ink_w0: float = 0.0
    n_gaps: int = 1
    seed_method: str = ""
    seed_warning: str | None = None
    x_seed_px: float | None = None
    offset_x_px: float = 0.0
    offset_y_px: float = 0.0
    size_tol: float = 0.0  # relative size bound around size0; 0 = ``fit.size_bound_rel``
    w_lo: float | None = None  # narrowed weight range for the refinement
    w_hi: float | None = None
    stroke_err: float | None = None

    def params(self) -> RenderParams:
        return RenderParams(
            size_px=self.size_px,
            weight=self.weight,
            tracking_px=self.tracking_px,
            hinting=self.hinting,
            advance_mode=self.advance_mode,
            dpr=self.dpr,
        )


@dataclass
class FileFit:
    """Result of fitting one font file."""

    path: str
    points: list[Point]
    n_renders: int = 0
    trace: list[dict[str, Any]] = field(default_factory=list)
    seconds: float = 0.0
    pruned_err: float | None = None  # stroke error of a static file skipped by the stroke filter


_FONTS: dict[str, FontInfo] = {}


def get_font(path: str) -> FontInfo:
    """Cached :class:`FontInfo` (bounded)."""
    f = _FONTS.get(path)
    if f is None:
        if len(_FONTS) > 512:
            _FONTS.clear()
        f = _FONTS[path] = load_font_info(path)
    return f


@dataclass(frozen=True)
class Window:
    """One scored stretch of the line: its text, observation and facts (device px)."""

    text: str
    obs: Observation
    facts: ObsFacts


class Evaluator:
    """Counts renders, enforces the budget and records the trace for one candidate.

    With ``extra`` windows the objective is the mean D over the primary and the extra windows;
    every window is aligned on its own (a local x/y offset), so drift or a misread character in
    one place cannot dominate. Tracking is solved per window and averaged.
    """

    def __init__(
        self,
        font: FontInfo,
        text: str,
        obs: Observation,
        cfg: Config,
        budget: int | None = None,
        facts: ObsFacts | None = None,
        extra: Sequence[Window] = (),
    ) -> None:
        self.font, self.text, self.obs, self.cfg = font, text, obs, cfg
        self.facts = facts
        self.windows: list[Window] = ([Window(text, obs, facts)] if facts else []) + list(extra)
        self.budget = budget or cfg.fit.max_renders_per_candidate
        self.n_renders = 0
        self.trace: list[dict[str, Any]] = []

    def exhausted(self) -> bool:
        return self.n_renders >= self.budget

    def _solve_tracking(self, p: Point) -> Point:
        """Tracking that makes the rendered ink width equal the observed one (mean over windows)."""
        trs = []
        for w in self.windows:
            if w.facts.n_clusters <= 1:
                continue
            r1 = get_renderer(self.cfg)(w.text, self.font, p.params(), self.cfg)
            self.n_renders += 1
            rx0, rx1, _, _ = ink_extent(r1.coverage)
            gaps = max(w.facts.n_clusters - 1, 1)
            t_w = p.tracking_px + (w.facts.ink_w - (rx1 - rx0)) / gaps
            if self.cfg.search.glyph_tracking:
                corr, npairs = tracking_correction(w.facts.centroids, render_centroids(r1))
                if npairs >= self.cfg.search.glyph_tracking_min_pairs:
                    trs.append(p.tracking_px + corr)
                    continue
            trs.append(t_w)
        if not trs:
            return p
        return replace(p, tracking_px=clamp_tracking_px(float(np.mean(trs)), p.size_px, self.cfg))

    def __call__(
        self, p: Point, stage: str, subpixel: bool = True, solve_tracking: bool = False
    ) -> Point:
        if self.exhausted():
            return replace(p, d=BAD_D)
        try:
            if solve_tracking and self.windows:
                p = self._solve_tracking(p)
            params = p.params()
            wins = self.windows or [Window(self.text, self.obs, None)]  # type: ignore[arg-type]
            evs: list[Evaluation] = []
            for w in wins:
                evs.append(evaluate(w.obs, self.font, w.text, params, self.cfg, subpixel=subpixel))
                self.n_renders += 2 if subpixel else 1
        except (RenderError, FitError):
            return replace(p, d=BAD_D)
        ev = evs[0]

        def mean(attr: str) -> float:
            return float(np.mean([getattr(e.terms, attr) for e in evs]))

        out = replace(
            p,
            d=mean("d"),
            l1=mean("l1"),
            chamfer=mean("chamfer"),
            ssim_loss=mean("ssim_loss"),
            offset_x_px=ev.params.offset_x_px,
            offset_y_px=ev.params.offset_y_px,
        )
        self.trace.append(
            {
                "file": Path(p.path).name,
                "stage": stage,
                "size_px": round(p.size_px, 4),
                "tracking_px": round(p.tracking_px, 4),
                "weight": None if p.weight is None else round(p.weight, 2),
                "hinting": p.hinting,
                "advance_mode": p.advance_mode,
                "dpr": p.dpr,
                "d": round(out.d, 5),
                "l1": round(out.l1, 5),
                "chamfer": round(out.chamfer, 5),
                "ssim_loss": round(out.ssim_loss, 5),
            }
        )
        return out


def coarse_weights(font: FontInfo, cfg: Config) -> Sequence[float | None]:
    """Weights to screen: each static instance (``None``) or every 100 on a variable axis."""
    ax = font.axis("wght")
    if ax is None:
        return [None]
    vals = [
        w
        for w in weight_values(font, cfg.search.weight_coarse_step)
        if w is not None and 100 <= w <= 900
    ]
    return vals or [float(min(max(ax.default, ax.min), ax.max))]


def dpr_hypotheses(font: FontInfo, dpr: float | None) -> list[float]:
    """DPR values to fit: the given one, else {1, 2, 3} for ``opsz`` fonts and {1} otherwise."""
    if dpr is not None:
        return [float(dpr)]
    return [1.0, 2.0, 3.0] if font.axis("opsz") is not None else [1.0]


def tracking_for_size(p: Point, size_px: float, cfg: Config) -> float:
    """Tracking that keeps the seed's ink width when the size changes (linear model)."""
    t = p.tracking0 - p.ink_w0 * (size_px / p.size0 - 1.0) / p.n_gaps
    return clamp_tracking_px(t, size_px, cfg)


def screen_font(
    path: str,
    text: str,
    obs: Observation,
    facts: ObsFacts,
    dpr: float | None,
    cfg: Config | None = None,
    extra: Sequence[Window] = (),
    force: bool = False,
) -> FileFit:
    """Stage 1+2 for one file: seed and evaluate every coarse weight, line-search the best two."""
    cfg = cfg or default_config()
    t0 = time.perf_counter()
    font = get_font(path)
    ev = Evaluator(font, text, obs, cfg, facts=facts, extra=extra)
    sc = cfg.search
    pts: list[Point] = []
    pruned_err: float | None = None
    wts = list(coarse_weights(font, cfg))
    for dp in dpr_hypotheses(font, dpr):
        seeds: list[tuple[float | None, SizeSeed]] = []
        for w in wts:
            try:
                seed, n = size_seed(font, text, facts, w, dp, cfg)
            except (RenderError, FitError):
                continue
            ev.n_renders += n
            seeds.append((w, seed))
        if (
            sc.slant_filter
            and facts.slant_deg is not None
            and facts.ink_h >= sc.slant_min_ink_px
            and facts.n_clusters >= sc.slant_min_chars
            and seeds
            and seeds[0][1].slant_deg is not None
            and abs(seeds[0][1].slant_deg - facts.slant_deg) > sc.slant_tol_deg
        ):
            continue  # upright vs italic: this instance cannot be the observed one
        errs: dict[int, float] = {}
        if (
            (sc.staged or sc.stroke_filter)
            and facts.stroke_ratio
            and facts.ink_h >= sc.stroke_min_ink_px
        ):
            for i, (_, sd) in enumerate(seeds):
                if sd.stroke_ratio:
                    errs[i] = abs(float(np.log(sd.stroke_ratio / facts.stroke_ratio)))
        keep = list(range(len(seeds)))
        if errs and sc.stroke_filter:
            thin = font.os2_weight_class <= sc.stroke_never_prune_class
            if len(seeds) > 1:  # variable font: the closest weights (and always Thin/ExtraLight)
                keep = sorted(errs, key=lambda i: errs[i])[: sc.stroke_keep]
                keep += [
                    i for i, (w, _) in enumerate(seeds)
                    if w is not None and w <= sc.stroke_never_prune_class and i not in keep
                ]  # fmt: skip
            elif errs[0] > sc.stroke_tol_static_ln and not thin and not force:
                keep = []  # static file whose strokes are clearly off
                pruned_err = errs[0]
        w_lo: float | None = None
        w_hi: float | None = None
        ws: list[float] = []
        if errs and sc.staged and len(seeds) > 1 and keep:
            ws = [float(x) for i in keep if (x := seeds[i][0]) is not None]
            if ws:
                w_lo, w_hi = min(ws) - sc.weight_fine_step, max(ws) + sc.weight_fine_step
        for i in keep:
            w, seed = seeds[i]
            size = seed.size_px
            tr = clamp_tracking_px(seed.tracking_px, size, cfg)
            confident = (
                sc.staged
                and seed.method == "glyph_median"
                and seed.n_glyphs >= sc.seed_conf_min_glyphs
                and seed.spread is not None
                and seed.spread <= sc.seed_conf_spread
                and seed.warning is None
            )
            p = Point(
                path, size, tr, w, "none", "linear", dp, BAD_D, size0=size, tracking0=tr,
                ink_w0=seed.ref_ink_w, n_gaps=max(facts.n_clusters - 1, 1),
                seed_method=seed.method, seed_warning=seed.warning, x_seed_px=seed.x_seed_px,
                size_tol=sc.size_tol_confident if confident else 0.0,
                w_lo=w_lo, w_hi=w_hi, stroke_err=errs.get(i),
            )  # fmt: skip
            pts.append(ev(p, "screen", subpixel=False))
    pts.sort(key=lambda q: q.d)
    out: list[Point] = []
    for base in pts[:2]:
        best = base
        for f in cfg.search.size_line_steps:
            if f == 0.0:
                continue
            size = base.size0 * (1 + f)
            q = replace(base, size_px=size, tracking_px=tracking_for_size(base, size, cfg))
            q = ev(q, "line", subpixel=False)
            if q.d < best.d:
                best = q
        out.append(best)
    out.sort(key=lambda q: q.d)
    pruned = pruned_err if not pts else None
    return FileFit(path, out + pts[2:4], ev.n_renders, ev.trace, time.perf_counter() - t0, pruned)


def _powell(
    ev: Evaluator,
    start: Point,
    cfg: Config,
    stage: str,
    maxfev: int,
    with_weight: bool,
) -> Point:
    """Powell over (size, weight) with tracking solved from the ink width; best point returned.

    Units: u0 = size change in % of the seed, u1 = weight change in units of 50. Bounds are the
    hard ones (size within ±``size_bound_rel`` of the seed, weight inside the axis range).
    """
    fc = cfg.fit
    ax = ev.font.axis("wght") if with_weight else None
    w0 = start.weight if start.weight is not None else 0.0
    x0 = [(start.size_px / start.size0 - 1.0) * 100.0, 0.0]
    tol = start.size_tol or fc.size_bound_rel
    wlo = max(ax.min, 100.0, start.w_lo if start.w_lo is not None else 0.0) if ax else 0.0
    whi = min(ax.max, 900.0, start.w_hi if start.w_hi is not None else 1e9) if ax else 0.0
    bounds = [
        (-tol * 100.0, tol * 100.0),
        ((wlo - w0) / 50.0, (whi - w0) / 50.0) if ax else (0.0, 1e-9),
    ]
    best = [start]

    def make(x: Any) -> Point:
        size = start.size0 * (1.0 + float(x[0]) / 100.0)
        return replace(
            start,
            size_px=size,
            weight=(w0 + float(x[1]) * 50.0) if ax else start.weight,
        )

    def f(x: Any) -> float:
        q = ev(make(x), stage, subpixel=False, solve_tracking=True)
        if q.d < best[0].d:
            best[0] = q
        return q.d

    minimize(  # type: ignore[no-untyped-call]
        f,
        np.array(x0, float),
        method="Powell",
        bounds=bounds,
        options={
            "maxfev": maxfev,
            "xtol": 1e-3,
            "ftol": 1e-5,
            "direc": np.diag([0.6, 0.6 if ax else 1e-9]),
        },
    )
    return best[0]


def _polish(ev: Evaluator, p: Point, cfg: Config, stage: str) -> Point:
    """Exact sub-pixel evaluation of ``p`` plus a 5-point tracking line search (±0.01 em)."""
    best = ev(p, stage)
    for k in (-0.01, -0.005, 0.005, 0.01):
        q = ev(
            replace(
                p, tracking_px=clamp_tracking_px(p.tracking_px + k * p.size_px, p.size_px, cfg)
            ),
            stage,
        )
        if q.d < best.d:
            best = q
    return best


def refine(
    path: str,
    start: Point,
    text: str,
    obs: Observation,
    facts: ObsFacts,
    cfg: Config | None = None,
    try_integer_above: float = 0.25,
    extra: Sequence[Window] = (),
) -> FileFit:
    """Stage 3: size grid, Powell, tracking polish, then hinting and advance-mode alternatives."""
    cfg = cfg or default_config()
    t0 = time.perf_counter()
    font = get_font(path)
    ev = Evaluator(font, text, obs, cfg, facts=facts, extra=extra)
    sc = cfg.search
    best = ev(start, "refine-start", subpixel=False, solve_tracking=True)
    step = cfg.fit.size_grid_step_rel
    n = round(cfg.fit.size_grid_rel / step)
    for k in range(-n, n + 1):
        if k == 0:
            continue
        size = start.size_px * (1 + k * step)
        if abs(size / start.size0 - 1) > (start.size_tol or cfg.fit.size_bound_rel):
            continue
        q = ev(replace(start, size_px=size), "grid", subpixel=False, solve_tracking=True)
        if q.d < best.d:
            best = q
    best = _powell(ev, best, cfg, "powell", sc.powell_maxfev, with_weight=True)
    best = _polish(ev, best, cfg, "polish")
    alts: list[Point] = [best]
    half = max(sc.powell_maxfev // 3, 20)
    light = _powell(ev, replace(best, hinting="light"), cfg, "powell-light", half, True)
    if light.d < best.d * 1.05:  # polish only when it can matter
        light = _polish(ev, light, cfg, "polish-light")
        if light.d < best.d * 0.98:
            alts.append(light)
    ref = min(alts, key=lambda q: q.d)
    if ref.d > try_integer_above:
        for h in ("none", "light"):
            hint: Hinting = "none" if h == "none" else "light"
            q = _powell(
                ev,
                replace(ref, hinting=hint, advance_mode="integer"),
                cfg,
                "powell-int",
                half,
                False,
            )
            if q.d < ref.d * 0.9:
                alts.append(_polish(ev, q, cfg, "polish-int"))
    final = min(alts, key=lambda q: q.d)
    return FileFit(path, [final], ev.n_renders, ev.trace, time.perf_counter() - t0)


def full_line(
    path: str, start: Point, text: str, obs: Observation, facts: ObsFacts, cfg: Config | None = None
) -> FileFit:
    """Re-score a window fit on the whole line (tracking solved from the full ink width)."""
    cfg = cfg or default_config()
    t0 = time.perf_counter()
    ev = Evaluator(get_font(path), text, obs, cfg, facts=facts)
    p = ev(start, "full", subpixel=False, solve_tracking=True)
    p = _polish(ev, p, cfg, "full-polish")
    return FileFit(path, [p], ev.n_renders, ev.trace, time.perf_counter() - t0)
