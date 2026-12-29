"""Calibrate the verdict gates on synth-tune ONLY (M7.0 procedure; invariant 6).

Inputs are two per-line result files of the same engine variant, both from ``synth-tune``:

* ``--in-index``: the normal run (true family is in the index);
* ``--open-sim``: the leave-group-out run (``typetrace bench m4 --leave-group-out``), where each
  line's true equivalence group is removed from retrieval and the shortlist. Those lines behave
  like fonts the index does not hold, so the correct verdict is ``unknown``.

Selection rules (written in docs/plans/M7.0.md before any fit):

1. ``unknown <=> D + w * (1 - top_sim) > tau``. For each ``w`` in the grid, ``tau`` is the 97th
   percentile of in-index scores (in-index unknown <= 3%); pick the ``w`` with the highest
   simulated-open flag rate (ties: smaller ``w``).
2. ``match_max_d`` (amendment A1; the plain rule, in-index precision only, is vacuous because
   in-index tune precision never falls below the bound): the largest D whose *pooled* precision
   has a Wilson 95% lower bound >= 0.95. The pool is the in-index lines that would be ``match``
   plus the simulated-open lines that would be ``match`` (always wrong), the open lines weighted
   to the size of the in-index set (half of all queries out-of-index).
3. ``equivalent_delta``: smallest value whose equivalent sets contain the truth in >= 95% of lines.

No held-out-family, validation, gate or test result is read here (tests/test_split_guard.py).

  uv run --no-sync python scripts/calibrate_verdict.py --in-index tune-v01 --open-sim tune-v01-lgo
"""

from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
GRID_W = [0.0, 0.5, 1.0, 1.5, 2.0, 3.0, 4.0, 6.0, 8.0, 12.0, 16.0, 24.0]
TARGET_FPR = 0.03  # max share of in-index lines labelled unknown
MIN_PRECISION = 0.95  # lower bound on match family precision
MIN_CONTAINMENT = 0.95
EPS_GRID = [0.01, 0.02, 0.05, 0.1, 0.15, 0.2, 0.3, 0.5]
EPS_DEFAULT = 0.1  # used while choosing match_max_d


def load(path: Path) -> pd.DataFrame:
    df = pd.read_parquet(path)
    df = df[df.ok].reset_index(drop=True)
    df["top_sim"] = [json.loads(m)["top_sim"] for m in df.meta_json]
    return df


def group_sizes() -> dict[str, int]:
    """Member families per equivalence group (identical Latin outlines), from the index."""
    con = sqlite3.connect(f"file:{ROOT / 'data' / 'index' / 'meta.sqlite'}?mode=ro", uri=True)
    try:
        rows = con.execute("SELECT DISTINCT latin_group, slug FROM instances").fetchall()
    finally:
        con.close()
    sizes: dict[str, int] = {}
    for g, _slug in rows:
        sizes[g] = sizes.get(g, 0) + 1
    return sizes


def wilson_lb(k: int, n: int, z: float = 1.96) -> float:
    if n == 0:
        return 0.0
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    return (c - z * ((p * (1 - p) + z * z / (4 * n)) / n) ** 0.5) / d


def verdicts(
    df: pd.DataFrame, w: float, tau: float, match_d: float, eps: float, sizes: dict[str, int]
) -> pd.Series:
    """Verdict rule v2 (mirrors ``typetrace.verdict.decide``)."""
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


