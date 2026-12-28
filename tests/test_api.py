"""REST contract tests (M6): the API serves the models of ``typetrace.models`` and nothing else.

A fake engine stands in for the real one (which needs the font index); the slow end-to-end test
in ``test_api_e2e.py`` runs the real engine.
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from typetrace.api.app import create_app
from typetrace.config import default_config
from typetrace.models import (
    AnalyzeRequest,
    AnalyzeResponse,
    BBox,
    Candidate,
    CompareResponse,
    CssResult,
    DetectResponse,
    Evidence,
    OcrChar,
    OcrLine,
    RegionResult,
    RenderParams,
    TraceEvent,
)
from typetrace.output.store import RunStore
from typetrace.pipeline import Fitted

REGION_FIELDS = {
    "region", "verdict", "assumed_dpr", "best", "candidates", "disambiguating_chars", "css",
    "evidence", "timing_ms", "size_css_range", "tracking_em_range", "rendering_profile",
    "warnings", "warning_items", "text", "ocr", "metrics", "size_px", "dpr", "index_families",
    "dpr_guess",
}  # fmt: skip
CANDIDATE_FIELDS = {
    "font_id", "family", "style", "license", "params", "d_score", "rank", "margin_to_next",
    "in_equivalent_set", "group", "canonical_family", "members", "member_font_ids", "member_licenses",
}  # fmt: skip
EVIDENCE_FIELDS = {
    "overlay_png", "heatmap_png", "original_png", "reconstruction_png", "trace_jsonl",
    "per_glyph_error", "glyph_boxes", "crop_origin_px", "crop_size_px", "glyph_error_ok",
    "glyph_error_warn",
}  # fmt: skip


def _png(w: int = 400, h: int = 200, shade: int = 255) -> bytes:
    ok, buf = cv2.imencode(".png", np.full((h, w, 3), shade, np.uint8))
    assert ok
    return buf.tobytes()


def _line(text: str, x0: int, y0: int, x1: int, y1: int) -> OcrLine:
    chars = [OcrChar(char=c, conf=0.4 if c == "x" else 0.95) for c in text]
    return OcrLine(text=text, conf=0.9, chars=chars, bbox_px=BBox(x0=x0, y0=y0, x1=x1, y1=y1))


class FakeEngine:
    """Just enough of ``Engine`` for the API layer; styles are keyed by the image's shade."""

    def __init__(self) -> None:
        self.cfg = default_config()
        self.index = SimpleNamespace(group_of={f"f{i}": "g" for i in range(298)})
        self.lines: dict[int, list[OcrLine]] = {}
        self.ocr = SimpleNamespace(detect_lines=self._detect)
        self.fits = 0

    def _detect(self, rgb: Any) -> list[OcrLine]:
        return self.lines[int(rgb[0, 0, 0])]

    def analyze(self, req: AnalyzeRequest, on_event: Any = None, **_: Any) -> Fitted:
        self.fits += 1
        shade = int(cv2.imread(req.image_path)[0, 0, 0])
        family, weight, size = {255: ("Inter", 600.0, 32.0), 254: ("Manrope", 400.0, 30.0)}[shade]
        out = Path(req.out_dir or ".")
        for name in ("original.png", "reconstruction.png", "overlay.png", "heatmap.png"):
            (out / name).parent.mkdir(parents=True, exist_ok=True)
            (out / name).write_bytes(_png(20, 10))
        if on_event:
            for st in ("preprocess", "ocr", "screen"):
                on_event(TraceEvent(type="stage", stage=st, ms=1.0))  # type: ignore[arg-type]
            on_event(TraceEvent(type="candidate", font_id="Inter.ttf", d=0.12, step=3))
        cand = Candidate(
            font_id=f"{family}.ttf",
            family=family,
            style="Regular",
            license="OFL-1.1",
            params=RenderParams(size_px=size * 2, weight=weight, dpr=2.0),
            d_score=0.05,
            rank=0,
        )
        res = RegionResult(
            region=req.bbox_px or BBox(x0=0, y0=0, x1=1, y1=1),
            verdict="match",
            best=cand,
            candidates=[cand],
            css=[
                CssResult(
                    font_family=family,
                    font_size_px=size,
                    font_weight=weight,
                    letter_spacing_em=0.0,
                    css="x",
                )
            ],
            evidence=Evidence(
                overlay_png=str(out / "overlay.png"),
                heatmap_png=str(out / "heatmap.png"),
                original_png=str(out / "original.png"),
                reconstruction_png=str(out / "reconstruction.png"),
            ),
            text=req.text or "",
        )
        return Fitted(res)


