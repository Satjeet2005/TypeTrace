"""Stage 3: line metrics from a coverage map and the (OCR or user) text.

All values are device pixels in the coverage map's frame; rows grow downward. Glyph edges are
located with sub-pixel precision from anti-aliased coverage. Letters are mapped to connected
components by counting (e.g. ``i`` and ``j`` are two components); when the count of components
does not match the text at any configured threshold, class metrics are reported as
unmeasurable rather than guessed.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np
from numpy.typing import NDArray
from skimage.morphology import skeletonize as _skeletonize

from typetrace.config import Config, MetricsConfig, default_config
from typetrace.errors import MetricsError
from typetrace.models import LineMetrics

Cov = NDArray[np.float32]
skeletonize: Any = _skeletonize  # scikit-image is untyped here

_TWO_PART = set('ij:;!?"=')
_THREE_PART = set("%")


@dataclass(frozen=True)
class Component:
    """A connected ink component: pixel bounds ``[x0, x1) x [y0, y1)`` and sub-pixel
    ``top``/``bottom`` edges (rows)."""

    x0: int
    x1: int
    y0: int
    y1: int
    top: float
    bottom: float


def _edge(profile: NDArray[np.float32], from_start: bool) -> float:
    """Sub-pixel edge of a 1-D max-coverage profile: first (or last) row above 5% coverage,
    refined by its partial coverage relative to the adjacent plateau."""
    idx = np.nonzero(profile > 0.05)[0]
    if idx.size == 0:
        return 0.0
    if from_start:
        i = int(idx[0])
        plateau = float(profile[i : i + 3].max())
        c = min(float(profile[i]) / max(plateau, 1e-6), 1.0)
        return i + 1.0 - c
    i = int(idx[-1])
    plateau = float(profile[max(i - 2, 0) : i + 1].max())
    c = min(float(profile[i]) / max(plateau, 1e-6), 1.0)
    return i + c


def components(cov: Cov, thr: float) -> list[Component]:
    """Connected components (8-connectivity) of ``cov > thr``, left to right."""
    n, lab, stats, _ = cv2.connectedComponentsWithStats(
        (cov > thr).astype(np.uint8), connectivity=8
    )
    out: list[Component] = []
    for k in range(1, n):
        x, y, w, h, area = stats[k]
        if area < 2:
            continue
        sub = np.where(lab[y : y + h, x : x + w] == k, cov[y : y + h, x : x + w], 0.0)
        rowmax = sub.max(axis=1)
        out.append(
            Component(
                int(x),
                int(x + w),
                int(y),
                int(y + h),
                y + _edge(rowmax, True),
                y + _edge(rowmax, False),
            )
        )
    return sorted(out, key=lambda c: ((c.x0 + c.x1) / 2.0, c.y0))


def expected_parts(ch: str) -> int:
    """Connected components a character is expected to produce."""
    if ch in _TWO_PART:
        return 2
    if ch in _THREE_PART:
        return 3
    return 1


def map_components(
    text: str, comps: list[Component]
) -> tuple[list[tuple[str, list[Component]]], int]:
    """Align non-space characters to components left to right (dynamic programming).

    Returns ``(mapping, cost)``. A character gets its components only when matched exactly
    (its expected number of parts, cost 0); merged, split, missing or speckle-affected
    characters get ``[]`` so that they are never measured. Costs: extra part / skipped
    speckle 1, missing char 2, two touching 1-part chars sharing one component 2 (both
    unreliable). ``cost == 0`` means a perfect one-to-one mapping.
    """
    chars = [c for c in text if not c.isspace()]
    n, m = len(chars), len(comps)
    exp = [expected_parts(c) for c in chars]
    inf = 10**9
    dp = [[inf] * (m + 1) for _ in range(n + 1)]
    back: list[list[tuple[int, int, str] | None]] = [[None] * (m + 1) for _ in range(n + 1)]
    dp[0][0] = 0

    def relax(i: int, j: int, cost: int, frm: tuple[int, int], kind: str) -> None:
        if cost < dp[i][j]:
            dp[i][j] = cost
            back[i][j] = (frm[0], frm[1], kind)

    for i in range(n + 1):
        for j in range(m + 1):
            base = dp[i][j]
            if base >= inf:
                continue
            if j < m:  # skip a speckle component
                relax(i, j + 1, base + 1, (i, j), "skip")
            if i < n:
                e = exp[i]
                if j + e <= m:
                    relax(i + 1, j + e, base, (i, j), "exact")
                if j + e + 1 <= m:
                    relax(i + 1, j + e + 1, base + 1, (i, j), "extra")
                if e > 1 and j + e - 1 <= m:
                    relax(i + 1, j + e - 1, base + 1, (i, j), "short")
                if e == 1:
                    relax(i + 1, j, base + 2, (i, j), "missing")
                if i + 1 < n and e == 1 and exp[i + 1] == 1 and j + 1 <= m:
                    relax(i + 2, j + 1, base + 2, (i, j), "merge")
    out: list[tuple[str, list[Component]]] = [(c, []) for c in chars]
    i, j = n, m
    while (i, j) != (0, 0):
        step = back[i][j]
        if step is None:
            break
        pi, pj, kind = step
        if kind == "exact":  # multi-part glyphs: order parts top to bottom (dot before stem)
            out[pi] = (chars[pi], sorted(comps[pj : pj + exp[pi]], key=lambda c: c.y0))
        i, j = pi, pj
    return out, dp[n][m]


def stroke_width(cov: Cov) -> float:
    """Mean stroke width in px: ``2 * DT - 1`` averaged over the skeleton of ``cov > 0.5``."""
    binary = cov > 0.5
    if not binary.any():
        return 0.0
    dt = cv2.distanceTransform(binary.astype(np.uint8), cv2.DIST_L2, 5)
    skel = skeletonize(binary)
    vals = dt[skel]
    return float(max(2.0 * vals.mean() - 1.0, 0.0)) if vals.size else 0.0


def _median_edge(
    mapped: list[tuple[str, list[Component]]], letters: str, bottom: bool
) -> float | None:
    """Median top (or bottom) edge of the located letters in ``letters`` (stem part only)."""
    vals = [
        (comp.bottom if bottom else comp.top)
        for ch, comps in mapped
        if ch in letters
        for comp in comps[-1:]
    ]
    return float(np.median(vals)) if vals else None


def _flat_x_height(
    mapped: list[tuple[str, list[Component]]], mc: MetricsConfig, baseline: float
) -> float | None:
    """x-height from flat-topped letters, in px.

    Letters flat at both ends (``flat_both_letters``) give their own ``bottom - top`` and are
    preferred; letters flat only on top (the rest of ``flat_x_letters``) give ``baseline - top``
    and are used only when no flat-both letter was located. Candidates are
    kept only if within 8% (+1 px) of the median round-letter height (``baseline - top`` of the
    overshooting letters, which share the x-height line to within overshoot) when any round
    letters were located; this rejects mis-assigned components.
    """
    own: list[float] = []  # flat at both ends: independent of the baseline estimate
    based: list[float] = []  # flat on top only: needs the baseline
    for ch, cs in mapped:
        if ch not in mc.flat_x_letters or not cs:
            continue
        k = cs[-1]
        if ch in mc.flat_both_letters:
            own.append(k.bottom - k.top)
        else:
            based.append(baseline - k.top)
    cands = own or based  # prefer baseline-independent letters when any are located
    if not cands:
        return None
    rounds = [baseline - cs[-1].top for ch, cs in mapped if ch in mc.round_x_letters and cs]
    if rounds:
        ref = float(np.median(rounds))
        tol = 0.08 * ref + 1.0
        cands = [c for c in cands if abs(c - ref) <= tol]
    return float(np.median(cands)) if cands else None


_NO_BASELINE_SIT = set("gjpqy,;()[]{}/|@$_Q%\"'`")


def _baseline(
    comps: list[Component],
    mapped: list[tuple[str, list[Component]]] | None = None,
    flat_bottom: str = "",
) -> float:
    """Baseline row (sub-pixel).

    With a mapping: the median bottom of ``flat_bottom`` letters if any are present (no
    overshoot). Otherwise: 40th percentile of the bottoms of letters that sit on the
    baseline (descender letters excluded; the percentile favours flat bottoms over overshoot).
    Without: the highest bottom-edge cluster that holds at least 25% of the total ink width, so
    descender clusters (p, q, y, ...) are not mistaken for the baseline.
    """
    if mapped is not None:
        flat = [c.bottom for ch, cs in mapped if ch in flat_bottom for c in cs[-1:]]
        if flat:
            return float(np.median(flat))
        vals = [c.bottom for ch, cs in mapped if ch not in _NO_BASELINE_SIT for c in cs[-1:]]
        if vals:
            return float(np.percentile(vals, 40))
    bottoms = np.array([c.bottom for c in comps])
    widths = np.array([c.x1 - c.x0 for c in comps], dtype=float)
    bins = np.round(bottoms).astype(int)
    total = widths.sum()
    heavy = [b for b in set(bins.tolist()) if widths[bins == b].sum() >= 0.25 * total]
    best_bin = (
        min(heavy) if heavy else max(set(bins.tolist()), key=lambda b: widths[bins == b].sum())
    )
    near = bottoms[np.abs(bottoms - best_bin) <= 1.5]
    return float(np.percentile(near, 40))


def measure_line(cov: Cov, text: str | None, config: Config | None = None) -> LineMetrics:
    """Measure a coverage map ``(H, W) float32``; ``text`` enables class metrics (x-height...)."""
    cfg = config or default_config()
    mc = cfg.metrics
    if float(cov.max()) <= 0.3:
        raise MetricsError("no ink in coverage map")
    col = cov.max(axis=0)
    row = cov.max(axis=1)
    ink_x0, ink_x1 = _edge(col, True), _edge(col, False)
    ink_y0, ink_y1 = _edge(row, True), _edge(row, False)
    sw = stroke_width(cov)

    comps = components(cov, mc.component_thresholds[0])
    baseline = _baseline(comps) if comps else ink_y1
    mapped: list[tuple[str, list[Component]]] | None = None
    if text and any(not c.isspace() for c in text):
        best_cost = 10**9
        for thr in mc.component_thresholds:  # keep the threshold whose mapping is cleanest
            c2 = components(cov, thr)
            mp, cost = map_components(text, c2)
            if cost < best_cost:
                best_cost, mapped, best_comps = cost, mp, c2
            if cost == 0:
                break
        if mapped is not None:
            baseline = _baseline(best_comps, mapped, mc.flat_bottom_letters)

    x_h = cap_h = asc = desc = None
    note = ""
    has_flat = bool(text) and any(c in mc.flat_x_letters for c in text or "")
    has_round = bool(text) and any(c in mc.round_x_letters for c in text or "")
    if not text:
        note = "no text"
    elif not has_flat and has_round:
        note = "only overshooting (round) x-height letters"  # not a guess: unmeasurable
    elif not has_flat:
        note = "no lowercase x-height letters"
    elif mapped is None:
        note = "no mapping"
    else:
        x_h = _flat_x_height(mapped, mc, baseline)
        if x_h is None:
            note = "flat letters present but not reliably located"
    if mapped is not None:
        t = _median_edge(mapped, mc.cap_letters, bottom=False)
        cap_h = None if t is None else baseline - t
        t = _median_edge(mapped, mc.ascender_letters, bottom=False)
        asc = None if t is None else baseline - t
        b = _median_edge(mapped, mc.descender_letters, bottom=True)
        desc = None if b is None else b - baseline

    ref = "x_height" if x_h is not None else ("cap_height" if cap_h is not None else "none")
    return LineMetrics(
        baseline_px=float(baseline),
        x_height_px=None if x_h is None else float(x_h),
        x_height_status="measured" if x_h is not None else "unmeasurable",
        x_height_note=note,
        cap_height_px=cap_h,
        ascender_px=asc,
        descender_px=desc,
        stroke_width_px=sw,
        ink_width_px=float(ink_x1 - ink_x0),
        ink_x0_px=float(ink_x0),
        ink_x1_px=float(ink_x1),
        ink_y0_px=float(ink_y0),
        ink_y1_px=float(ink_y1),
        size_reference=ref,
    )


def glyph_components(
    cov: Cov, text: str, config: Config | None = None
) -> list[tuple[int, str, Component]]:
    """Reliably matched single-component glyphs: ``(text_index, char, component)``.

    Uses the same threshold search and DP alignment as :func:`measure_line`; characters that
    are merged, split, multi-part (``i``, ``j``, ...) or unmatched are dropped.
    """
    mc = (config or default_config()).metrics
    if not text or not any(not c.isspace() for c in text):
        return []
    best: tuple[int, list[tuple[str, list[Component]]]] | None = None
    for thr in mc.component_thresholds:
        mp, cost = map_components(text, components(cov, thr))
        if best is None or cost < best[0]:
            best = (cost, mp)
        if cost == 0:
            break
    assert best is not None
    idx = [i for i, c in enumerate(text) if not c.isspace()]
    return [
        (idx[k], ch, comps[0])
        for k, (ch, comps) in enumerate(best[1])
        if len(comps) == 1 and expected_parts(ch) == 1
    ]
