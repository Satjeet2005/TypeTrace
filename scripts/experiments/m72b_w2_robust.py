"""W2 robustness: foreground colour error, k-means (base) vs extreme endpoint (q), by slice (Q300)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts/experiments"))
from m72b_choose_q import hexc, lum  # type: ignore[import-not-found]  # noqa: E402

from typetrace.ingest.preprocess import crop_bbox, estimate_colors, extend_fg, load_image  # noqa: E402
from typetrace.models import BBox  # noqa: E402

Q = 0.005
ids = json.loads((ROOT / "data/results/m72/m72b-ids.json").read_text())["q300"]
lab = pd.read_parquet(ROOT / "data/datasets/synth-tune/labels.parquet").set_index("id").loc[ids]
root = ROOT / "data/datasets/synth-tune"
rows = []
for r in lab.itertuples():
    img = load_image(root / r.image)
    crop, _ = crop_bbox(
        img, BBox(x0=int(r.bbox_x0), y0=int(r.bbox_y0), x1=int(r.bbox_x1), y1=int(r.bbox_y1))
    )
    try:
        bg, fg = estimate_colors(crop)
    except Exception:  # noqa: BLE001
        continue
    t = lum(hexc(r.fg))
    e = extend_fg(crop, bg, fg, Q, 1.5)
    rows.append(dict(id=r.Index, degr=r.degradation, dev=r.size_px * r.dpr, base=lum(fg) - t, w2=lum(e) - t,
                     q=r.jpeg_quality, scale=r.image_scale, h=crop.shape[0]))  # fmt: skip
d = pd.DataFrame(rows)
d["slice_small"] = d.dev <= 24
d["jpeg_low"] = (d.degr == "jpeg") & (d.q < 60)
slices = {"all": d.index == d.index, "clean": d.degr == "none", "JPEG": d.degr == "jpeg", "JPEG q<60": d.jpeg_low,
          "downscaled": d.degr == "downscale", "small text (<=24 device px)": d.slice_small,
          "small (<=16 device px)": d.dev <= 16}  # fmt: skip
print(f"Q300 lines with a colour estimate: {len(d)}; q={Q}")
print(
    "| slice | n | base median |err| | W2 median | base p90 | W2 p90 | base mean signed | W2 mean signed |"
)
for k, m in slices.items():
    s = d[m]
    if len(s) == 0:
        continue
    a, b = s.base.abs(), s.w2.abs()
    print(
        f"| {k} | {len(s)} | {a.median():.2f} | {b.median():.2f} | {a.quantile(0.9):.2f} | {b.quantile(0.9):.2f} | {s.base.mean():+.1f} | {s.w2.mean():+.1f} |"
    )
worse = d[(d.w2.abs() > d.base.abs() + 5)]
print(
    "lines where W2 error exceeds base by > 5 levels:",
    len(worse),
    "of",
    len(d),
    "| by degradation:",
    worse.degr.value_counts().to_dict(),
)
print(
    "W2 overshoot (signed err < -10, endpoint darker than truth):",
    int((d.w2 < -10).sum()),
    "base:",
    int((d.base < -10).sum()),
)
