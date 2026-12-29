"""Deskew confidence on synth-tune (tune only): level lines vs lines rotated by known angles.

Prints, per rotation, the estimated angle error and the gain distribution, and the share of level
lines the legacy rule (|angle| > 0.5) would rotate. Used to choose ``ingest.deskew_min_gain``
under the M7.0 plan rule: 0 false rotations on level tune lines, then maximum tilt recall.
"""

from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from typetrace.ingest.preprocess import (
    coverage_map,
    crop_bbox,
    estimate_colors,
    estimate_skew,
    load_image,
)
from typetrace.models import BBox

ROOT = Path(__file__).resolve().parents[2]
ANGLES = [0.0, 1.0, 2.0, 3.0, 4.0, 5.0, -2.0, -4.0]


def rotate(img: np.ndarray, deg: float) -> np.ndarray:  # type: ignore[type-arg]
    h, w = img.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), deg, 1.0)
    return cv2.warpAffine(img, m, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def main(n: int = 400, margin: int = 16) -> None:
    lab = pd.read_parquet(ROOT / "data/datasets/synth-tune/labels.parquet")
    sub = lab.iloc[:: max(1, len(lab) // n)].head(n)
    rows = []
    for _, r in sub.iterrows():
        img = load_image(ROOT / "data/datasets/synth-tune" / r["image"])
        box = BBox(
            x0=max(0, int(r.bbox_x0) - margin),
            y0=max(0, int(r.bbox_y0) - margin),
            x1=int(r.bbox_x1) + margin,
            y1=int(r.bbox_y1) + margin,
        )
        crop, _ = crop_bbox(img, box)
        for a in ANGLES:
            im = crop if a == 0 else rotate(crop, a)
            try:
                bg, fg = estimate_colors(im)
            except Exception:
                continue
            ang, gain = estimate_skew(coverage_map(im, bg, fg))
            rows.append({"id": r["id"], "true": a, "est": ang, "gain": gain, "n_chars": r.text_len})
    d = pd.DataFrame(rows)
    d["err"] = (d.est - d.true).abs()
    lvl = d[d.true == 0]
    print(f"level lines: {len(lvl)}; legacy rule rotates {(lvl.est.abs() > 0.5).mean():.3f}")
    print("level gain quantiles:", lvl.gain.quantile([0.5, 0.9, 0.99, 1.0]).round(4).to_dict())
    print(
        "level gain of lines the legacy rule would rotate:",
        lvl[lvl.est.abs() > 0.5].gain.describe().round(4).to_dict(),
    )
    print(
        d[d.true != 0]
        .groupby("true")
        .agg(
            n=("gain", "size"),
            err_med=("err", "median"),
            gain_p05=("gain", lambda x: x.quantile(0.05)),
            gain_med=("gain", "median"),
        )
        .round(4)
    )
    d.to_parquet(ROOT / "data" / "results" / "m7" / "deskew_gain.parquet") if (
        ROOT / "data" / "results" / "m7"
    ).exists() else None
    print(
        "\nmin_gain -> false rotations on level lines | tilt recall (|true|>=2, err<=0.5) by angle"
    )
    for g in (0.0, 0.002, 0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.5):
        fr = ((lvl.est.abs() > 0.5) & (lvl.gain >= g)).sum()
        t = d[d.true.abs() >= 2]
        rec = ((t.err <= 0.5) & (t.gain >= g)).groupby(t.true).mean().round(3).to_dict()
        print(f"{g:6.3f} -> {fr:3d} | {rec}")


if __name__ == "__main__":
    main()
