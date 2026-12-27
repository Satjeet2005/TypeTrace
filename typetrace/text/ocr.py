"""OCR adapter interface and the Tesseract backend (M2 default).

The OCR-only copy of the image may be rescaled for the recogniser's benefit; it never feeds
measurement or the fit. User-supplied text always overrides OCR.
"""

from __future__ import annotations

import itertools
import os
import re
import xml.etree.ElementTree as ET
from typing import Any, Protocol

import cv2
import numpy as np
import pytesseract as _pytesseract
from numpy.typing import NDArray

from typetrace.config import Config, default_config
from typetrace.errors import OcrError
from typetrace.models import BBox, OcrChar, OcrLine

pytesseract: Any = _pytesseract  # untyped wrapper

Cov = NDArray[np.float32]
RGB = NDArray[np.uint8]

_TITLE_BBOX = re.compile(r"(?:x_)?bbox(?:es)?\s+(-?\d+)\s+(-?\d+)\s+(-?\d+)\s+(-?\d+)")
_TITLE_CONF = re.compile(r"x_conf\s+([\d.]+)")


class OcrBackend(Protocol):
    """Contract every OCR backend implements."""

    name: str

    def recognize_line(self, cov: Cov) -> OcrLine:
        """Read one line from a coverage map ``(H, W) float32`` in [0, 1] (1 = ink)."""

    def detect_lines(self, rgb: RGB) -> list[OcrLine]:
        """Find and read all text lines of a full screenshot ``(H, W, 3) uint8``."""


def _hypotheses(chars: list[OcrChar], n: int) -> list[tuple[str, float]]:
    """Top-``n`` strings from per-character alternatives (product of confidences)."""
    options = []
    for c in chars:
        alts = list(c.alternatives) or [(c.char, c.conf)]
        options.append(sorted(alts, key=lambda a: -a[1])[:3])
    scored: dict[str, float] = {}
    for combo in itertools.product(*options):
        txt = "".join(a[0] for a in combo)
        score = float(np.prod([max(a[1], 1e-3) for a in combo]))
        scored[txt] = max(score, scored.get(txt, 0.0))
    ranked = sorted(scored.items(), key=lambda kv: (-kv[1], kv[0]))[:n]
    return [(t, round(sc, 6)) for t, sc in ranked]


def _parse_hocr(hocr: str, cfg: Config, scale: float, pad: float) -> list[OcrLine]:
    """hOCR (with ``hocr_char_boxes``) -> lines. Boxes are mapped back by ``scale``/``pad``."""
    root = ET.fromstring(hocr)
    lines: list[OcrLine] = []

    def local(tag: str) -> str:
        return tag.rsplit("}", 1)[-1]

    def box(title: str) -> tuple[float, float, float, float]:
        m = _TITLE_BBOX.search(title)
        if not m:
            return 0.0, 0.0, 0.0, 0.0
        x0, y0, x1, y1 = (float(v) for v in m.groups())
        return (x0 - pad) / scale, (y0 - pad) / scale, (x1 - pad) / scale, (y1 - pad) / scale

    for line in root.iter():
        if local(line.tag) != "span" or line.get("class") != "ocr_line":
            continue
        chars: list[OcrChar] = []
        text_parts: list[str] = []
        for word in line.iter():
            if local(word.tag) != "span" or word.get("class") != "ocrx_word":
                continue
            if text_parts:
                text_parts.append(" ")
            for cinfo in word:
                if local(cinfo.tag) != "span" or cinfo.get("class") != "ocrx_cinfo":
                    continue
                title = cinfo.get("title", "")
                if "x_bboxes" not in title:
                    continue
                ch = (cinfo.text or "").strip()
                if not ch:
                    continue
                conf_m = _TITLE_CONF.search(title)
                conf = min(max(float(conf_m.group(1)) / 100.0 if conf_m else 0.0, 0.0), 1.0)
                x0, y0, x1, y1 = box(title)
                alts: list[tuple[str, float]] = []
                nxt = None
                for sib in word:  # lstm_choices block follows its character
                    if sib is cinfo:
                        nxt = True
                        continue
                    if nxt and sib.get("id", "").startswith("lstm_choices"):
                        for choice in sib:
                            c_title = choice.get("title", "")
                            m = re.search(r"x_confs\s+([\d.]+)", c_title)
                            if m and (choice.text or "").strip():
                                alts.append(((choice.text or "").strip(), float(m.group(1)) / 100))
                        break
                    if (
                        nxt
                        and sib.get("class") == "ocrx_cinfo"
                        and "x_bboxes" in sib.get("title", "")
                    ):
                        break
                chars.append(
                    OcrChar(char=ch, conf=conf, x0=x0, y0=y0, x1=x1, y1=y1, alternatives=alts)
                )
                text_parts.append(ch)
        text = "".join(text_parts).strip()
        if not text:
            continue
        lx0, ly0, lx1, ly1 = box(line.get("title", ""))
        conf = float(np.mean([c.conf for c in chars])) if chars else 0.0
        hyps = (
            _hypotheses(chars, cfg.ocr.n_hypotheses)
            if 0 < len(chars) <= cfg.ocr.max_hypothesis_chars
            else [(text, conf)]
        )
        lines.append(
            OcrLine(
                text=text,
                conf=conf,
                chars=chars,
                bbox_px=BBox(x0=round(lx0), y0=round(ly0), x1=round(lx1), y1=round(ly1)),
                hypotheses=hyps,
            )
        )
    return lines


