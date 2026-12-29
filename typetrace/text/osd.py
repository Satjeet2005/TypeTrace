"""Script detection for one text line with Tesseract OSD (orientation and script detection).

OSD only classifies the script, it does not read. A single line is too little text for it, so the
crop is stacked ``cfg.ocr.osd_tiles`` times. Short Latin lines are sometimes labelled Cyrillic or
Greek at low confidence, so those two need a higher confidence (see ``scripts/experiments/``).
"""

from __future__ import annotations

import cv2
import numpy as np
from numpy.typing import NDArray

from typetrace.config import Config
from typetrace.text.ocr import pytesseract

# OSD script label -> display name, for the scripts this engine reports as unsupported.
_ACCEPTED = {
    "Cyrillic": "Cyrillic",
    "Greek": "Greek",
    "Arabic": "Arabic",
    "Hebrew": "Hebrew",
    "Japanese": "Japanese",
    "Katakana": "Japanese",
    "Hiragana": "Japanese",
    "Hangul": "Korean",
    "Han": "CJK ideographs",
    "HanS": "CJK ideographs",
    "HanT": "CJK ideographs",
    "Thai": "Thai",
}
_CONFUSABLE = {"Cyrillic", "Greek", "Han", "HanS", "HanT"}


def stack_line(gray: NDArray[np.uint8], tiles: int) -> NDArray[np.uint8]:
    """``(H, W) uint8`` dark-on-light line crop repeated ``tiles`` times (white gaps and border)."""
    h, w = gray.shape
    gap = np.full((h // 2 + 4, w), 255, dtype=np.uint8)
    col = np.vstack([np.vstack([gray, gap])] * tiles)
    out = np.full((col.shape[0] + 80, w + 80), 255, dtype=np.uint8)
    out[40:-40, 40:-40] = col
    return out


def osd_script(gray: NDArray[np.uint8], cfg: Config) -> str | None:
    """Display name of an unsupported script OSD sees in the line, else ``None`` (Latin or unsure).

    ``gray``: ``(H, W) uint8`` crop, dark ink on light background.
    """
    if gray.size == 0 or gray.shape[0] < 6 or gray.shape[1] < 6:
        return None
    if gray.shape[0] != cfg.ocr.osd_line_height_px:  # OSD is poor on small type: rescale (OSD only)
        f = cfg.ocr.osd_line_height_px / gray.shape[0]
        gray = np.asarray(
            cv2.resize(gray, None, fx=f, fy=f, interpolation=cv2.INTER_CUBIC), np.uint8
        )
    try:
        res = pytesseract.image_to_osd(
            stack_line(gray, cfg.ocr.osd_tiles),
            config="--psm 0",
            output_type=pytesseract.Output.DICT,
        )
    except pytesseract.TesseractError:  # "Too few characters": nothing to classify
        return None
    label = str(res.get("script", ""))
    conf = float(res.get("script_conf", 0.0))
    if label not in _ACCEPTED:
        return None
    floor = cfg.ocr.osd_min_conf_confusable if label in _CONFUSABLE else cfg.ocr.osd_min_conf
    return _ACCEPTED[label] if conf >= floor else None
