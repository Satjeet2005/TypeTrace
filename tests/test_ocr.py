"""OCR adapter contract. Fast tests mock Tesseract; one slow test runs the real binary."""

from __future__ import annotations

import shutil
from pathlib import Path

import numpy as np
import pytesseract
import pytest

from typetrace.config import default_config
from typetrace.errors import OcrError
from typetrace.fonts import load_font_info
from typetrace.models import OcrChar, OcrLine, RenderParams
from typetrace.render import render
from typetrace.text import OcrBackend, TesseractOcr, read_line
from typetrace.text.ocr import _hypotheses, _parse_hocr

HOCR = """<?xml version="1.0" encoding="UTF-8"?>
<html xmlns="http://www.w3.org/1999/xhtml"><body><div class='ocr_page'>
 <span class='ocr_line' id='line_1_1' title="bbox 36 36 156 84; baseline 0 0">
  <span class='ocrx_word' id='word_1_1' title='bbox 36 36 156 84; x_wconf 93'>
   <span class='ocrx_cinfo' title='x_bboxes 36 36 76 84; x_conf 98.0'>5</span>
    <span class='ocrx_cinfo' id='lstm_choices_1_1_1'>
     <span class='ocrx_cinfo' id='c1' title='x_confs 90.0'>5</span>
     <span class='ocrx_cinfo' id='c2' title='x_confs 60.0'>9</span>
     <span class='ocrx_cinfo' id='c3' title='x_confs 20.0'>S</span>
    </span>
   <span class='ocrx_cinfo' title='x_bboxes 80 36 120 84; x_conf 50.0'>3</span>
    <span class='ocrx_cinfo' id='lstm_choices_1_1_2'>
     <span class='ocrx_cinfo' id='c4' title='x_confs 55.0'>3</span>
     <span class='ocrx_cinfo' id='c5' title='x_confs 50.0'>8</span>
    </span>
  </span>
 </span>
 <span class='ocr_line' id='line_1_2' title="bbox 36 100 300 150">
  <span class='ocrx_word' id='word_1_2' title='bbox 36 100 100 150; x_wconf 90'>
   <span class='ocrx_cinfo' title='x_bboxes 36 100 60 150; x_conf 90.0'>H</span>
   <span class='ocrx_cinfo' title='x_bboxes 62 100 90 150; x_conf 80.0'>i</span>
  </span>
  <span class='ocrx_word' id='word_1_3' title='bbox 120 100 200 150; x_wconf 70'>
   <span class='ocrx_cinfo' title='x_bboxes 120 100 150 150; x_conf 70.0'>y</span>
   <span class='ocrx_cinfo' title='x_bboxes 152 100 180 150; x_conf 70.0'>o</span>
   <span class='ocrx_cinfo' title='x_bboxes 182 100 200 150; x_conf 70.0'>u</span>
   <span class='ocrx_cinfo' title='x_bboxes 202 100 230 150; x_conf 70.0'>!</span>
  </span>
 </span>
</div></body></html>"""


class FakeBackend:
    """Minimal conforming backend (contract check)."""

    name = "fake"

    def recognize_line(self, cov: np.ndarray) -> OcrLine:
        return OcrLine(text="fake", conf=0.5, chars=[OcrChar(char="f", conf=0.5)])

    def detect_lines(self, rgb: np.ndarray) -> list[OcrLine]:
        return [self.recognize_line(rgb[..., 0].astype(np.float32))]


def test_backend_protocol_and_user_override() -> None:
    backend: OcrBackend = FakeBackend()
    cov = np.zeros((10, 10), np.float32)
    assert read_line(cov, backend).text == "fake"
    user = read_line(cov, backend, text="Hello World")
    assert user.source == "user" and user.text == "Hello World" and user.conf == 1.0
    assert "".join(c.char for c in user.chars) == "HelloWorld"  # whitespace has no glyph
    assert all(c.conf == 1.0 for c in user.chars)


def test_user_text_never_calls_ocr() -> None:
    class Boom(FakeBackend):
        def recognize_line(self, cov: np.ndarray) -> OcrLine:
            raise AssertionError("OCR must not run when text is supplied")

    assert read_line(np.zeros((4, 4), np.float32), Boom(), text="x").source == "user"


