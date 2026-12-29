"""Glyph crops of a coverage map for the glyph channel.

Boxes come from the OCR adapter's per-character boxes, snapped to ink column runs: Tesseract's
LSTM boxes are loose, so when the number of ink runs equals the number of OCR characters the runs
are used (labels from OCR, reading order); otherwise OCR boxes are snapped to the run that holds
their centre. With no OCR boxes (user-supplied text, OCR failure) the runs are used, labelled with
the text only when the counts agree and with ``""`` (unknown character) otherwise.
"""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray

from typetrace.index.glyph_render import INK_T, SIDE, normalize_glyph
from typetrace.models import OcrLine

Cov = NDArray[np.float32]
Box = tuple[int, int, int, int]  # x0, y0, x1, y1 (px, x1/y1 exclusive)


def ink_runs(cov: Cov) -> list[Box]:
    """Column runs of ink in ``cov`` ``(H, W) float32``: one box per connected run of columns."""
    m = cov > INK_T
    cols = m.any(axis=0)
    boxes: list[Box] = []
    x, w = 0, len(cols)
    while x < w:
        if cols[x]:
            x0 = x
            while x < w and cols[x]:
                x += 1
            ys = np.nonzero(m[:, x0:x].any(axis=1))[0]
            boxes.append((x0, int(ys[0]), x, int(ys[-1]) + 1))
        x += 1
    return boxes


def _ocr_boxes(cov: Cov, line: OcrLine) -> list[tuple[str, int, int, int, int]]:
    out: list[tuple[str, int, int, int, int]] = []
    h, w = cov.shape
    for c in line.chars:
        if not c.char or c.x1 <= c.x0 or c.y1 <= c.y0:  # user text carries no boxes (all 0)
            continue
        a, b = max(int(np.floor(c.x0)) - 1, 0), max(int(np.floor(c.y0)) - 1, 0)
        e, d = min(int(np.ceil(c.x1)) + 1, w), min(int(np.ceil(c.y1)) + 1, h)
        if e - a >= 1 and d - b >= 1:
            out.append((c.char[0], a, b, e, d))
    return out


def glyph_crops(cov: Cov, line: OcrLine) -> tuple[NDArray[np.uint8], list[str]]:
    """Normalised glyph crops ``(n, 48, 48) uint8`` of the line and their characters.

    ``""`` marks a character that could not be assigned (the scorer then matches the crop against
    the prototypes of every character).
    """
    runs = ink_runs(cov)
    tb = _ocr_boxes(cov, line)
    boxes: list[tuple[str, Box]] = []
    if tb and len(runs) == len(tb):
        boxes = [(t[0], r) for t, r in zip(tb, runs, strict=True)]
    elif tb:
        for r in runs:
            mem = [t for t in tb if r[0] <= (t[1] + t[3]) / 2 < r[2]]
            if len(mem) == 1:
                boxes.append((mem[0][0], r))
            else:  # touching glyphs: OCR boxes clipped to the run
                for t in mem:
                    a, e = max(t[1], r[0]), min(t[3], r[2])
                    if e - a >= 1:
                        boxes.append((t[0], (a, r[1], e, r[3])))
    else:
        text = [c for c in line.text if not c.isspace()]
        labels = text if len(text) == len(runs) else [""] * len(runs)
        boxes = list(zip(labels, runs, strict=True))
    crops: list[NDArray[np.uint8]] = []
    chars: list[str] = []
    for ch, (a, b, e, d) in boxes:
        g = normalize_glyph(cov[b:d, a:e])
        if g is not None:
            crops.append(g)
            chars.append(ch)
    arr = np.stack(crops) if crops else np.zeros((0, SIDE, SIDE), np.uint8)
    return arr, chars
