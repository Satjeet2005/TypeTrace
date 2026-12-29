"""Choose the W2 quantile q on Q300 by colour error vs the label foreground (plan M7.2b section 2)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from typetrace.ingest.preprocess import (  # noqa: E402
    crop_bbox,
    estimate_colors,
    extend_fg,
    load_image,
)
from typetrace.models import BBox  # noqa: E402

ids = json.loads((ROOT / "data/results/m72/m72b-ids.json").read_text())["q300"]
lab = pd.read_parquet(ROOT / "data/datasets/synth-tune/labels.parquet").set_index("id").loc[ids]
root = ROOT / "data/datasets/synth-tune"


def lum(c: tuple[float, ...]) -> float:
    return 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]


def hexc(h: str) -> tuple[float, float, float]:
    return (int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16))


def main() -> None:
    qs = [None, 0.005, 0.01, 0.02, 0.05]
    err: dict[object, list[float]] = {q: [] for q in qs}
    for r in lab.itertuples():
        img = load_image(root / r.image)
        crop, _ = crop_bbox(
            img, BBox(x0=int(r.bbox_x0), y0=int(r.bbox_y0), x1=int(r.bbox_x1), y1=int(r.bbox_y1))
        )
        try:
            bg, fg = estimate_colors(crop)
        except Exception:
            continue
        truth = lum(hexc(r.fg))
        for q in qs:
            e = fg if q is None else extend_fg(crop, bg, fg, q, 1.5)
            err[q].append(abs(lum(e) - truth))
    print("n lines", len(err[None]))
    for q in qs:
        a = np.array(err[q])
        print(
            f"q={q}: median |lum error| {np.median(a):.2f}, mean {a.mean():.2f}, p90 {np.quantile(a, 0.9):.2f}"
        )
    best = min(
        (q for q in qs if q is not None), key=lambda q: (round(float(np.median(err[q])), 3), q)
    )
    print("chosen q:", best)


if __name__ == "__main__":
    main()
