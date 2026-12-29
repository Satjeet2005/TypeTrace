"""Generate the UI fixtures: Chromium screenshots of sample pages + real ``typetrace`` results.

For every page: ``ui/fixtures/<name>/screenshot.png``, ``detect.json`` (OCR lines with per-char
confidence) and ``region-NN/{result.json, original.png, reconstruction.png, overlay.png,
heatmap.png, trace.jsonl}`` from the engine. Nothing here is hand-written data: the engine
produces every number. Usage: ``uv run --no-sync python scripts/make_ui_fixtures.py [name ...]``.
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

import numpy as np
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
FONTS = ROOT / "data" / "fonts"
OUT = ROOT / "ui" / "fixtures"


def face(name: str, slug: str, file: str, weights: str = "100 900") -> str:
    url = (FONTS / slug / file).as_uri()
    return f'@font-face {{ font-family:"{name}"; src:url("{url}"); font-weight:{weights}; }}'


PAGES: dict[str, dict[str, object]] = {
    "hero": {  # the landing page phrase
        "dpr": 2,
        "size": (720, 150),
        "css": face("Inter", "inter", "Inter[opsz,wght].ttf"),
        "body": '<h1 style="font:600 64px/1 Inter;letter-spacing:-0.03em;margin:34px 40px">'
        "Ideas into reality.</h1>",
        "dpr_known": True,
    },
    "saas-hero": {
        "dpr": 2,
        "size": (1100, 520),
        "css": face("Inter", "inter", "Inter[opsz,wght].ttf"),
        "body": """<div style="padding:56px 64px;font-family:Inter">
<div style="font:500 14px Inter;letter-spacing:0.02em;color:#555">Now with team workspaces</div>
<h1 style="font:700 56px/1.08 Inter;letter-spacing:-0.03em;margin:16px 0 18px;width:900px">
Ship software your customers trust</h1>
<p style="font:400 20px/1.5 Inter;color:#444;width:640px;margin:0 0 28px">
Plan, build and release from one place, with every change reviewed.</p>
<span style="display:inline-block;background:#111;color:#fff;font:600 16px Inter;
padding:14px 22px;border-radius:8px">Start free trial</span>
<span style="font:500 16px Inter;margin-left:22px;color:#111">Talk to sales</span></div>""",
        "dpr_known": True,
    },
    "button-row": {
        "dpr": 2,
        "size": (760, 150),
        "css": face("Manrope", "manrope", "Manrope[wght].ttf", "200 800"),
        "body": """<div style="padding:44px 40px;font-family:Manrope;display:flex;gap:18px">
<span style="background:#0b5fff;color:#fff;font:700 15px Manrope;padding:13px 20px;border-radius:6px">
Get started</span>
<span style="border:1px solid #999;font:600 15px Manrope;padding:13px 20px;border-radius:6px">
Learn more</span>
<span style="font:500 15px Manrope;padding:13px 8px;color:#333">Sign in</span></div>""",
        "dpr_known": False,  # the UI shows the 'DPR assumed' state for this one
    },
    "mobile-nav": {
        "dpr": 3,
        "size": (390, 220),
        "css": face("DM Sans", "dmsans", "DMSans[opsz,wght].ttf", "100 1000"),
        "body": """<div style="width:390px;font-family:'DM Sans';padding:30px 24px;box-sizing:border-box">
<div style="font:700 28px 'DM Sans';letter-spacing:-0.02em;margin-bottom:22px">Messages</div>
<div style="display:flex;justify-content:space-between;font:500 13px 'DM Sans';color:#444">
<span>Inbox</span><span>Sent</span><span>Drafts</span><span>Archive</span></div></div>""",
        "dpr_known": True,
    },
    "pricing-table": {
        "dpr": 2,
        "size": (980, 460),
        "css": face("Plex", "ibmplexsans", "IBMPlexSans[wdth,wght].ttf", "100 700"),
        "body": """<div style="font-family:Plex;display:flex;gap:56px;padding:40px 56px">
