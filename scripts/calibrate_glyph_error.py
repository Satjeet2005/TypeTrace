"""Calibrate the per-glyph error thresholds (``verdict.glyph_error_ok`` / ``_warn``).

Per-glyph L1 (``build_evidence``) is measured on synth-tune at the TRUE parameters with the true
font, so it describes how large the error of a correct reconstruction is. ``ok`` = the 75th
percentile and ``warn`` = the 95th percentile of that distribution (ok: a glyph at least as good
as most correct ones; warn: worse than 95% of them). Prints the values for configs/default.toml.
Only synth-tune is read (invariant 6).
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bench.generators.synth import load_labels
from bench.m4_eval import MARGIN_PX, _coverage, _font_paths
from typetrace.config import default_config
from typetrace.fit.objective import make_observation
from typetrace.fit.search import get_font
from typetrace.models import BBox, RenderParams
from typetrace.output.evidence import build_evidence
from typetrace.text import measure_line


def main(n: int = 300) -> None:
    cfg = default_config()
    labels, root = load_labels("synth-tune")
    paths = _font_paths()
    sub = labels.iloc[:: max(1, len(labels) // n)].head(n)
    errs: list[float] = []
    for _, r in sub.iterrows():
        fp = paths.get(str(r.font_file))
        if fp is None or r.degradation != "none":
            continue  # clean lines only: the threshold describes a correct fit, not JPEG noise
        dpr = float(r.dpr) * float(r.image_scale)
        box = BBox(
            x0=max(0, int(r.bbox_x0) - MARGIN_PX),
            y0=max(0, int(r.bbox_y0) - MARGIN_PX),
            x1=int(r.bbox_x1) + MARGIN_PX,
            y1=int(r.bbox_y1) + MARGIN_PX,
        )
        cov = _coverage(str(root / r["image"]), box)
        m = measure_line(cov, str(r["text"]), cfg)
        obs = make_observation(cov, m.baseline_px, cfg)
        wt = None if pd.isna(r.weight) else float(r.weight)
        params = RenderParams(
            size_px=float(r.size_px) * dpr,
            weight=wt,
            tracking_px=float(r.tracking_em) * float(r.size_px) * dpr,
            dpr=dpr,
            hinting="light" if r.hinting == "slight" else "none",
        )
        try:
            ev = build_evidence(obs, get_font(fp), str(r["text"]), params, cfg)
        except Exception:
            continue
        errs += [g.l1 for g in ev.glyph_errors]
    a = np.array(errs)
    print(f"glyphs: {len(a)} from {len(sub)} lines")
    for q in (50, 75, 90, 95, 99):
        print(f"p{q}: {np.percentile(a, q):.3f}")
    print(
        f"glyph_error_ok = {np.percentile(a, 75):.2f}\nglyph_error_warn = {np.percentile(a, 95):.2f}"
    )


if __name__ == "__main__":
    main()
