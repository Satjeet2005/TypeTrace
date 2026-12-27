"""Loss / accuracy curves of the retrieval adapter runs from their ``.loss.csv`` files (OpenCV)."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "reports" / "img" / "m3" / "training_curves.png"
COLORS = {"v1": (200, 120, 40), "v2": (60, 160, 60), "v3": (40, 40, 200), "v4": (30, 150, 230)}
W, H, PAD = 640, 420, 50


def panel(
    img: np.ndarray, x0: int, title: str, col: str, runs: dict[str, pd.DataFrame], hi: float
) -> None:  # type: ignore[type-arg]
    cv2.putText(img, title, (x0 + PAD, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 1)
    cv2.rectangle(img, (x0 + PAD, 40), (x0 + W - 15, H - 45), (180, 180, 180), 1)
    xmax = max(float(d.step.max()) for d in runs.values())
    for i, (name, d) in enumerate(runs.items()):
        pts = [
            (int(x0 + PAD + s / xmax * (W - PAD - 15)), int(H - 45 - min(v, hi) / hi * (H - 85)))
            for s, v in zip(d.step, d[col], strict=True)
        ]
        cv2.polylines(img, [np.array(pts, np.int32)], False, COLORS[name], 2, cv2.LINE_AA)
        cv2.putText(
            img, name, (x0 + W - 90, 60 + 20 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.55, COLORS[name], 2
        )
    cv2.putText(
        img,
        f"0 .. {int(xmax)} steps; y 0 .. {hi:g}",
        (x0 + PAD, H - 15),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.45,
        (80, 80, 80),
        1,
    )


def main() -> None:
    runs = {}
    for name in COLORS:
        p = ROOT / "data" / "models" / f"retrieval-lora-{name}.loss.csv"
        if p.exists():
            runs[name] = pd.read_csv(p)
    img = np.full((H, 2 * W, 3), 255, np.uint8)
    panel(img, 0, "training loss (CosFace, s=30, m=0.2)", "loss", runs, 12.0)
    panel(img, W, "training accuracy (augmented renders)", "acc", runs, 1.0)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(OUT), img)
    print(OUT)


if __name__ == "__main__":
    main()
