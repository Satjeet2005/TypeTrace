"""Per-letter top-edge error vs OS/2 sxHeight on synth-tune (clean, size >= 30 device px).

Used to choose the flat-topped letter set and the round-letter overshoot (tune split only).
"""

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bench.generators.synth import load_labels  # noqa: E402
from typetrace.ingest import load_image, preprocess  # noqa: E402
from typetrace.models import BBox  # noqa: E402
from typetrace.text.metrics import _baseline, components, map_components  # noqa: E402

suite = sys.argv[1] if len(sys.argv) > 1 else "synth-tune"
labels, root = load_labels(suite)
rows = []
for _, r in labels.iterrows():
    if r.degradation != "none" or r.size_px * r.dpr < 30 or r.fg != "#000000":
        continue
    m = 6
    pre = preprocess(
        load_image(root / r.image),
        BBox(x0=r.bbox_x0 - m, y0=r.bbox_y0 - m, x1=r.bbox_x1 + m, y1=r.bbox_y1 + m),
    )
    comps = components(pre.coverage, 0.3)
    mp, _cost = map_components(r.text, comps)
    if _cost > 0:
        continue
    base = _baseline(comps, mp, "xzhkmnrilAEFHIKLMNPRTYZ")
    for ch, cs in mp:
        if ch.islower() or ch.isupper():
            c = cs[-1]
            rows.append(
                {
                    "font": r.family,
                    "ch": ch,
                    "size": r.size_px * r.dpr,
                    "w": r.weight,
                    "opsz": r.size_px,
                    "top_rel": ((base - c.top) - r.xheight_px_gt) / r.xheight_px_gt,
                    "top_px": (base - c.top) - r.xheight_px_gt,
                    "base_err_px": base - (r.baseline_px - (r.bbox_y0 - m)),
                }
            )
df = pd.DataFrame(rows)
print(len(df), "letters; median baseline err px", df.base_err_px.median())
lo = df[df.ch.str.islower()]
print(
    lo.pivot_table(index="ch", columns="font", values="top_rel", aggfunc="median")
    .round(3)
    .to_string()
)