<div><div style="font:600 18px Plex">Starter</div>
<div style="font:600 48px Plex;margin:10px 0 4px">$12</div>
<div style="font:400 14px Plex;color:#555">per user each month</div>
<div style="font:400 15px/2 Plex;margin-top:18px">5 projects<br>Community support<br>Basic analytics</div></div>
<div><div style="font:600 18px Plex">Team</div>
<div style="font:600 48px Plex;margin:10px 0 4px">$29</div>
<div style="font:400 14px Plex;color:#555">per user each month</div>
<div style="font:400 15px/2 Plex;margin-top:18px">Unlimited projects<br>Priority support<br>Advanced analytics</div></div>
</div>""",
        "dpr_known": True,
    },
    # --- states the UI must show (real engine output for each) ---
    "state-equivalent": {  # Anek Latin shares its Latin outlines with Anek Tamil (one M3 group)
        "dpr": 2,
        "size": (640, 130),
        "css": face("NS", "aneklatin", "AnekLatin[wdth,wght].ttf", "100 800"),
        "body": '<div style="font:400 36px/1 NS;margin:38px 36px">Quarterly report</div>',
        "dpr_known": True,
    },
    "state-approximate": {  # the hero line, heavily compressed and downscaled
        "dpr": 2,
        "size": (720, 150),
        "css": face("Inter", "inter", "Inter[opsz,wght].ttf"),
        "body": '<h1 style="font:600 64px/1 Inter;letter-spacing:-0.03em;margin:34px 40px">'
        "Ideas into reality.</h1>",
        "dpr_known": False,
        "degrade": (18, 0.55),
    },
    "state-unknown": {  # Courgette is a held-out family: not in the index
        "dpr": 2,
        "size": (640, 140),
        "css": face("Cg", "courgette", "Courgette-Regular.ttf", "400"),
        "body": '<div style="font:400 44px/1 Cg;margin:40px 36px">Welcome back, Sam</div>',
        "dpr_known": True,
    },
    "state-hinted": {  # Linux-style full hinting at 1x: integer advances
        "dpr": 1,
        "size": (520, 90),
        "css": face("Inter", "inter", "Inter[opsz,wght].ttf"),
        "body": '<div style="font:400 17px/1 Inter;margin:30px 24px">Account settings and billing</div>',
        "dpr_known": True,
        "hinting": "full",
    },
    "fresh-roboto": {  # a 1440 css px wide page at 2x: the DPR is guessed from the image width
        "dpr": 2,
        "size": (1440, 160),
        "css": face("Roboto V", "roboto", "Roboto[wdth,wght].ttf"),
        "body": "<h1 style=\"font:700 44px/1.1 'Roboto V';letter-spacing:-0.5px;margin:48px 56px\">"
        "Ship faster with fewer surprises</h1>",
        "dpr_known": False,
    },
    "state-short-jpeg": {  # a short, small, JPEG-compressed word: size and spacing cannot be measured
        "dpr": 1,
        "size": (400, 70),
        "css": face("Manrope", "manrope", "Manrope[wght].ttf", "200 800"),
        "body": '<div style="font:600 11px/1 Manrope;margin:26px 24px">Edit</div>',
        "dpr_known": True,
        "degrade": (22, 1.0),
    },
    "state-small": {  # very small, thin text
        "dpr": 1,
        "size": (460, 80),
        "css": face("Inter", "inter", "Inter[opsz,wght].ttf"),
        "body": '<div style="font:200 11px/1 Inter;margin:30px 24px">Last synced 4 minutes ago</div>',
        "dpr_known": False,
    },
}


def screenshot(name: str, spec: dict[str, object], dest: Path) -> None:
    w, h = spec["size"]  # type: ignore[misc]
    html = (
        "<!doctype html><meta charset=utf-8><style>"
        f"{spec['css']} html,body{{margin:0;background:#fff;color:#111}}</style>{spec['body']}"
    )
    with tempfile.TemporaryDirectory() as td:
        page_file = Path(td) / "p.html"
        page_file.write_text(html)
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                args=[f"--font-render-hinting={spec.get('hinting', 'none')}"]
            )
            page = browser.new_page(
                viewport={"width": w, "height": h},
                device_scale_factor=int(spec["dpr"]),  # type: ignore[call-overload]
            )
            page.goto(page_file.as_uri())
            page.evaluate("document.fonts.ready")
            page.wait_for_timeout(300)
            page.screenshot(path=str(dest))
            browser.close()
    deg = spec.get("degrade")
    if deg:  # JPEG + downscale, as in the Synth degradations
        import cv2

        q, f = deg  # type: ignore[misc]
        img = cv2.imread(str(dest))
        img = cv2.resize(img, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
        _ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, q])
        dest.with_suffix(".jpg").write_bytes(buf.tobytes())
        dest.unlink()


def main(names: list[str]) -> None:
    from typetrace.api.service import _with_guess
    from typetrace.ingest import load_image
    from typetrace.models import AnalyzeRequest, BBox
    from typetrace.pipeline import Engine
    from typetrace.text import TesseractOcr
    from typetrace.text.dpr import guess_dpr
    from typetrace.text.script import is_latin_text

    ocr = TesseractOcr()
    engine = Engine(workers=0)
    try:
        for name in names or list(PAGES):
            spec = PAGES[name]
            d = OUT / name
            d.mkdir(parents=True, exist_ok=True)
            for old in d.glob("screenshot.*"):
                old.unlink()
            screenshot(name, spec, d / "screenshot.png")
            shot = next(d.glob("screenshot.*"))
            rgb = load_image(shot)
            lines = ocr.detect_lines(rgb)
            lines = [ln for ln in lines if ln.text.strip() and ln.bbox_px is not None]
            lines.sort(key=lambda ln: (ln.bbox_px.y0, ln.bbox_px.x0))  # type: ignore[union-attr]
            (d / "detect.json").write_text(
                json.dumps(
                    {
                        "image": {"width": int(np.shape(rgb)[1]), "height": int(np.shape(rgb)[0])},
                        "dpr": spec["dpr"] if spec["dpr_known"] else None,
                        "dpr_guess": None,
                        "lines": [  # same shape as /v1/detect (DetectedLine)
                            {
                                "id": i,
                                "bbox_px": ln.bbox_px.model_dump(),  # type: ignore[union-attr]
                                "ocr": ln.model_dump(),
                                "too_small": (ln.bbox_px.y1 - ln.bbox_px.y0) < 8.0,  # type: ignore[union-attr]
                                "script": "latin" if is_latin_text(ln.text) else "other",
                            }
                            for i, ln in enumerate(lines)
                        ],
                    },
                    indent=1,
                )
            )
            guess = None
            if not spec["dpr_known"]:  # "Auto": same rule as the API
                guess = guess_dpr(
                    int(np.shape(rgb)[1]),
                    [ln.bbox_px.y1 - ln.bbox_px.y0 for ln in lines if ln.bbox_px],
                )
            for i, ln in enumerate(lines):
                b = ln.bbox_px
                assert b is not None
                box = BBox(x0=max(0, b.x0 - 6), y0=max(0, b.y0 - 6), x1=b.x1 + 6, y1=b.y1 + 6)
                rd = d / f"region-{i:02d}"
                events: list[dict[str, object]] = []
                res = engine.analyze(
                    on_event=lambda ev, events=events: events.append(
                        ev.model_dump(exclude_none=True)
                    ),
                    req=AnalyzeRequest(
                        image_path=str(shot),
                        bbox_px=box,
                        dpr=float(spec["dpr"])  # type: ignore[arg-type]
                        if spec["dpr_known"]
                        else (guess.dpr if guess else None),
                        out_dir=str(rd),
                    ),
                ).result
                res = _with_guess(res, guess)
                ev = res.evidence  # store file names, not absolute paths: the API serves by name
                rel = {
                    k: Path(v).name for k, v in ev.model_dump().items() if k.endswith("_png") if v
                }
                res = res.model_copy(
                    update={"evidence": ev.model_copy(update={**rel, "trace_jsonl": None})}
                )
                (rd / "trace.jsonl").unlink(missing_ok=True)  # large; events.json replaces it
                (rd / "events.json").write_text(json.dumps(events))
                (rd / "result.json").write_text(res.model_dump_json(indent=1))
                best = res.best
                print(
                    name, i, repr(ln.text), res.verdict, best.family if best else None, flush=True
                )
    finally:
        engine.close()


if __name__ == "__main__":
    main(sys.argv[1:])
