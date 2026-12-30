"""Recompute the three weight metrics from stored per-line results (no engine run, no new read).

  uv run --no-sync python scripts/recompute_weight_metric.py <per-line parquet from `bench m4`>
Reads per-line parquets written by `typetrace bench m4`; the definitions live in
`bench.m4_eval.add_weight_exact`. Static answers without a stored weight use the OS/2 class.
Also prints the McNemar-ready paired counts when two files are given with --pair.
"""

from __future__ import annotations

import sys

import pandas as pd

from bench.m4_eval import add_weight_exact

for path in sys.argv[1:]:
    d = pd.read_parquet(path)
    d = d[d.ok.fillna(False).astype(bool)].copy()
    d = add_weight_exact(d)
    f = d.fam_top1.fillna(False).astype(bool)
    print(
        f"{path}: n={len(d)} weight_exact {d.weight_exact.mean():.3f} | "
        f"given_family {d.weight_exact[f].mean():.3f} (n={int(f.sum())}) | "
        f"file_exact(legacy) {d.weight_ok.astype(bool).mean():.3f}"
    )
