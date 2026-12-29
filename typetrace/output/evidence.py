"""Evidence images and per-glyph error for a fitted candidate."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from numpy.typing import NDArray

from typetrace.config import Config
from typetrace.fit.objective import Observation, evaluate, integer_offset, paste
from typetrace.fonts import FontInfo
from typetrace.models import GlyphBox, GlyphError, RenderParams

Cov = NDArray[np.float32]


@dataclass(frozen=True)
class Evidence:
    """Arrays behind the evidence images (observation-crop coordinates)."""

    observed: Cov
    rendered: Cov
    residual: Cov
    glyph_errors: list[GlyphError]
    glyph_boxes: list[GlyphBox]


def build_evidence(
    obs: Observation, font: FontInfo, text: str, params: RenderParams, config: Config
) -> Evidence:
    """Re-render the fit, place it on ``obs`` and compute the residual and per-glyph L1.

    A glyph's error is ``sum|obs - ren| / (sum obs + sum ren)`` over its box (0 = perfect).
    """
    ev = evaluate(obs, font, text, params, config, subpixel=True)
    ox, oy = integer_offset(obs, ev.render)
    ren = paste(obs, ev.render, ox, oy)
    resid = np.abs(obs.cov - ren)
    errs: list[GlyphError] = []
    boxes: list[GlyphBox] = []
    h, w = resid.shape
    for g in ev.render.glyphs:
        if g.char.isspace():
            continue
        boxes.append(
            GlyphBox(
                char=g.char,
                cluster=g.cluster,
                x0=round(g.x0 + ox, 2),
                y0=round(g.y0 + oy, 2),
                x1=round(g.x1 + ox, 2),
                y1=round(g.y1 + oy, 2),
            )
        )
        x0, x1 = max(int(g.x0) + ox - 1, 0), min(int(g.x1) + ox + 2, w)
        y0, y1 = max(int(g.y0) + oy - 1, 0), min(int(g.y1) + oy + 2, h)
        if x1 <= x0 or y1 <= y0:
            continue
        num = float(resid[y0:y1, x0:x1].sum())
        den = float(obs.cov[y0:y1, x0:x1].sum() + ren[y0:y1, x0:x1].sum())
        errs.append(GlyphError(char=g.char, cluster=g.cluster, l1=num / max(den, 1e-6)))
    return Evidence(obs.cov, ren, resid.astype(np.float32), errs, boxes)


def overlay_image(ev: Evidence, scale: int = 4) -> NDArray[np.uint8]:
    """Three stacked panels: observed, rendered, overlay (observed red, rendered cyan)."""

    def gray(c: Cov) -> NDArray[np.uint8]:
        return np.repeat((255 - np.clip(c, 0, 1) * 255).astype(np.uint8)[..., None], 3, axis=2)

    o, r = np.clip(ev.observed, 0, 1), np.clip(ev.rendered, 0, 1)
    over = np.stack([255 - o * 255, 255 - o * 255, 255 - r * 255], -1)  # BGR: obs red, render cyan
    panels = [gray(ev.observed), gray(ev.rendered), np.clip(over, 0, 255).astype(np.uint8)]
    sep = np.full((2, panels[0].shape[1], 3), 128, np.uint8)
    stack = np.concatenate([p for pair in zip(panels, [sep] * 3, strict=True) for p in pair][:-1])
    return np.asarray(
        cv2.resize(stack, None, fx=scale, fy=scale, interpolation=cv2.INTER_NEAREST), np.uint8
    )


def heatmap_image(ev: Evidence, scale: int = 4) -> NDArray[np.uint8]:
    """Residual |obs - render| as an inferno heatmap (0 = black, 1 = bright)."""
    v = (np.clip(ev.residual, 0, 1) * 255).astype(np.uint8)
    hm = cv2.applyColorMap(v, cv2.COLORMAP_INFERNO)
    return np.asarray(
        cv2.resize(hm, None, fx=scale, fy=scale, interpolation=cv2.INTER_NEAREST), np.uint8
    )


def mask_image(cov: Cov) -> NDArray[np.uint8]:
    """Ink mask at 1x device pixels: black RGBA (BGRA for OpenCV) with alpha = coverage."""
    a = (np.clip(cov, 0, 1) * 255).round().astype(np.uint8)
    return np.dstack([np.zeros_like(a), np.zeros_like(a), np.zeros_like(a), a])


def write_png(path: Path, img: NDArray[np.uint8]) -> None:
    """Write an image (filesystem access is allowed in ``output/``)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(path), img)


def write_trace(path: Path, trace: list[dict[str, object]]) -> None:
    """Write the optimiser trace as JSON lines (one evaluation per line)."""
    import json

    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as fh:
        for row in trace:
            fh.write(json.dumps(row, sort_keys=True) + "\n")