def calibrate(a: pd.DataFrame, o: pd.DataFrame, sizes: dict[str, int]) -> dict[str, object]:
    sa = {w: a.d.values + w * (1 - a.top_sim.values) for w in GRID_W}
    so = {w: o.d.values + w * (1 - o.top_sim.values) for w in GRID_W}
    grid = []
    for w in GRID_W:
        tau = float(np.quantile(sa[w], 1 - TARGET_FPR))
        grid.append(
            {
                "w": w,
                "tau": tau,
                "in_index_unknown": float((sa[w] > tau).mean()),
                "open_sim_unknown": float((so[w] > tau).mean()),
            }
        )
    best = max(grid, key=lambda g: (g["open_sim_unknown"], -g["w"]))
    w, tau = float(best["w"]), float(best["tau"])

    fam = a.fam_top1.astype(bool).values
    md_rows = []
    chosen_md = None
    for md in np.round(np.arange(0.05, 3.0001, 0.05), 2):
        v = verdicts(a, w, tau, float(md), EPS_DEFAULT, sizes)
        m = (v == "match").values
        k, n = int(fam[m].sum()), int(m.sum())
        lb = wilson_lb(k, n)
        vo = verdicts(o, w, tau, float(md), EPS_DEFAULT, sizes)
        n_open_match = int((vo == "match").sum())
        n_eff = n + n_open_match * len(a) / len(o)
        lb_pooled = wilson_lb(k, int(round(n_eff)))
        md_rows.append(
            {
                "match_max_d": float(md),
                "n_match": n,
                "precision": k / n if n else 0.0,
                "wilson_lb": lb,
                "open_sim_match": float((vo == "match").mean()),
                "pooled_precision": k / n_eff if n_eff else 0.0,
                "pooled_wilson_lb": lb_pooled,
            }
        )
        if n and lb_pooled >= MIN_PRECISION:
            chosen_md = float(md)
    if chosen_md is None:
        raise SystemExit("no match_max_d reaches the Wilson lower bound; stop and report")

    eps_rows = []
    chosen_eps = None
    for eps in EPS_GRID:
        v = verdicts(a, w, tau, chosen_md, eps, sizes)
        eq = (v == "equivalent_set").values
        cont = float(fam[eq].mean()) if eq.any() else 1.0
        eps_rows.append({"equivalent_delta": eps, "n_sets": int(eq.sum()), "containment": cont})
        if chosen_eps is None and cont >= MIN_CONTAINMENT:
            chosen_eps = eps
    chosen_eps = chosen_eps if chosen_eps is not None else EPS_GRID[0]

    va = verdicts(a, w, tau, chosen_md, chosen_eps, sizes)
    vo = verdicts(o, w, tau, chosen_md, chosen_eps, sizes)
    return {
        "unknown_sim_weight": w,
        "unknown_max_score": tau,
        "match_max_d": chosen_md,
        "equivalent_delta": chosen_eps,
        "n_in_index": len(a),
        "n_open_sim": len(o),
        "in_index_verdicts": va.value_counts().to_dict(),
        "open_sim_verdicts": vo.value_counts().to_dict(),
        "w_grid": grid,
        "match_d_grid": md_rows,
        "eps_grid": eps_rows,
    }


def table(rows: list[dict[str, float]], cols: list[str]) -> str:
    head = "| " + " | ".join(cols) + " |\n|" + "---|" * len(cols) + "\n"
    return head + "\n".join(
        "| "
        + " | ".join(f"{r[c]:.4g}" if isinstance(r[c], float) else str(r[c]) for c in cols)
        + " |"
        for r in rows
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--in-index", required=True, help="tune run name or parquet path")
    ap.add_argument("--open-sim", required=True, help="tune leave-group-out run name or path")
    ap.add_argument("--out", type=Path, default=None, help="write the result JSON here")
    args = ap.parse_args()

    def path(n: str) -> Path:
        p = Path(n)
        if p.exists():
            return p
        for d in ("m7", "m4"):
            q = ROOT / "data" / "results" / d / f"{n}.parquet"
            if q.exists():
                return q
        raise SystemExit(f"no such run: {n}")

    a, o = load(path(args.in_index)), load(path(args.open_sim))
    res = calibrate(a, o, group_sizes())
    print(f"in-index {len(a)} lines, simulated-open {len(o)} lines (synth-tune only)\n")
    print("unknown gate (tau = 97th percentile of in-index scores):\n")
    print(table(res["w_grid"], ["w", "tau", "in_index_unknown", "open_sim_unknown"]))  # type: ignore[arg-type]
    print("\nmatch_max_d sweep (w, tau fixed):\n")
    print(
        table(
            res["match_d_grid"],
            [
                "match_max_d",
                "n_match",
                "precision",
                "wilson_lb",
                "open_sim_match",
                "pooled_precision",
                "pooled_wilson_lb",
            ],
        )
    )  # type: ignore[arg-type]
    print("\nequivalent_delta sweep:\n")
    print(table(res["eps_grid"], ["equivalent_delta", "n_sets", "containment"]))  # type: ignore[arg-type]
    chosen = {
        k: res[k]
        for k in ("unknown_sim_weight", "unknown_max_score", "match_max_d", "equivalent_delta")
    }
    print("\nchosen:", json.dumps(chosen))
    print(
        "in-index verdicts:",
        res["in_index_verdicts"],
        "| simulated-open:",
        res["open_sim_verdicts"],
    )
    if args.out:
        args.out.write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
