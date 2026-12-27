"""Paired step-vs-step comparison with the owner's 'worse bucket' rule.

A bucket is *worse* on a metric only if it loses >= 3 lines net AND an exact McNemar test on the
same lines gives p < 0.1.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
from scipy.stats import binomtest
from tabulate import tabulate

from bench.m4_eval import add_ident

B = Path("data/results/m4-diag")
BUCKETS = ["all", "1-3", "4-6", "7-15", "16+"]


def _metric_cols(d: pd.DataFrame) -> dict[str, pd.Series]:  # type: ignore[type-arg]
    f = lambda s: s.fillna(False).astype(bool)  # noqa: E731
    return {
        "top1": f(d.fam_top1),
        "weight": f(d.weight_ok),
        "size|id": f(d.size_ok),
        "track|id": f(d.track_ok),
    }


def paired(a: pd.DataFrame, b: pd.DataFrame) -> list[list[object]]:
    """Rows ``[bucket, metric, n, before, after, gained, lost, p, verdict]``."""
    a, b = add_ident(a), add_ident(b)
    m = a.merge(b, on="id", suffixes=("0", "1"))
    rows: list[list[object]] = []
    for bk in BUCKETS:
        s = m if bk == "all" else m[m.len_bucket0.astype(str) == bk]
        specs = {
            "top1": (s, "fam_top1"),
            "weight": (s, "weight_ok"),
            "size|id": (s[s.size_ident0], "size_ok"),
            "track|id": (s[s.track_ident0], "track_ok"),
            "weight|fam": (s[s.fam_top10 & s.fam_top11], "weight_ok"),
            "size|fam": (s[s.fam_top10 & s.fam_top11 & s.size_ident0], "size_ok"),
            "track|fam": (s[s.fam_top10 & s.fam_top11 & s.track_ident0], "track_ok"),
        }
        for name, (sub, col) in specs.items():
            x0 = sub[col + "0"].fillna(False).astype(bool)
            x1 = sub[col + "1"].fillna(False).astype(bool)
            gained, lost = int((~x0 & x1).sum()), int((x0 & ~x1).sum())
            p = binomtest(min(gained, lost), gained + lost, 0.5).pvalue if gained + lost else 1.0
            worse = lost - gained >= 3 and p < 0.1
            better = gained - lost >= 3 and p < 0.1
            rows.append(
                [bk, name, len(sub), round(float(x0.mean()), 3), round(float(x1.mean()), 3),
                 gained, lost, round(p, 3), "WORSE" if worse else ("better" if better else "")]
            )  # fmt: skip
    return rows


def main(tag0: str, tag1: str, run: str = "a_ocr") -> str:
    a = pd.read_parquet(B / tag0 / f"{run}.parquet")
    b = pd.read_parquet(B / tag1 / f"{run}.parquet")
    rows = paired(a, b)
    return tabulate(
        rows,
        headers=["bucket", "metric", "n", "before", "after", "gained", "lost", "p", "verdict"],
        tablefmt="github",
    )


if __name__ == "__main__":
    for run in sys.argv[3:] or ["a_ocr"]:
        print(f"### {run}: {sys.argv[1]} -> {sys.argv[2]}")
        print(main(sys.argv[1], sys.argv[2], run))
