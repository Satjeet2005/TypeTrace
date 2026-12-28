"""End to end with the real engine (needs the font index in ``data/index``): slow."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from typetrace.models import AnalyzeResponse, DetectResponse

ROOT = Path(__file__).resolve().parents[1]
SHOT = ROOT / "ui" / "fixtures" / "hero" / "screenshot.png"

pytestmark = [
    pytest.mark.slow,
    pytest.mark.skipif(
        not (ROOT / "data" / "index" / "meta.sqlite").exists() or not SHOT.exists(),
        reason="needs data/index and the UI fixtures",
    ),
]


def test_detect_then_analyze_the_hero_fixture(tmp_path: Path) -> None:
    from typetrace.api.app import create_app
    from typetrace.output.store import RunStore
    from typetrace.pipeline import Engine

    engine = Engine(workers=0)
    try:
        c = TestClient(create_app(engine, RunStore(tmp_path)))
        det = DetectResponse.model_validate(
            c.post(
                "/v1/detect", files={"image": ("hero.png", SHOT.read_bytes(), "image/png")}
            ).json()
        )
        assert det.lines and det.lines[0].ocr.text.startswith("Ideas into")
        body = {
            "upload_id": det.upload_id,
            "regions": [{"bbox_px": det.lines[0].bbox_px.model_dump()}],
            "dpr": 2,
        }
        resp = AnalyzeResponse.model_validate(c.post("/v1/analyze", json=body).json())
        r = resp.regions[0]
        assert r.best is not None and r.best.family == "Inter"
        assert r.metrics is not None and r.ocr is not None and r.evidence.glyph_boxes
        assert r.evidence.original_png and c.get(r.evidence.original_png).status_code == 200
        assert abs((r.css[0].font_size_px) - 64) <= 1
    finally:
        engine.close()
