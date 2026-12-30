"""Arm R input run (docs/plans/M7.3.md, 'Arm R'): run the current engine on the frozen real-calib pages.

Reads ONLY the real-calib part of B's page split (never the report-only half). Writes one row per scored sample with
the verdict inputs (D, top_sim, candidate list) so the verdict gates can be refitted offline. Listed in
`REAL_CALIB_PLANS` (tests/test_split_guard.py); each run is logged in docs/reports/gate-reads.md.

  uv run --no-sync python scripts/run_real_calib.py DATASET_DIR --out data/results/m73/real-calib-main.parquet
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

import cv2
import pandas as pd

from bench.capture.eval import MARGIN_PX, with_twins
from bench.capture.label import UNSCORED
from bench.capture.split import part_of
from typetrace.models import AnalyzeRequest, BBox
from typetrace.pipeline import Engine

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "bench/capture/manifests/web500.json"
PART = "real-calib"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("dataset", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    split = json.loads(MANIFEST.read_text())["split"]
    lab = pd.read_parquet(a.dataset / "labels.parquet")
    lab = lab[~lab.label_class.isin(UNSCORED)]
    lab = lab[[part_of(str(u), split) == PART for u in lab["url"]]].reset_index(drop=True)
    if a.limit:
        lab = lab.iloc[: a.limit]
    engine = Engine()
    rows: list[dict[str, Any]] = []
    for _, r in lab.iterrows():
        t0 = time.perf_counter()
        rec: dict[str, Any] = {"id": r["id"], "ok": False}
        try:
            path = a.dataset / str(r["image"])
            h, w = cv2.imread(str(path)).shape[:2]
            box = BBox(
                x0=max(0, int(r.bbox_x0) - MARGIN_PX), y0=max(0, int(r.bbox_y0) - MARGIN_PX),
                x1=min(w, int(r.bbox_x1) + MARGIN_PX), y1=min(h, int(r.bbox_y1) + MARGIN_PX),
            )  # fmt: skip
            f = engine.analyze(
                AnalyzeRequest(image_path=str(path), bbox_px=box, dpr=float(r["dpr"]), text=None)
            )
            res = f.result
            rec["verdict"] = str(res.verdict)
            if res.best is not None:
                rec.update(
                    ok=True,
                    d=float(res.best.d_score),
                    top_sim=float(f.meta_info["top_sim"]),
                    pred_slug=next((e.slug for e in f.shortlist if Path(e.path).name == res.best.font_id), ""),
                    cand_json=json.dumps(f.cand_info),
                    meta_json=json.dumps(f.meta_info),
                )  # fmt: skip
                rec["pred_group"] = engine.index.group_of.get(rec["pred_slug"], rec["pred_slug"])
            else:  # a legitimate engine answer without a candidate (verdict unknown): say why
                codes = sorted(str(getattr(x, "code", x)) for x in getattr(res, "warnings", []))
                rec["error"] = f"no_candidate: verdict={res.verdict} warnings={','.join(codes)}"
        except Exception as exc:
            rec["error"] = f"{type(exc).__name__}: {str(exc)[:160]}"
        rec["latency_s"] = time.perf_counter() - t0
        rows.append(rec)
    out = with_twins(lab.merge(pd.DataFrame(rows), on="id", how="left"))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    out.to_parquet(a.out, index=False)
    print(f"{len(out)} rows, ok {int(out.ok.fillna(False).sum())} -> {a.out}")


if __name__ == "__main__":
    main()