class TesseractOcr:
    """Tesseract via ``pytesseract``: psm 7 for line crops, psm 11 (or 6) for screenshots."""

    name = "tesseract"

    def __init__(self, config: Config | None = None) -> None:
        self.cfg = config or default_config()
        cmd = os.environ.get("TESSERACT_CMD")
        if cmd:
            pytesseract.pytesseract.tesseract_cmd = cmd

    def _hocr(self, gray: NDArray[np.uint8], psm: int) -> str:
        flags = (
            f"--psm {psm} -c hocr_char_boxes=1 -c lstm_choice_mode=2 -c lstm_choice_iterations=5"
        )
        try:
            raw = pytesseract.image_to_pdf_or_hocr(gray, extension="hocr", config=flags)
        except pytesseract.TesseractNotFoundError as exc:
            raise OcrError("tesseract binary not found (install it or set TESSERACT_CMD)") from exc
        except pytesseract.TesseractError as exc:
            raise OcrError(f"tesseract failed: {exc}") from exc
        return raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else str(raw)

    def prepare(self, cov: Cov) -> tuple[NDArray[np.uint8], float, int]:
        """OCR-only copy: black-on-white uint8, rescaled toward the target ink height and
        padded. Returns ``(image, scale, pad_px)``."""
        oc = self.cfg.ocr
        ys = np.nonzero((cov > 0.3).any(axis=1))[0]
        ink_h = float(ys.max() - ys.min() + 1) if ys.size else float(cov.shape[0])
        scale = float(np.clip(oc.target_line_height_px / max(ink_h, 1.0), 1 / 8, oc.max_upscale))
        gray: NDArray[np.uint8] = np.round((1.0 - cov) * 255.0).astype(np.uint8)
        if abs(scale - 1.0) > 0.02:
            interp = cv2.INTER_CUBIC if scale > 1 else cv2.INTER_AREA
            gray = np.asarray(
                cv2.resize(gray, None, fx=scale, fy=scale, interpolation=interp), np.uint8
            )
        gray = np.asarray(
            cv2.copyMakeBorder(
                gray, oc.pad_px, oc.pad_px, oc.pad_px, oc.pad_px, cv2.BORDER_CONSTANT, value=255
            ),
            np.uint8,
        )
        return gray, scale, oc.pad_px

    def recognize_line(self, cov: Cov) -> OcrLine:
        gray, scale, pad = self.prepare(cov)
        lines = _parse_hocr(self._hocr(gray, self.cfg.ocr.psm_line), self.cfg, scale, pad)
        if not lines:
            return OcrLine(text="", conf=0.0)
        if len(lines) == 1:
            return lines[0]
        text = " ".join(line.text for line in lines)
        chars = [c for line in lines for c in line.chars]
        return OcrLine(
            text=text,
            conf=float(np.mean([c.conf for c in chars])) if chars else 0.0,
            chars=chars,
            hypotheses=[(text, 1.0)],
        )

    def detect_lines(self, rgb: RGB) -> list[OcrLine]:
        gray = np.asarray(cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY), dtype=np.uint8)
        if float(np.mean(gray)) < 127:  # light-on-dark: invert for the recogniser
            gray = np.asarray(255 - gray, dtype=np.uint8)
        return _parse_hocr(self._hocr(gray, self.cfg.ocr.psm_page), self.cfg, 1.0, 0.0)


def read_line(cov: Cov, backend: OcrBackend, text: str | None = None) -> OcrLine:
    """User-supplied ``text`` overrides OCR (confidence 1, ``source="user"``)."""
    if text is not None:
        chars = [OcrChar(char=c, conf=1.0) for c in text if not c.isspace()]
        return OcrLine(text=text, conf=1.0, chars=chars, hypotheses=[(text, 1.0)], source="user")
    return backend.recognize_line(cov)
