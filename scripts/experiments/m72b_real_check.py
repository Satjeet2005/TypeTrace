"""M7.2b real check (report-only, eval-only): W2 vs base on one part of B's frozen real split.

uv run --no-sync python scripts/experiments/m72b_real_check.py BASE.parquet ARM.parquet PART
PART is passed on the command line ('all' or a split part name); nothing is fitted or chosen here.
Weight error = predicted CSS weight - true weight (100-scale), in-index rows with a weight.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from bench.capture import stats as st
from bench.capture.eval import score
from bench.capture.split import part_of
from bench.capture.twins import load_twins

ROOT = Path(__file__).resolve().parents[2]
MAN = ROOT / "bench/capture/manifests/web500.json"
BUCKETS = [("<=300", 0, 300), ("400", 400, 400), ("500-600", 500, 600), (">=700", 700, 10_000)]


def load(path: str, part: str, split: dict[str, str]) -> pd.DataFrame:
    d = pd.read_parquet(path)
    if part != "all":
        d = d[[part_of(str(u), split) == part for u in d["url"]]]
    s = score(d, load_twins())
    s = s.set_index("id", drop=False)
    pw = s.pred_weight.fillna(s.pred_wclass)
    s["werr"] = pw - s.truth_weight_eff
    return s


def boot_mean(d: pd.DataFrame, draws: int = 2000) -> tuple[float, float, float]:
    g = d.groupby("cluster").werr.agg(["sum", "count"])
    s, n = g["sum"].to_numpy(), g["count"].to_numpy()
    rng = np.random.default_rng(7)
    idx = rng.integers(0, len(n), (draws, len(n)))
    m = s[idx].sum(1) / np.maximum(n[idx].sum(1), 1)
    return float(s.sum() / n.sum()), float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))


def main() -> None:
    base_p, arm_p, part = sys.argv[1:4]
    split = json.loads(MAN.read_text())["split"]
    b, a = load(base_p, part, split), load(arm_p, part, split)
    ids = b.index.intersection(a.index)
    b, a = b.loc[ids], a.loc[ids]
    print(f"part={part} rows={len(ids)}\n")
    print("## weight by true-weight bucket (in-index, weight applies)\n")
    print(
        "| bucket | rows | pages | mean err base [CI] | mean err W2 [CI] | median base/W2 | exact base/W2 | within 100 base/W2 |"
    )
    print("|---|---|---|---|---|---|---|---|")
    for name, lo, hi in [*BUCKETS, ("all", 0, 10_000)]:
        m = b.w_applies & a.w_applies & b.truth_weight_eff.between(lo, hi)
        sb, sa = b[m], a[m]
        if len(sb) == 0:
            continue
        mb, ma = boot_mean(sb), boot_mean(sa)
        print(
            f"| {name} | {len(sb)} | {sb.cluster.nunique()} | {mb[0]:+.0f} [{mb[1]:+.0f},{mb[2]:+.0f}] "
            f"| {ma[0]:+.0f} [{ma[1]:+.0f},{ma[2]:+.0f}] | {sb.werr.median():+.0f} / {sa.werr.median():+.0f} "
            f"| {sb.weight_exact.mean():.3f} / {sa.weight_exact.mean():.3f} "
            f"| {(sb.werr.abs() <= 100).mean():.3f} / {(sa.werr.abs() <= 100).mean():.3f} |"
        )
    print("\n## family and verdict (paired, page-clustered 95% CI)\n")
    rows = [
        ("in-index family top-1", "top1", b.scored),
        ("in-index top-5", "top5", b.scored),
        ("in-index size +-1px", "size_ok", b.scored),
        ("in-index tracking", "track_ok", b.scored),
        ("out-of-index says unknown", "v_unknown", (b.scls == "out_of_index") & b.ok_b),
        ("out-of-index false match", "v_match", (b.scls == "out_of_index") & b.ok_b),
    ]
    for title, col, den in rows:
        rb, ra = st.ratio(b, b[col].astype(bool), den), st.ratio(a, a[col].astype(bool), den)
        diff = st.paired_diff(b, a, col, den)
        print(
            f"* {title}: base {rb} | W2 {ra} | diff {100 * diff[0]:+.1f} pt "
            f"[{100 * diff[1]:+.1f}, {100 * diff[2]:+.1f}]"
        )


if __name__ == "__main__":
    main()
