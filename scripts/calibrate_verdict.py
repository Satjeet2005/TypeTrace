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
MIN_PRECISION = 0.95  # owner: match family precision floor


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


def group_sizes() -> dict[str, int]:
    """Member families per equivalence group (identical Latin outlines), from the index."""
    import sqlite3

    con = sqlite3.connect(f"file:{ROOT / 'data' / 'index' / 'meta.sqlite'}?mode=ro", uri=True)
    try:
        rows = con.execute("SELECT DISTINCT latin_group, slug FROM instances").fetchall()
    finally:
        con.close()
    sizes: dict[str, int] = {}
    for g, _slug in rows:
        sizes[g] = sizes.get(g, 0) + 1
    return sizes


def verdicts(
    df: pd.DataFrame, w: float, tau: float, match_d: float, eps: float, sizes: dict[str, int]
) -> pd.Series:
    """Verdict rule v2 (mirrors ``typetrace.verdict.decide``).

    ``equivalent_set`` only for a best design whose group has several member families (identical
    Latin outlines) and no rival design within ``eps``; a different design within ``eps`` makes
    the line ``approximate``; ``match`` needs D <= ``match_d`` and a single-family group.
    """
    out = []
    for d, ts, cj in zip(df.d, df.top_sim, df.cand_json, strict=True):
        if d + w * (1 - ts) > tau:
            out.append("unknown")
            continue
        c = sorted(json.loads(cj), key=lambda x: x["d"])
        riv = [x for x in c[1:] if x["group"] != c[0]["group"] and x["d"] - c[0]["d"] < eps]
        multi = sizes.get(c[0]["group"], 1) > 1
        if riv or d > match_d:
            out.append("approximate")
        else:
            out.append("equivalent_set" if multi else "match")
    return pd.Series(out)


def wilson_lb(k: int, n: int, z: float = 1.96) -> float:
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    return (c - z * ((p * (1 - p) + z * z / (4 * n)) / n) ** 0.5) / d


def per_verdict(df: pd.DataFrame, v: pd.Series) -> str:
    fam = df.fam_top1.astype(bool).values
    rows = []
    for lab in ("match", "equivalent_set", "approximate", "unknown"):
        m = (v == lab).values
        acc = f"{fam[m].mean():.3f}" if m.any() else "n/a"
        rows.append(f"| {lab} | {int(m.sum())} | {acc} |")
    return "| verdict | lines | family correct |\n|---|---|---|\n" + "\n".join(rows)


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
    sizes = group_sizes()
    print(
        "\nmatch_max_d sweep on synth-tune (equivalent_delta 0.02): match coverage vs precision\n"
    )
    print("| match_max_d | match lines | family precision | approximate | equivalent_set |")
    print("|---|---|---|---|---|")
    chosen_md, best_cov = 0.0, -1
    fam_a = a.fam_top1.astype(bool).values
    for md in (0.10, 0.15, 0.20, 0.25, 0.30, 0.40, 0.50, 0.60, 0.80, 1.0, 1.5, 2.0):
        v = verdicts(a, w, tau, md, 0.02, sizes)
        m = (v == "match").values
        prec = fam_a[m].mean() if m.any() else float("nan")
        print(
            f"| {md} | {int(m.sum())} | {prec:.3f} | {(v == 'approximate').sum()} | "
            f"{(v == 'equivalent_set').sum()} |"
        )
        lb = wilson_lb(int(fam_a[m].sum()), int(m.sum())) if m.any() else 0.0
        print(f"|  | Wilson 95% lower bound {lb:.3f} | | | |")
        if lb >= MIN_PRECISION and m.sum() > best_cov:
            chosen_md, best_cov = md, int(m.sum())
    print(
        f"\nchosen match_max_d = {chosen_md} (max match coverage whose Wilson 95% lower bound on family precision is >= {MIN_PRECISION}; the plain 95% rule alone would pick D <= 2.0, where val precision drops to 92.7%)"
    )
    print(
        "\nequivalent_delta sweep (approximate vs match split only; sets use identical-outline groups):\n"
    )
    print("| equivalent_delta | match | approximate | equivalent_set | set contains truth |")
    print("|---|---|---|---|---|")
    for eps in (0.0, 0.02, 0.05, 0.08, 0.10, 0.15, 0.20):
        v = verdicts(a, w, tau, chosen_md, eps, sizes)
        eq = (v == "equivalent_set").values
        print(
            f"| {eps} | {(v == 'match').sum()} | {(v == 'approximate').sum()} | {eq.sum()} | "
            f"{fam_a[eq].mean():.3f} |"
        )
    chosen_eps = next(
        (
            e
            for e in (0.0, 0.02, 0.05, 0.08, 0.10, 0.15, 0.20)
            if (lambda v: fam_a[(v == "equivalent_set").values].mean() >= 0.95)(
                verdicts(a, w, tau, chosen_md, e, sizes)
            )
        ),
        0.20,
    )
    print(f"\nchosen equivalent_delta = {chosen_eps} (smallest with containment >= 95%)")
    suites = [("synth-tune", a, "tune"), ("synth-unknown", u, "unknown")]
    val_path = ROOT / "data" / "results" / "research" / "baseline.parquet"
    if val_path.exists():  # READ-ONLY check: nothing above was tuned on it
        vv = pd.read_parquet(val_path)
        vv = vv[vv.ok].reset_index(drop=True)
        vv["top_sim"] = [json.loads(m)["top_sim"] for m in vv.meta_json]
        suites.insert(1, ("synth-val (read-only)", vv, "val"))
    for name, df, _ in suites:
        for tag, ww, tt, md in (
            ("before (placeholders)", 0.0, 0.40, 0.15),
            ("after", w, tau, chosen_md),
        ):
            v = verdicts(
                df,
                ww,
                tt,
                md,
                chosen_eps if tag == "after" else 0.02,
                sizes if tag == "after" else {},
            )
            print(f"\n{name} {tag}:\n")
            print(
                per_verdict(df, v) if name != "synth-unknown" else str(v.value_counts().to_dict())
            )
    print(
        json.dumps({"w": w, "tau": tau, "match_max_d": chosen_md, "equivalent_delta": chosen_eps})
    )


if __name__ == "__main__":
    main()