@pytest.fixture
def client(tmp_path: Path) -> tuple[TestClient, FakeEngine]:
    eng = FakeEngine()
    app = create_app(eng, RunStore(tmp_path))  # type: ignore[arg-type]
    return TestClient(app), eng


def test_model_contract_fields() -> None:
    assert set(RegionResult.model_fields) == REGION_FIELDS
    assert set(Candidate.model_fields) == CANDIDATE_FIELDS
    assert set(Evidence.model_fields) == EVIDENCE_FIELDS


def test_openapi_exposes_the_models(client: tuple[TestClient, FakeEngine]) -> None:
    c, _ = client
    spec = c.get("/openapi.json").json()
    schemas = spec["components"]["schemas"]
    for name in ("RegionResult", "DetectResponse", "AnalyzeResponse", "CompareResponse"):
        assert name in schemas
    assert {"/v1/detect", "/v1/analyze", "/v1/compare", "/v1/health"} <= set(spec["paths"])


def test_detect_flags_small_and_non_latin_lines(client: tuple[TestClient, FakeEngine]) -> None:
    c, eng = client
    eng.lines[255] = [_line("Hello", 10, 10, 100, 40), _line("tiny", 10, 60, 40, 66)]
    eng.lines[255].append(_line("Привет", 10, 90, 100, 120))
    r = c.post("/v1/detect", files={"image": ("a.png", _png(), "image/png")})
    assert r.status_code == 200
    d = DetectResponse.model_validate(r.json())
    assert [ln.too_small for ln in d.lines] == [False, True, False]
    assert [ln.script for ln in d.lines] == ["latin", "latin", "other"]
    assert [ln.script_name for ln in d.lines] == ["Latin", "Latin", "Cyrillic"]
    assert d.lines[0].ocr.chars[0].conf == pytest.approx(0.95)
    assert (d.width_px, d.height_px) == (400, 200)


def test_bad_uploads_return_error_ids(client: tuple[TestClient, FakeEngine]) -> None:
    c, _ = client
    r = c.post("/v1/detect", files={"image": ("a.txt", b"not an image", "text/plain")})
    assert r.status_code == 400
    body = r.json()
    assert set(body) == {"error_id", "code", "message"} and body["code"] == "bad_input"
    r = c.post(
        "/v1/analyze",
        json={
            "upload_id": "deadbeefdeadbeef",
            "regions": [{"bbox_px": {"x0": 0, "y0": 0, "x1": 5, "y1": 5}}],
        },
    )
    assert r.status_code == 400 and "error_id" in r.json()


def test_analyze_serves_models_and_evidence(client: tuple[TestClient, FakeEngine]) -> None:
    c, eng = client
    eng.lines[255] = [_line("Hello", 10, 10, 100, 40)]
    det = DetectResponse.model_validate(
        c.post("/v1/detect", files={"image": ("a.png", _png(), "image/png")}).json()
    )
    body = {
        "upload_id": det.upload_id,
        "regions": [{"bbox_px": det.lines[0].bbox_px.model_dump(), "text": "Hello"}],
        "dpr": 2,
    }
    r = c.post("/v1/analyze", json=body)
    assert r.status_code == 200
    resp = AnalyzeResponse.model_validate(r.json())
    ev = resp.regions[0].evidence
    assert ev.original_png and ev.original_png.startswith(f"/v1/evidence/{resp.id}/0/")
    got = c.get(ev.reconstruction_png or "")
    assert got.status_code == 200 and got.content.startswith(b"\x89PNG")
    # same request -> same id and byte-identical JSON
    assert c.post("/v1/analyze", json=body).json() == r.json()
    # stored result is served by id
    assert c.get(f"/v1/analyze/{resp.id}").json() == r.json()
    assert c.get(f"/v1/evidence/{resp.id}/0/../../etc/passwd").status_code in (400, 404)
    assert c.get(f"/v1/evidence/{resp.id}/0/secret.txt").status_code == 400


