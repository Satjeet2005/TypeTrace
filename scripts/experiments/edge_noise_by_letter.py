"""Per-letter top/bottom edge error against ground truth on clean, unhinted synth-tune lines.

top_err    = (gt_baseline - top)    - gt_xheight   (flat x-height letters)
bottom_err = bottom - gt_baseline                   (baseline-sitting letters)
Used to pick reliable letters for baseline and x-height (tune split only).
"""

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bench.generators.synth import load_labels  # noqa: E402
from typetrace.ingest import load_image, preprocess  # noqa: E402
from typetrace.models import BBox  # noqa: E402
from typetrace.text.metrics import components, map_components  # noqa: E402

labels, root = load_labels("synth-tune")
rows = []
for _, r in labels.iterrows():
    if r.degradation != "none" or r.hinting != "none":
        continue
    m = 6
    pre = preprocess(
        load_image(root / r.image),
        BBox(x0=r.bbox_x0 - m, y0=r.bbox_y0 - m, x1=r.bbox_x1 + m, y1=r.bbox_y1 + m),
    )
    cs = components(pre.coverage, 0.3)
    mp, cost = map_components(r.text, cs)
    gtb = r.baseline_px - (r.bbox_y0 - m)
    for ch, c in mp:
        if not c:
            continue
        k = c[-1]
        rows.append(
            {
                "ch": ch,
                "fam": r.family,
                "size": r.size_px * r.dpr,
                "top_err": (gtb - k.top) - r.xheight_px_gt,
                "bottom_err": k.bottom - gtb,
                "cap_err": (gtb - k.top) - r.capheight_px_gt,
                "height_err": (k.bottom - k.top) - r.xheight_px_gt,
                "rel_top": ((gtb - k.top) - r.xheight_px_gt) / r.xheight_px_gt,
                "rel_h": ((k.bottom - k.top) - r.xheight_px_gt) / r.xheight_px_gt,
            }
        )
df = pd.DataFrame(rows)
g = df.groupby("ch")
out = pd.DataFrame(
    {
        "n": g.size(),
        "bottom_med": g.bottom_err.median(),
        "bottom_iqr": g.bottom_err.quantile(0.75) - g.bottom_err.quantile(0.25),
        "top_med": g.top_err.median(),
        "top_iqr": g.top_err.quantile(0.75) - g.top_err.quantile(0.25),
    }
)
print(out[out.n >= 15].round(2).to_string())

print()
x = df[df.ch.isin(list("xzvwiuy")) & (df.size >= 40)]
print(
    x.pivot_table(index="ch", columns="fam", values="rel_top", aggfunc="median")
    .round(4)
    .to_string()
)
print(
    x.pivot_table(index="ch", columns="fam", values="rel_h", aggfunc="median").round(4).to_string()
)
