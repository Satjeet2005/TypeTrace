"""A static bold file is reported with its weight (OS/2 class) and CSS font-weight 700 (slow)."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
BOLD = ROOT / "data" / "fonts" / "lato" / "Lato-Bold.ttf"

pytestmark = [
    pytest.mark.slow,
    pytest.mark.skipif(
        not (ROOT / "data" / "index" / "meta.sqlite").exists() or not BOLD.exists(),
        reason="needs data/index and data/fonts",
    ),
]


def test_static_bold_reports_weight_and_css(tmp_path: Path) -> None:
    from typetrace.fonts import load_font_info
    from typetrace.models import AnalyzeRequest, RenderParams
    from typetrace.pipeline import Engine
    from typetrace.render import render

    font = load_font_info(BOLD)
    cov = render("Reset your password", font, RenderParams(size_px=60, dpr=2.0)).coverage
    img = np.full((cov.shape[0] + 30, cov.shape[1] + 30), 250.0, np.float32)
    img[15:-15, 15:-15] = 250 - 230 * cov
    path = tmp_path / "bold.png"
    cv2.imwrite(str(path), np.clip(np.round(img), 0, 255).astype(np.uint8))
    engine = Engine(workers=0)
    try:
        res = engine.analyze(AnalyzeRequest(image_path=str(path), dpr=2.0)).result
    finally:
        engine.close()
    assert res.best is not None and res.best.family == "Lato"
    assert res.best.params.weight is not None
    assert res.css[0].font_weight in (600.0, 700.0, 800.0)  # not the old constant 400
    assert f"font-weight: {res.css[0].font_weight:g};" in res.css[0].css
