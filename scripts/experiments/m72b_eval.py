"""Evaluate M7.2b arms against docs/plans/M7.2b.md section 3 (synth-tune only).

uv run --no-sync python scripts/experiments/m72b_eval.py [--theta T]   # theta from `--choose`
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import binomtest

ROOT = Path(__file__).resolve().parents[2]
R = ROOT / "data/results/m72"
ids = json.loads((R / "m72b-ids.json").read_text())
T92, T32, C, P = ids["t92"], ids["t32"], ids["controls"], ids["p200"]
GRID = [0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.5]


def load(name: str) -> pd.DataFrame:
    return pd.read_parquet(R / f"{name}.parquet").set_index("id")


def b(d: pd.DataFrame, col: str, sel: list[int]) -> pd.Series:  # type: ignore[type-arg]
    return d.loc[sel, col].fillna(False).astype(bool)


def net(x: pd.Series, y: pd.Series) -> tuple[int, int, float]:  # type: ignore[type-arg]
    g, ls = int((~x & y).sum()), int((x & ~y).sum())
    return g, ls, (binomtest(min(g, ls), g + ls, 0.5).pvalue if g + ls else 1.0)


def margins(d: pd.DataFrame) -> pd.Series:  # type: ignore[type-arg]
    return d.meta_json.map(
        lambda m: json.loads(m).get("w1_margin", np.nan) if isinstance(m, str) else np.nan
    )


def compose(base: pd.DataFrame, always: pd.DataFrame, theta: float) -> pd.DataFrame:
    """W1 outcome at theta from the always-on run: triggered lines take the W1 row, others base."""
    m = margins(always)
    trig = (m < theta).reindex(base.index).fillna(False)
    out = base.copy()
    out.loc[trig.values] = always.loc[trig[trig].index].values
    return out


def report(name: str, base: pd.DataFrame, arm: pd.DataFrame) -> dict[str, float]:
    fixed = int((arm.loc[T92, "pred_file"] == arm.loc[T92, "font_file"]).sum())
    fixed32 = int((arm.loc[T32, "pred_file"] == arm.loc[T32, "font_file"]).sum())
    cw = net(b(base, "weight_ok", C), b(arm, "weight_ok", C))
    pw = net(b(base, "weight_ok", P), b(arm, "weight_ok", P))
    allsel = T92 + C
    fam = net(b(base, "fam_top1", allsel), b(arm, "fam_top1", allsel))
    famp = net(b(base, "fam_top1", P), b(arm, "fam_top1", P))
    sz = net(b(base, "size_ok", allsel), b(arm, "size_ok", allsel))
    tr = net(b(base, "track_ok", allsel), b(arm, "track_ok", allsel))
    lat = {
        k: (float(base.latency_s.quantile(q)), float(arm.latency_s.quantile(q)))
        for k, q in (("p50", 0.5), ("p95", 0.95))
    }
    p95x = lat["p95"][1] / lat["p95"][0] - 1
    ok = fixed >= 25 and cw[0] - cw[1] >= -2 and fam[0] - fam[1] >= 0 and p95x <= 0.25
    print(f"\n== {name} ==")
    print(f"fixed T92: {fixed}/92 (>=25)  | T32 returned-true-file: {fixed32}/32 (not counted)")
    print(
        f"C150 weight: +{cw[0]} -{cw[1]} net {cw[0] - cw[1]} (>=-2) | P200 weight: +{pw[0]} -{pw[1]} net {pw[0] - pw[1]}"
    )
    print(
        f"family top-1 T92+C150: +{fam[0]} -{fam[1]} net {fam[0] - fam[1]} (>=0) | P200: +{famp[0]} -{famp[1]}"
    )
    print(f"size T92+C150: +{sz[0]} -{sz[1]} | tracking: +{tr[0]} -{tr[1]}")
    print(
        f"latency p50 {lat['p50'][0]:.2f} -> {lat['p50'][1]:.2f} | p95 {lat['p95'][0]:.2f} -> {lat['p95'][1]:.2f} ({p95x:+.1%}, limit +25%)"
    )
    print("PASS" if ok else "FAIL (pass rules of section 3)")
    return {"fixed": fixed, "pass": float(ok)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--theta", type=float, default=None)
    ap.add_argument("--arms", nargs="*", default=["m72b-w2"])
    a = ap.parse_args()
    base = load("m72b-base")
    for arm in a.arms:
        if (R / f"{arm}.parquet").exists():
            report(arm, base, load(arm))
    if (R / "m72b-w1all.parquet").exists():
        al = load("m72b-w1all")
        m = margins(al)
        print("\nW1 margins (always-on run): P200 trigger rate by theta:")
        rates = {th: float((m.loc[P] < th).mean()) for th in GRID}
        for th, r in rates.items():
            print(
                f"  theta {th}: P200 {r:.3f}  T92 {float((m.loc[T92] < th).mean()):.3f}  C150 {float((m.loc[C] < th).mean()):.3f}"
            )
        th_star = max([th for th in GRID if rates[th] <= 0.35], default=None)
        print("theta* (largest with P200 trigger rate <= 0.35):", th_star)
        theta = a.theta if a.theta is not None else th_star
        if theta is not None:
            t_trig = m.loc[T92] < theta
            refined_true = sum(
                al.loc[i, "font_file"] in {c["file"] for c in json.loads(al.loc[i, "cand_json"])}
                for i in T92
                if t_trig.loc[i]
            )
            print(
                f"step 0: trigger on T92 {float(t_trig.mean()):.3f} (>=0.60); true file refined among triggered "
                f"{refined_true}/{int(t_trig.sum())} (>=95%)"
            )
            report(f"W1 composed at theta {theta}", base, compose(base, al, theta))


if __name__ == "__main__":
    main()
