"""Shared by the full-pipeline golden test and its generator (``python tests/_pipeline_golden.py``).

Cases: the hero UI fixture plus five synthetic lines rendered with the bundled OFL fonts.
``run_cases`` returns the normalised results (timing and file paths removed). The golden JSON was
produced by the engine as it was before the glyph channel (commit c9a6bd3, M7.0 calibration).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
GOLD = ROOT / "tests" / "golden" / "pipeline"
FONTS = ROOT / "tests" / "fonts"
HERO = ROOT / "ui" / "fixtures" / "hero" / "screenshot.png"
HERO_BBOX = {"x0": 88, "y0": 84, "x1": 981, "y1": 204}

# (file stem, font file, text, size_px, weight, tracking_px, dpr, hinting, fg, bg)
LINES: list[tuple[str, str, str, float, float | None, float, float, str, int, int]] = [
    ("inter_nav", "Inter-Variable.ttf", "Dashboard settings", 28, 500, 0.0, 2, "none", 30, 245),
    ("roboto_body", "Roboto-Variable.ttf", "Reset your password", 32, 400, 0.4, 2, "none", 20, 255),
    ("lora_title", "Lora-Variable.ttf", "Notes from the field", 36, 600, 0.0, 2, "light", 40, 250),
    ("manrope_btn", "Manrope-Variable.ttf", "Create account", 30, 700, 0.0, 2, "none", 255, 24),
    ("mono_code", "JetBrainsMono-Variable.ttf", "npm run build", 28, 400, 0.0, 2, "none", 10, 240),
]

# M7.0 calibration; the glyph channel and its fusion/refine settings are switched off.
M70_SETS = [
    "glyph.enabled=false",
    "fusion.refine_retrieval_top=2",
    "verdict.unknown_max_score=5.131591531329346",
    "verdict.match_max_d=0.35",
    "verdict.equivalent_delta=0.15",
]


def make_images(out: Path) -> list[tuple[Path, dict[str, int] | None]]:
    """Render the synthetic lines to PNGs in ``out``; returns (path, bbox) for all six cases."""
    import cv2

    from typetrace.fonts import load_font_info
    from typetrace.models import RenderParams
    from typetrace.render import render

    cases: list[tuple[Path, dict[str, int] | None]] = [(HERO, HERO_BBOX)]
    out.mkdir(parents=True, exist_ok=True)
    for stem, file, text, size, weight, trk, dpr, hint, fg, bg in LINES:
        font = load_font_info(FONTS / file)
        cov = render(
            text,
            font,
            RenderParams(size_px=size, weight=weight, tracking_px=trk, dpr=dpr, hinting=hint),  # type: ignore[arg-type]
        ).coverage
        pad = 14
        img = np.full((cov.shape[0] + 2 * pad, cov.shape[1] + 2 * pad), bg, np.float32)
        img[pad : pad + cov.shape[0], pad : pad + cov.shape[1]] = bg + (fg - bg) * cov
        p = out / f"{stem}.png"
        cv2.imwrite(str(p), np.clip(np.round(img), 0, 255).astype(np.uint8))
        cases.append((p, None))
    return cases


def normalise(result: Any) -> dict[str, Any]:
    """Result as a plain dict without timing, file paths or evidence image locations."""
    d = json.loads(result.model_dump_json())
    d.pop("timing_ms", None)
    ev = d.get("evidence")
    if isinstance(ev, dict):
        for k in list(ev):
            if k.endswith("_png"):
                ev[k] = None
    return d  # type: ignore[no-any-return]


def run_cases(sets: list[str], image_dir: Path) -> dict[str, Any]:
    from bench.m4_diag import apply_overrides
    from typetrace.config import default_config
    from typetrace.models import AnalyzeRequest, BBox
    from typetrace.pipeline import Engine

    base = default_config()
    sets = [x for x in sets if hasattr(base, x.split(".")[0])]  # pre-glyph code has no [glyph]
    engine = Engine(config=apply_overrides(base, sets), workers=0)
    out: dict[str, Any] = {}
    try:
        for path, bbox in [*make_images(image_dir)]:
            req = AnalyzeRequest(
                image_path=str(path),
                bbox_px=BBox(**bbox) if bbox else None,
                dpr=2.0,
            )
            out[path.stem if bbox is None else "hero"] = normalise(engine.analyze(req).result)
    finally:
        engine.close()
    return out


if __name__ == "__main__":
    # usage: python tests/_pipeline_golden.py <out.json> [--images tests/golden/pipeline]
    target = Path(sys.argv[1])
    img_dir = Path(sys.argv[3]) if len(sys.argv) > 3 else GOLD
    res = run_cases(M70_SETS, img_dir)
    target.write_text(json.dumps(res, indent=1, sort_keys=True) + "\n")
    print("wrote", target, list(res))
