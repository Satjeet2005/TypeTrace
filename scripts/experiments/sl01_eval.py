"""Evaluate SL-01 against docs/plans/M7.2.md section 4 (synth-tune only)."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
from scipy.stats import binomtest

R = Path(__file__).resolve().parents[2] / "data/results/m72"
ids = json.loads((R / "sl01-ids.json").read_text())
T, C = set(ids["targets"]), set(ids["controls"])
arms = {
    a: pd.read_parquet(R / f"sl01-{a}.parquet").set_index("id")
    for a in ("base", "second", "neighbours")
}


def b(d: pd.DataFrame, col: str, sel: set[int]) -> pd.Series:  # type: ignore[type-arg]
    return d.loc[sorted(sel), col].fillna(False).astype(bool)


def mc(x: pd.Series, y: pd.Series) -> tuple[int, int, float]:  # type: ignore[type-arg]
    g, ls = int((~x & y).sum()), int((x & ~y).sum())
    return g, ls, (binomtest(min(g, ls), g + ls, 0.5).pvalue if g + ls else 1.0)


base = arms["base"]
print(
    "base reproduces tune-v03 on T: weight_ok",
    int(b(base, "weight_ok", T).sum()),
    "of",
    len(T),
    "(should be 0); controls",
    int(b(base, "weight_ok", C).sum()),
    "of",
    len(C),
)
tv = pd.read_parquet(R.parent / "m71/tune-v03.parquet").set_index("id")
same = (tv.loc[sorted(T | C), "pred_file"] == base.loc[sorted(T | C), "pred_file"]).mean()
print(f"base pred_file identical to tune-v03 on {same:.3f} of the lines")
for a in ("second", "neighbours"):
    d = arms[a]
    fixed = int(b(d, "weight_ok", T).sum())
    inrefined = None
    cw = mc(b(base, "weight_ok", C), b(d, "weight_ok", C))
    fam = mc(b(base, "fam_top1", T | C), b(d, "fam_top1", T | C))
    sz = mc(b(base, "size_ok", T | C), b(d, "size_ok", T | C))
    tr = mc(b(base, "track_ok", T | C), b(d, "track_ok", T | C))
    # step 0: the true file was refined <=> returned best file is the true file or the answer improved;
    # direct measure: true file returned
    ret_true = int((d.loc[sorted(T), "pred_file"] == d.loc[sorted(T), "font_file"]).sum())
    print(
        f"\n{a}: targets fixed {fixed}/{len(T)} (true file returned {ret_true}); "
        f"controls weight base->arm gained {cw[0]} lost {cw[1]} p {cw[2]:.3f}; "
        f"family top-1 (T+C) gained {fam[0]} lost {fam[1]} p {fam[2]:.3f}; "
        f"size gained {sz[0]} lost {sz[1]}; tracking gained {tr[0]} lost {tr[1]}"
    )
    print(
        "  latency p50 base",
        round(base.latency_s.median(), 2),
        "arm",
        round(d.latency_s.median(), 2),
        "p95",
        round(base.latency_s.quantile(0.95), 2),
        round(d.latency_s.quantile(0.95), 2),
    )
    # variable-truth errors reported separately (not in T/C): not in these runs


def step0(arm: str) -> tuple[int, int]:
    """Targets whose true file is among the files refined (candidate list of the arm's run)."""
    d = arms[arm]
    n = 0
    for i in sorted(T):
        files = {c["file"] for c in json.loads(d.loc[i, "cand_json"])}
        n += d.loc[i, "font_file"] in files
    return n, len(T)


for a in ("base", "second", "neighbours"):
    try:
        k, n = step0(a)
        print(
            f"step 0 ({a}): true file among refined files {k}/{n} = {k / n:.3f} (kill below 0.75)"
        )
    except Exception as e:  # noqa: BLE001
        print("step 0", a, "n/a", e)
