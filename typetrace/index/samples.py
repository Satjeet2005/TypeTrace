"""Index sample rendering and the shared line normalisation (index side and query side)."""

from __future__ import annotations

import logging
from dataclasses import dataclass

import cv2
import numpy as np
from numpy.typing import NDArray

from typetrace.config import Config, default_config
from typetrace.errors import IndexError_, RenderError
from typetrace.fonts import FontInfo
from typetrace.index.corpus import FontInstance
from typetrace.models import RenderParams
from typetrace.render import render

log = logging.getLogger(__name__)

Cov = NDArray[np.float32]

# Fixed UI strings, mixed lengths. Disjoint from the synth vocabulary (checked by a test).
INDEX_STRINGS: tuple[str, ...] = (
    "Hg",
    "Rag",
    "Wyvern",
    "Quick fox",
    "Handgloves",
    "Sphinx of quartz",
    "Rhythm 4096",
    "Gravity & Wonder",
    "Judge my vow, zealous",
    "Typography breathes quietly",
    # second set (index 10-19): more short strings, digits, punctuation
    "Qx",
    "fi",
    "Zk&",
    "a1",
    "Ixia 25",
    "Bright Jazz",
    "Kyle's 90% off",
    "Vexed fjords quickly",
    "Pack my box with five dozen jugs",
    "Zebra Yacht, Queen: 7.5",
    # third set (index 20-29): digits, symbols and very short strings
    "0123456789",
    "$8,420.15",
    "3:47 PM",
    "+ - = %",
    "#27",
    "oc ss",
    "Il1|",
    "Ae",
    "ky",
    "UI-Kit",
)

PATCH = 14


@dataclass(frozen=True)
class NormalisedLine:
    """A line ready for the embedder.

    ``image`` is ``(70, max_width_px)`` float32 coverage in [0, 1] (0 = background), and
    ``valid_cols`` the number of 14 px patch columns that contain ink (the rest is padding).
    """

    image: Cov
    valid_cols: int


def normalise_line(cov: Cov, config: Config | None = None) -> NormalisedLine:
    """Crop ``cov`` ``(H, W) float32`` to its ink box plus margin, scale to 64 px tall, pad.

    Lines wider than ``max_width_px`` after scaling keep their left part. Raises
    :class:`IndexError_` when there is no ink.
    """
    ic = (config or default_config()).index
    ys, xs = np.nonzero(cov > 0.1)
    if ys.size == 0:
        raise IndexError_("no ink in line")
    y0, y1, x0, x1 = int(ys.min()), int(ys.max()) + 1, int(xs.min()), int(xs.max()) + 1
    m = max(1, round(ic.margin_rel * (y1 - y0)))
    h, w = cov.shape
    crop = np.zeros((y1 - y0 + 2 * m, x1 - x0 + 2 * m), np.float32)
    sy0, sx0 = max(0, y0 - m), max(0, x0 - m)
    sy1, sx1 = min(h, y1 + m), min(w, x1 + m)
    crop[
        sy0 - (y0 - m) : sy0 - (y0 - m) + sy1 - sy0, sx0 - (x0 - m) : sx0 - (x0 - m) + sx1 - sx0
    ] = cov[sy0:sy1, sx0:sx1]
    scale = ic.line_height_px / crop.shape[0]
    new_w = max(PATCH, round(crop.shape[1] * scale))
    interp = cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR
    scaled = cv2.resize(crop, (new_w, ic.line_height_px), interpolation=interp)
    scaled = np.clip(scaled, 0.0, 1.0).astype(np.float32)
    new_w = min(new_w, ic.max_width_px)
    out = np.zeros((ic.line_height_px + 2 * ic.pad_rows_px, ic.max_width_px), np.float32)
    out[ic.pad_rows_px : ic.pad_rows_px + ic.line_height_px, :new_w] = scaled[:, :new_w]
    return NormalisedLine(out, -(-new_w // PATCH))


def render_index_lines(
    inst: FontInstance, info: FontInfo, config: Config | None = None
) -> list[tuple[int, NormalisedLine]]:
    """Normalised renders of every index string the font can draw: ``[(string_idx, line)]``."""
    cfg = config or default_config()
    out: list[tuple[int, NormalisedLine]] = []
    params = RenderParams(size_px=cfg.index.index_font_size_px, weight=inst.weight)
    for i, text in enumerate(INDEX_STRINGS[: cfg.index.n_strings]):
        if not info.covers(text):
            continue
        try:
            res = render(text, info, params, cfg)
            out.append((i, normalise_line(res.coverage, cfg)))
        except (RenderError, IndexError_) as exc:
            log.warning("%s: cannot render %r: %s", inst.key, text, exc)
    return out
