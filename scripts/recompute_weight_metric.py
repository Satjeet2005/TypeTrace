"""Recompute weight exact under the proposed pure-weight definition from stored per-line results.

  uv run --no-sync python scripts/recompute_weight_metric.py data/results/m71/tune-v03.parquet
Reads a per-line parquet written by `typetrace bench m4` (any suite name is the caller's choice;
gate runs must already have been logged). Prints current and proposed weight exact.
"""

from __future__ import annotations

import sys

import numpy as np
import pandas as pd

for path in sys.argv[1:]:
    d = pd.read_parquet(path)
    d = d[d.ok.fillna(False).astype(bool)]
    cur = d.weight_ok.fillna(False).astype(bool)
    new = np.where(
        d.weight.isna(),
        (d.pred_wclass - d.true_wclass).abs() <= 50,
        (d.pred_weight.fillna(d.pred_wclass) - d.weight).abs() <= 50,
    )
    print(f"{path}: n={len(d)} current {cur.mean():.3f} proposed {float(np.mean(new)):.3f}")