def test_trace_streams_stage_events_in_order(client: tuple[TestClient, FakeEngine]) -> None:
    c, eng = client
    eng.lines[255] = [_line("Hello", 10, 10, 100, 40)]
    det = DetectResponse.model_validate(
        c.post("/v1/detect", files={"image": ("a.png", _png(), "image/png")}).json()
    )
    body = {
        "upload_id": det.upload_id,
        "regions": [{"bbox_px": det.lines[0].bbox_px.model_dump()}],
    }
    rid = c.post("/v1/analyze?wait=false", json=body).json()["id"]
    events: list[dict[str, Any]] = []
    with c.stream("GET", f"/v1/analyze/{rid}/trace") as s:
        name = ""
        for line in s.iter_lines():
            if line.startswith("event:"):
                name = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                events.append({"event": name, **json.loads(line.split(":", 1)[1])})
    types = [e["type"] for e in events]
    assert types[-1] == "done" and "region" in types and "candidate" in types
    stages = [e["stage"] for e in events if e["type"] == "stage"]
    assert stages == ["preprocess", "ocr", "screen"]
    assert all(e["event"] == e["type"] for e in events)


def test_compare_statuses(client: tuple[TestClient, FakeEngine]) -> None:
    c, eng = client
    eng.lines[255] = [  # design
        _line("Hello", 10, 10, 100, 40),  # same text, different style in the build -> mismatch
        _line("Pricing", 10, 80, 100, 110),  # same text and same style -> match
        _line("Welcome back", 200, 10, 380, 40),  # build says something else there -> content_diff
        _line("Only here", 10, 160, 100, 190),  # nothing in the build -> unpaired
    ]
    eng.lines[254] = [
        _line("Hello", 10, 10, 100, 40),
        _line("Pricing", 10, 80, 100, 110),
        _line("Welcome home", 200, 12, 380, 42),
    ]
    # make "Pricing" identical on both sides by giving the build the design's style
    real = eng.analyze

    def analyze(req: AnalyzeRequest, **kw: Any) -> Fitted:
        f = real(req, **kw)
        if req.bbox_px is not None and req.bbox_px.y0 > 60 and req.bbox_px.y0 < 100:
            same = f.result.css[0].model_copy(
                update={"font_family": "Inter", "font_size_px": 32.0, "font_weight": 600.0}
            )
            best = f.result.best.model_copy(update={"family": "Inter"})  # type: ignore[union-attr]
            f = Fitted(f.result.model_copy(update={"css": [same], "best": best}))
        return f

    eng.analyze = analyze  # type: ignore[method-assign]
    r = c.post(
        "/v1/compare",
        files={
            "design": ("d.png", _png(shade=255), "image/png"),
            "build": ("b.png", _png(shade=254), "image/png"),
        },
    )
    assert r.status_code == 200, r.text
    resp = CompareResponse.model_validate(r.json())
    status = {p.design_text or p.build_text: p.status for p in resp.pairs}
    assert status["Hello"] == "mismatch"
    assert status["Pricing"] == "match"
    assert status["Welcome back"] == "content_diff"
    assert status["Only here"] == "unpaired"
    assert resp.summary == {"match": 1, "mismatch": 1, "content_diff": 1, "unpaired": 1, "fixes": 3}
    props = [f.prop for f in resp.fixes]
    assert props == ["font-family", "font-weight", "font-size"] or set(props) == {
        "font-family",
        "font-weight",
        "font-size",
    }
    assert [f.impact for f in resp.fixes] == sorted((f.impact for f in resp.fixes), reverse=True)
    hello = next(p for p in resp.pairs if p.design_text == "Hello")
    assert hello.design and hello.design.evidence.original_png
    assert hello.design.evidence.original_png.startswith("/v1/evidence/")


def test_lazy_store_creation_does_not_deadlock(tmp_path: Path) -> None:
    """Regression: st() called eng() under a non-reentrant lock, hanging the first /v1/detect."""
    import threading

    eng = FakeEngine()
    object.__setattr__(eng.cfg.api, "data_dir", str(tmp_path / "runs"))
    eng.lines[255] = [_line("Hello", 10, 10, 100, 40)]
    c = TestClient(create_app(eng, None))  # type: ignore[arg-type]
    out: list[int] = []
    t = threading.Thread(
        target=lambda: out.append(
            c.post("/v1/detect", files={"image": ("a.png", _png(), "image/png")}).status_code
        ),
        daemon=True,
    )
    t.start()
    t.join(15)
    assert out == [200]


