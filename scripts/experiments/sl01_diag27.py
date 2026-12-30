"""M7.2b tune-only diagnostic: the SL-01 arm-C cases where the true file was refined but lost.

Direction (pred vs true OS/2 weight class), size in device px, JPEG/downscale, and the colour
endpoints the preprocessor estimated vs the label colours. Reads tune data only.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from typetrace.ingest.preprocess import load_image, preprocess  # noqa: E402
from typetrace.models import BBox  # noqa: E402

R = ROOT / "data/results/m72"
ids = json.loads((R / "sl01-ids.json").read_text())
T = sorted(ids["targets"])
d = pd.read_parquet(R / "sl01-neighbours.parquet").set_index("id")
ctrl = pd.read_parquet(R / "sl01-neighbours.parquet").set_index("id").loc[sorted(ids["controls"])]
root = ROOT / "data/datasets/synth-tune"


def lum(c: tuple[float, float, float]) -> float:
    return 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]


def hexlum(h: str) -> float:
    return lum(tuple(int(h[i : i + 2], 16) for i in (1, 3, 5)))  # type: ignore[arg-type]


def endpoints(r: pd.Series) -> tuple[float, float]:  # type: ignore[type-arg]
    img = load_image(root / r.image)
    box = BBox(x0=int(r.bbox_x0), y0=int(r.bbox_y0), x1=int(r.bbox_x1), y1=int(r.bbox_y1))
    p = preprocess(img, box)
    return lum(p.fg) - hexlum(r.fg), lum(p.bg) - hexlum(r.bg)  # signed error vs the label colours


rows = []
for i in T:
    r = d.loc[i]
    files = {c["file"]: c["d"] for c in json.loads(r.cand_json)}
    if r.font_file not in files or r.pred_file == r.font_file:
        continue
    dw = float(r.pred_wclass - r.true_wclass)
    fe, be = endpoints(r)
    rows.append(
        dict(id=i, true=r.font_file, pred=r.pred_file, d_true=files[r.font_file], d_pred=files[r.pred_file],
             dw=dw, dev_px=float(r.size_px * r.dpr), dpr=int(r.dpr), degr=r.degradation, fg_err=fe, bg_err=be)
    )  # fmt: skip
t = pd.DataFrame(rows)
t["gap"] = t.d_true - t.d_pred
print(len(t), "cases (true file refined, neighbour won)")
print(
    "direction: heavier",
    int((t.dw > 0).sum()),
    "lighter",
    int((t.dw < 0).sum()),
    "same class",
    int((t.dw == 0).sum()),
)
print("median |class step|", float(t.dw.abs().median()))
print(
    "device px (ink size): median",
    float(t.dev_px.median()),
    "| <=16:",
    int((t.dev_px <= 16).sum()),
    "16-32:",
    int(((t.dev_px > 16) & (t.dev_px <= 32)).sum()),
    ">32:",
    int((t.dev_px > 32).sum()),
)
base = d.loc[sorted(T)]
print(
    "all 124 targets device px median",
    float((base.size_px * base.dpr).median()),
    "<=16:",
    int(((base.size_px * base.dpr) <= 16).sum()),
)
for lab, sub in (("heavier", t[t.dw > 0]), ("lighter", t[t.dw < 0])):
    if len(sub):
        print(
            f"{lab}: n {len(sub)}, median device px {sub.dev_px.median():.0f}, "
            f"median D gap (true - winner) {sub.gap.median():.4f}, max {sub.gap.max():.4f}, "
            f"fg estimate - label (lum) median {sub.fg_err.median():+.1f}, bg median {sub.bg_err.median():+.1f}"
        )
print("D gap quantiles (true - winner): ", t.gap.quantile([0.1, 0.5, 0.9]).round(4).tolist())
print("degradation:", t.degr.value_counts().to_dict())
cs = ctrl.assign(dev=ctrl.size_px * ctrl.dpr)
ce = [endpoints(r)[0] for _, r in ctrl.head(60).iterrows()]
print(
    "controls (60): fg estimate - label (lum) median",
    round(float(np.median(ce)), 2),
    "| controls device px median",
    float(cs.dev.median()),
)
t.to_csv(R / "sl01-diag27.csv", index=False)