def test_parse_hocr_lines_chars_confidence_boxes() -> None:
    lines = _parse_hocr(HOCR, default_config(), scale=2.0, pad=16)
    assert [ln.text for ln in lines] == ["53", "Hi you!"]
    short, longer = lines
    assert [c.char for c in short.chars] == ["5", "3"]
    assert short.chars[0].conf == pytest.approx(0.98)
    # (x - pad) / scale maps back to the original image
    assert short.chars[0].x0 == pytest.approx((36 - 16) / 2.0)
    assert short.bbox_px is not None and short.bbox_px.x0 == 10
    assert short.chars[0].alternatives[0] == ("5", pytest.approx(0.9))
    assert longer.conf == pytest.approx(np.mean([0.9, 0.8, 0.7, 0.7, 0.7, 0.7]))


def test_top3_hypotheses_only_for_short_strings() -> None:
    short, longer = _parse_hocr(HOCR, default_config(), 1.0, 0.0)
    assert len(short.hypotheses) == 3
    scores = [h[1] for h in short.hypotheses]
    assert scores == sorted(scores, reverse=True)
    assert short.hypotheses[0][0] == "53"
    assert {h[0] for h in short.hypotheses} <= {"53", "58", "93", "98", "S3", "S8"}
    assert longer.hypotheses == [(longer.text, pytest.approx(longer.conf))]  # > 3 chars: just one


def test_hypotheses_helper() -> None:
    chars = [
        OcrChar(char="A", conf=0.9, alternatives=[("A", 0.9), ("4", 0.5)]),
        OcrChar(char="b", conf=0.9),
    ]
    out = _hypotheses(chars, 3)
    assert out[0][0] == "Ab" and ("4b", pytest.approx(0.45)) in out


def test_tesseract_adapter_with_mocked_binary(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    def fake_hocr(self: TesseractOcr, gray: np.ndarray, psm: int) -> str:
        calls.append(f"psm{psm}:{gray.shape}")
        return HOCR

    monkeypatch.setattr(TesseractOcr, "_hocr", fake_hocr)
    ocr = TesseractOcr()
    cov = np.zeros((20, 100), np.float32)
    cov[4:16, 10:90] = 1.0
    line = ocr.recognize_line(cov)
    assert line.text == "53 Hi you!"  # multi-line output is joined
    assert calls[0].startswith("psm7")  # single-line page segmentation
    page = ocr.detect_lines(np.full((60, 200, 3), 255, np.uint8))
    assert [ln.text for ln in page] == ["53", "Hi you!"]
    assert calls[1].startswith("psm11")  # sparse text for full screenshots


def test_prepare_rescales_for_ocr_only_and_pads() -> None:
    ocr = TesseractOcr()
    small = np.zeros((14, 60), np.float32)
    small[2:12, 5:55] = 1.0
    gray, scale, pad = ocr.prepare(small)
    assert scale > 1.0 and pad == default_config().ocr.pad_px
    assert gray.dtype == np.uint8 and gray.shape[0] > small.shape[0]
    assert gray[0, 0] == 255 and gray.min() < 50  # white border, dark ink
    assert small.max() == 1.0  # input untouched


def test_missing_binary_raises_ocr_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*a: object, **k: object) -> bytes:
        raise pytesseract.TesseractNotFoundError()

    monkeypatch.setattr(pytesseract, "image_to_pdf_or_hocr", boom)
    with pytest.raises(OcrError, match="not found"):
        TesseractOcr().recognize_line(np.ones((10, 10), np.float32))


def test_empty_output_gives_empty_line(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        TesseractOcr, "_hocr", lambda self, g, p: "<html xmlns='http://www.w3.org/1999/xhtml'/>"
    )
    line = TesseractOcr().recognize_line(np.ones((10, 10), np.float32))
    assert line.text == "" and line.conf == 0.0


@pytest.mark.slow
@pytest.mark.skipif(shutil.which("tesseract") is None, reason="tesseract binary not installed")
def test_real_tesseract_reads_rendered_text(font_dir: Path) -> None:
    font = load_font_info(font_dir / "Inter-Variable.ttf")
    ocr = TesseractOcr()
    for text in ("Get started", "Total: $1,249.00", "OK"):
        cov = render(text, font, RenderParams(size_px=28, weight=500)).coverage
        line = ocr.recognize_line(cov)
        assert line.text == text, (text, line.text)
        assert line.conf > 0.8 and len(line.chars) == len(text.replace(" ", ""))
    assert (
        ocr.recognize_line(render("OK", font, RenderParams(size_px=28)).coverage).hypotheses[0][0]
        == "OK"
    )