def test_auto_dpr_is_guessed_from_width_and_reported(
    client: tuple[TestClient, FakeEngine],
) -> None:
    c, eng = client
    eng.lines[255] = [_line("Hello", 10, 10, 200, 90)]
    up = c.post("/v1/detect", files={"image": ("a.png", _png(2880, 400), "image/png")}).json()
    assert up["dpr_guess"]["dpr"] == 2.0 and "2880" in up["dpr_guess"]["reason"]
    body = {"upload_id": up["upload_id"], "regions": [{"bbox_px": up["lines"][0]["bbox_px"]}]}
    r = c.post("/v1/analyze", json=body).json()["regions"][0]
    assert r["dpr_guess"]["dpr"] == 2.0
    codes = [w["code"] for w in r["warning_items"]]
    assert "dpr_guessed" in codes and "dpr_assumed" not in codes
    # an explicit DPR is never overridden
    r1 = c.post("/v1/analyze", json={**body, "dpr": 1}).json()["regions"][0]
    assert r1["dpr_guess"] is None


def test_cancel_stops_a_running_analysis(tmp_path: Path) -> None:
    import threading
    import time

    from typetrace.errors import CancelledError

    started = threading.Event()

    class Slow(FakeEngine):
        def analyze(
            self, req: AnalyzeRequest, on_event: Any = None, cancel: Any = None, **_: Any
        ) -> Fitted:
            started.set()
            for _i in range(200):  # a long fit that polls the flag between candidates
                if cancel is not None and cancel():
                    raise CancelledError("analysis cancelled")
                time.sleep(0.02)
            return super().analyze(req, on_event)

    eng = Slow()
    eng.lines[255] = [_line("Hello", 10, 10, 100, 40)]
    c = TestClient(create_app(eng, RunStore(tmp_path)))  # type: ignore[arg-type]
    up = c.post("/v1/detect", files={"image": ("a.png", _png(), "image/png")}).json()
    body = {"upload_id": up["upload_id"], "regions": [{"bbox_px": up["lines"][0]["bbox_px"]}]}
    rid = c.post("/v1/analyze?wait=false", json=body).json()["id"]
    assert started.wait(5)
    assert c.post(f"/v1/analyze/{rid}/cancel").status_code == 202
    for _i in range(100):
        r = c.get(f"/v1/analyze/{rid}")
        if r.status_code != 202:
            break
        time.sleep(0.05)
    assert r.status_code == 409 and r.json()["code"] == "cancelled"
    assert "event: cancelled" in c.get(f"/v1/analyze/{rid}/trace").text
    assert c.post(f"/v1/analyze/{rid}/cancel").status_code == 409  # already over
    assert c.post("/v1/analyze/nope/cancel").status_code == 404


def test_non_latin_known_text_is_refused_with_a_message(
    client: tuple[TestClient, FakeEngine],
) -> None:
    c, eng = client
    eng.lines[255] = [_line("Hello", 10, 10, 100, 40)]
    det = DetectResponse.model_validate(
        c.post("/v1/detect", files={"image": ("a.png", _png(), "image/png")}).json()
    )
    body = {
        "upload_id": det.upload_id,
        "regions": [{"bbox_px": det.lines[0].bbox_px.model_dump(), "text": "Привет"}],
    }
    r = c.post("/v1/analyze", json=body)
    assert r.status_code == 422
    assert "Cyrillic" in r.text


def test_identical_requests_share_one_job(client: tuple[TestClient, FakeEngine]) -> None:
    """A repeated (or abandoned and retried) request must not queue a second fit behind the first."""
    c, eng = client
    eng.lines[255] = [_line("Hello", 10, 10, 100, 40)]
    det = DetectResponse.model_validate(
        c.post("/v1/detect", files={"image": ("a.png", _png(), "image/png")}).json()
    )
    body = {
        "upload_id": det.upload_id,
        "regions": [{"bbox_px": det.lines[0].bbox_px.model_dump(), "text": "Hello"}],
    }
    a = c.post("/v1/analyze?wait=false", json=body).json()["id"]
    b = c.post("/v1/analyze?wait=false", json=body).json()["id"]
    assert a == b
    assert c.post("/v1/analyze", json=body).status_code == 200
    assert eng.fits == 1
