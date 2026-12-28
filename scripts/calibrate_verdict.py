"""Calibrate the verdict thresholds offline from two stored M4 runs (tuning data only).

Inputs: ``data/results/m4/<tune>.parquet`` (synth-tune, every font in the index) and
``data/results/m4/<unknown>.parquet`` (synth-unknown: held-out families, correct verdict
``unknown``). Never reads synth-val or synth-test (invariant 6).

``unknown`` fires when ``score = D + w * (1 - top_sim) > tau`` (``top_sim`` = best retrieval
similarity): D alone cannot separate missing fonts from failed fits (D is large for 27% of
in-index lines, most with the right family), the retrieval similarity can.

    python scripts/calibrate_verdict.py [--tune gate-baseline] [--unknown unknown-baseline]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "data" / "results" / "m4"
TARGET_FPR = 0.03  # max share of in-index lines labelled unknown


def load(name: str) -> pd.DataFrame:
    df = pd.read_parquet(RES / f"{name}.parquet")
    df = df[df.ok].reset_index(drop=True)
    df["top_sim"] = [json.loads(m)["top_sim"] for m in df.meta_json]
    return df


def tau_for(scores: np.ndarray, fpr: float) -> float:
    return float(np.quantile(scores, 1 - fpr))


def curve(a: pd.DataFrame, u: pd.DataFrame, w: float) -> list[tuple[float, float, float]]:
    sa = a.d.values + w * (1 - a.top_sim.values)
    su = u.d.values + w * (1 - u.top_sim.values)
    out = []
    for fpr in (0.01, 0.02, 0.03, 0.05, 0.08, 0.12, 0.2, 0.3):
        t = tau_for(sa, fpr)
        out.append((fpr, float((sa > t).mean()), float((su > t).mean())))
    return out


def cv_flagged(a: pd.DataFrame, u: pd.DataFrame, w: float, seed: int = 0) -> float:
    """5-fold: tau from the in-index fold complement, flag rate on the held-out-family fold."""
    rng = np.random.default_rng(seed)
    ia, iu = rng.permutation(len(a)) % 5, rng.permutation(len(u)) % 5
    sa = a.d.values + w * (1 - a.top_sim.values)
    su = u.d.values + w * (1 - u.top_sim.values)
    hits = [(su[iu == k] > tau_for(sa[ia != k], TARGET_FPR)).mean() for k in range(5)]
    return float(np.mean(hits))


def verdicts(df: pd.DataFrame, w: float, tau: float, match_d: float, eps: float) -> pd.Series:
    out = []
    for d, ts, cj in zip(df.d, df.top_sim, df.cand_json, strict=True):
        if d + w * (1 - ts) > tau:
            out.append("unknown")
            continue
        c = sorted(json.loads(cj), key=lambda x: x["d"])
        riv = [x for x in c[1:] if x["group"] != c[0]["group"] and x["d"] - c[0]["d"] < eps]
        out.append("equivalent_set" if riv else ("match" if d <= match_d else "approximate"))
    return pd.Series(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tune", default="gate-baseline")
    ap.add_argument("--unknown", default="unknown-baseline")
    args = ap.parse_args()
    a, u = load(args.tune), load(args.unknown)
    print(f"synth-tune {len(a)} lines, synth-unknown {len(u)} lines\n")
    print("| w (sim weight) | held-out flagged at 3% in-index unknown | 5-fold CV |")
    print("|---|---|---|")
    best = (-1.0, 0.0)
    for w in (0, 0.5, 1, 1.5, 2, 3, 4, 6, 8, 12, 16, 24):
        sa = a.d.values + w * (1 - a.top_sim.values)
        su = u.d.values + w * (1 - u.top_sim.values)
        flag = float((su > tau_for(sa, TARGET_FPR)).mean())
        print(f"| {w} | {flag:.3f} | {cv_flagged(a, u, w):.3f} |")
        if flag > best[0]:
            best = (flag, w)
    w = best[1]
    print(f"\nchosen w = {w}\n\ntrade-off curve (w = {w}):\n")
    print("| in-index unknown | tau | held-out flagged |")
    print("|---|---|---|")
    sa = a.d.values + w * (1 - a.top_sim.values)
    for fpr, fa, fu in curve(a, u, w):
        print(f"| {fa:.3f} | {tau_for(sa, fpr):.3f} | {fu:.3f} |")
    tau = round(tau_for(sa, TARGET_FPR), 3)
    print(f"\nchosen tau = {tau} (D alone, w = 0: tau = {tau_for(a.d.values, TARGET_FPR):.3f})\n")
    print("match_max_d / equivalent_delta sweep on synth-tune (verdicts after the unknown gate):\n")
    print(
        "| match_max_d | eps | match | match: family right | approximate | equivalent | set holds truth |"
    )
    print("|---|---|---|---|---|---|---|")
    for md in (0.10, 0.15, 0.20, 0.25):
        for eps in (0.01, 0.02, 0.03, 0.05):
            v = verdicts(a, w, tau, md, eps)
            m = (v == "match").values
            eq = (v == "equivalent_set").values
            fam = a.fam_top1.astype(bool).values
            holds = []
            for i in np.flatnonzero(eq):
                c = sorted(json.loads(a.cand_json[i]), key=lambda x: x["d"])
                grp = {c[0]["group"]} | {x["group"] for x in c[1:] if x["d"] - c[0]["d"] < eps}
                holds.append(a.true_group[i] in grp)
            print(
                f"| {md} | {eps} | {m.sum()} | {fam[m].mean():.3f} | "
                f"{(v == 'approximate').sum()} | {eq.sum()} | "
                f"{(np.mean(holds) if holds else float('nan')):.3f} |"
            )
    for name, df in (("synth-tune", a), ("synth-unknown", u)):
        for tag, ww, tt in (("before (placeholders)", 0.0, 0.40), ("after", w, tau)):
            v = verdicts(df, ww, tt, 0.15, 0.02)
            print(f"\n{name} {tag}: {v.value_counts().to_dict()}")
    print(json.dumps({"w": w, "tau": tau}))


if __name__ == "__main__":
    main()
