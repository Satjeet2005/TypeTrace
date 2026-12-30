"""M7.3 arm R: fit the verdict gates jointly on synth-tune (simulated open set) and real-calib.

Pre-registered in docs/plans/M7.3.md ('Arm R'); the objective, constraints and grids below are the written ones.
Inputs are per-line results of ONE engine variant:
  --tune-in / --tune-open : synth-tune in-index run and its leave-group-out run (parquets of `bench m4`);
  --real-calib            : output of scripts/run_real_calib.py (real-calib part only).
This script reads no other real split part, no gate set. Listed in REAL_CALIB_PLANS.

  uv run --no-sync python scripts/calibrate_verdict_real.py --tune-in P --tune-open P --real-calib P --out J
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
MD_GRID = np.round(np.arange(0.05, 3.0001, 0.05), 2)
EPS_GRID = [0.01, 0.02, 0.05, 0.1, 0.15, 0.2, 0.3, 0.5]
TAU_LEVELS = np.round(np.arange(0.50, 0.9991, 0.005), 3)
MAX_FALSE_MATCH = 0.010  # per source
MIN_MATCH_PRECISION = 0.98  # near-duplicate-aware, in-index (tune pooled)
MIN_LIKELY_PRECISION = 0.90  # "Likely match" = approximate with no rival, in-index
MAX_UNKNOWN_RISE = 0.03  # in-index unknown vs the M7.1 thresholds on the same lines
M71 = {"w": 12.0, "tau": 5.181447993371584, "md": 0.2, "eps": 0.1}
DELTA_GRID = [0.1, 0.25, 0.5, 1.0, 1.5, 2.0, 3.0]


def group_sizes() -> dict[str, int]:
    con = sqlite3.connect(f"file:{ROOT / 'data' / 'index' / 'meta.sqlite'}?mode=ro", uri=True)
    try:
        rows = con.execute("SELECT DISTINCT latin_group, slug FROM instances").fetchall()
    finally:
        con.close()
    sizes: dict[str, int] = {}
    for g, _s in rows:
        sizes[g] = sizes.get(g, 0) + 1
    return sizes


def near_dup_map() -> dict[str, frozenset[str]]:
    sets = json.loads((ROOT / "data/index/near_dups.json").read_text())["sets"]
    return {g: frozenset(s) for s in sets for g in s}


class Lines:
    """Vectorised per-line verdict inputs of one source."""

    def __init__(
        self,
        df: pd.DataFrame,
        kind: str,
        truth: pd.Series,
        weight: np.ndarray,
        tag: pd.Series | None = None,
    ) -> None:
        nd, sizes = near_dup_map(), group_sizes()
        self.kind = kind  # "in" (truth in the index) or "out"
        self.tag = np.array(tag if tag is not None else [""] * len(df))
        self.in_top3 = np.zeros(
            len(df), bool
        )  # truth (or near-dup) among the first 3 distinct designs
        n = len(df)
        self.d = df.d.to_numpy(float).copy()
        self.sim = df.top_sim.to_numpy(float).copy()
        self.w = weight / weight.sum() * n  # mean-preserving per-line weights
        self.rivgap = np.full(n, np.inf)  # nearest rival that is a different design (not near-dup)
        self.ndgap = np.full(n, np.inf)  # nearest rival that is a near-duplicate of the best
        self.multi = np.zeros(n, bool)
        self.top1 = np.zeros(n, bool)  # plain top-1 design correct
        self.top1_nd = np.zeros(n, bool)  # correct up to near-duplicates
        self.truth_gap = np.full(
            n, np.inf
        )  # D gap of the truth design (or a near-duplicate) to the best
        for i, (cj, tr, pg) in enumerate(zip(df.cand_json, truth, df.pred_group, strict=True)):
            c = sorted(json.loads(cj), key=lambda x: x["d"])
            if not c:  # engine returned no candidate: always `unknown`
                self.d[i], self.sim[i] = 1e9, 0.0
                continue
            g0 = c[0]["group"]
            firsts: list[str] = []
            for x in c:
                if x["group"] not in firsts:
                    firsts.append(x["group"])
            self.in_top3[i] = any(g == tr or tr in nd.get(g, frozenset()) for g in firsts[:3])
            ndset = nd.get(g0, frozenset())
            self.multi[i] = sizes.get(g0, 1) > 1
            for x in c[1:]:
                if x["group"] == g0:
                    continue
                gap = x["d"] - c[0]["d"]
                if x["group"] in ndset:
                    self.ndgap[i] = min(self.ndgap[i], gap)
                else:
                    self.rivgap[i] = min(self.rivgap[i], gap)
            self.top1[i] = pg == tr
            self.top1_nd[i] = pg == tr or tr in nd.get(pg, frozenset())
            for x in c:  # gap of the truth (or a near-duplicate of it) to the best candidate
                if x["group"] == tr or tr in nd.get(x["group"], frozenset()):
                    self.truth_gap[i] = min(self.truth_gap[i], x["d"] - c[0]["d"])

    def verdict(self, wt: float, tau: float, md: float, eps: float) -> np.ndarray:
        """0 unknown, 1 match, 2 equivalent_set, 3 approximate (arm D rule: near-dup rivals pooled)."""
        s = self.d + wt * (1 - self.sim)
        v = np.full(len(self.d), 3)
        riv = self.rivgap < eps
        eqv = (self.multi | (self.ndgap < eps)) & ~riv & (self.d <= md)
        v[eqv] = 2
        v[~riv & (self.d <= md) & ~eqv] = 1
        v[s > tau] = 0
        return v


def wmean(x: np.ndarray, w: np.ndarray, m: np.ndarray) -> float:
    return float((x * w)[m].sum() / w[m].sum()) if w[m].sum() > 0 else 0.0


def evaluate(
    src: dict[str, Lines], wt: float, tau: float, md: float, eps: float
) -> dict[str, float]:
    out: dict[str, float] = {}
    for name, L in src.items():
        v = L.verdict(wt, tau, md, eps)
        if L.kind == "in":
            ok = L.top1
            out[f"{name}.E_in"] = wmean(v == 0, L.w, ok)
            out[f"{name}.unknown"] = wmean(v == 0, L.w, np.ones_like(ok))
            out[f"{name}.match_share"] = wmean(v == 1, L.w, np.ones_like(ok))
            m = v == 1
            out[f"{name}.match_n"] = float(m.sum())
            out[f"{name}.match_prec_nd"] = wmean(L.top1_nd, L.w, m) if m.any() else 1.0
            lk = (v == 3) & (L.rivgap >= eps) & (L.ndgap >= 0)  # approximate, no rival
            out[f"{name}.likely_n"] = float(lk.sum())
            out[f"{name}.likely_prec"] = wmean(L.top1_nd, L.w, lk) if lk.any() else 1.0
        else:
            out[f"{name}.E_out"] = wmean(v != 0, L.w, np.ones(len(v), bool))
            out[f"{name}.false_match"] = wmean(v == 1, L.w, np.ones(len(v), bool))
            out[f"{name}.false_match_nd"] = wmean((v == 1) & ~L.top1_nd, L.w, np.ones(len(v), bool))
            out[f"{name}.false_match_n"] = float((v == 1).sum())
            out[f"{name}.false_match_nd_n"] = float(((v == 1) & ~L.top1_nd).sum())
    return out


def objective(r: dict[str, float]) -> float:
    sim = 0.5 * r["tune_in.E_in"] + 0.5 * r["tune_open.E_out"]
    real = 0.5 * r["real_in.E_in"] + 0.5 * r["real_out.E_out"]
    return 0.5 * sim + 0.5 * real


def feasible(r: dict[str, float], base_unknown: float) -> bool:
    return (
        r["tune_open.false_match"] <= MAX_FALSE_MATCH
        and r["real_out.false_match"] <= MAX_FALSE_MATCH
        and r["tune_in.match_prec_nd"] >= MIN_MATCH_PRECISION
        and r["tune_in.likely_prec"] >= MIN_LIKELY_PRECISION
        and r["tune_in.unknown"] <= base_unknown + MAX_UNKNOWN_RISE
    )


def load_tune(p: Path) -> pd.DataFrame:
    df = pd.read_parquet(p)
    df = df[df.ok.fillna(False).astype(bool)].reset_index(drop=True)
    df["top_sim"] = [json.loads(m)["top_sim"] for m in df.meta_json]
    return df


def build_sources(a: argparse.Namespace) -> dict[str, Lines]:
    ti, to = load_tune(a.tune_in), load_tune(a.tune_open)
    rc = pd.read_parquet(a.real_calib)
    ok = rc.ok.fillna(False).astype(bool)
    keep = ok | (rc.verdict.fillna("") == "unknown")  # no candidate at all is an `unknown` answer
    rc = rc[keep].reset_index(drop=True)
    noc = ~rc.ok.fillna(False).astype(bool)
    rc["top_sim"] = [
        0.0 if bad else json.loads(m)["top_sim"] for m, bad in zip(rc.meta_json, noc, strict=True)
    ]
    rc["cand_json"] = ["[]" if bad else c for c, bad in zip(rc.cand_json, noc, strict=True)]
    rc["d"] = rc.d.fillna(1e9)
    rc["pred_group"] = rc.pred_group.fillna("")
    rin = rc[rc.scls.isin(["in_index", "system_twin"])].reset_index(drop=True)
    rout = rc[rc.scls == "out_of_index"].reset_index(drop=True)

    def page_w(d: pd.DataFrame) -> np.ndarray:
        cl = d.cluster.astype(str)
        return (1.0 / cl.map(cl.value_counts())).to_numpy(float)

    one = lambda d: np.ones(len(d))  # noqa: E731
    return {
        "tune_in": Lines(ti, "in", ti.true_group, one(ti)),
        "tune_open": Lines(to, "out", to.true_group, one(to)),
        "real_in": Lines(rin, "in", rin.tgroup, page_w(rin), rin.scls),
        "real_out": Lines(rout, "out", rout.tgroup, page_w(rout)),
    }


MD_GRID_R2 = np.round(np.arange(0.02, 0.4001, 0.02), 2)
EPS_R2 = 0.10
EPS_GRID_R2 = [0.01, 0.02, 0.05, 0.1, 0.15, 0.2, 0.3, 0.5]
ARM_R = {
    "w": 8.0,
    "tau": 3.2875161305664062,
    "md": 0.05,
    "eps": 0.01,
}  # fitted by arm R (not refitted)


def feasible_r2(r: dict[str, float], base_unknown: float, base_share: float) -> bool:
    return (
        r["tune_open.false_match_nd"] <= MAX_FALSE_MATCH
        and r["real_out.false_match_nd"] <= MAX_FALSE_MATCH
        and r["tune_in.match_prec_nd"] >= MIN_MATCH_PRECISION
        and r["tune_in.likely_prec"] >= MIN_LIKELY_PRECISION
        and r["tune_in.unknown"] <= base_unknown + MAX_UNKNOWN_RISE
        and r["real_in.match_share"] >= 0.9 * base_share
    )


def fit_r2(src: dict[str, Lines], eps_override: float | None = None) -> dict[str, object]:
    base = evaluate(src, M71["w"], M71["tau"], M71["md"], M71["eps"])
    base_unknown, base_share = base["tune_in.unknown"], base["real_in.match_share"]
    ti = src["tune_in"]
    cont = {e: float((ti.truth_gap < e).mean()) for e in EPS_GRID_R2}
    eps = EPS_R2  # fixed by the 2026-12-30 amendment (M7.0 / M7.1 value)
    if eps_override is not None:
        eps = eps_override
    pool = np.concatenate([ti.d, src["real_in"].d])
    pool_sim = np.concatenate([ti.sim, src["real_in"].sim])
    best = None
    n_points = 0
    for wt in GRID_W:
        scores = pool + wt * (1 - pool_sim)
        for tau in np.unique(np.quantile(scores, TAU_LEVELS)):
            feas = []
            for md in MD_GRID_R2:
                r = evaluate(src, wt, float(tau), float(md), eps)
                if feasible_r2(r, base_unknown, base_share):
                    feas.append((float(md), r))
            if not feas:
                continue
            n_points += 1
            j = objective(feas[0][1])  # J does not depend on md or eps
            if best is None or (j, wt) < (best[0], best[1]):
                best = (j, wt, float(tau), feas)
    res: dict[str, object] = {
        "containment": cont,
        "equivalent_delta": eps,
        "n_wtau_feasible": n_points,
        "m71_metrics": base,
        "m71_objective": objective(base),
        "armR_metrics": evaluate(src, ARM_R["w"], ARM_R["tau"], ARM_R["md"], ARM_R["eps"]),
    }
    res["armR_objective"] = objective(res["armR_metrics"])  # type: ignore[arg-type]
    if best is None:
        res["status"] = "no feasible point: stop and report (invariant 8)"
        return res
    j, wt, tau, feas = best
    md, r = max(feas, key=lambda x: x[0])
    edge = md in (float(MD_GRID_R2[0]), float(MD_GRID_R2[-1])) or eps in (
        EPS_GRID_R2[0],
        EPS_GRID_R2[-1],
    )
    res.update(
        status="optimum on a grid edge: report and stop" if edge else "ok",
        objective=j, w=wt, tau=tau, match_max_d=md, feasible_md=[x[0] for x in feas], metrics=r,
    )  # fmt: skip
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--diagnose-unknown", action="store_true")
    ap.add_argument("--arm", default="r", choices=["r", "r2"])
    ap.add_argument(
        "--eps-override", type=float, default=None, help="diagnostic, not pre-registered"
    )
    ap.add_argument("--tune-in", type=Path, required=True)
    ap.add_argument("--tune-open", type=Path, required=True)
    ap.add_argument("--real-calib", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    src = build_sources(a)
    print({k: len(v.d) for k, v in src.items()})
    if a.diagnose_unknown:
        r2 = json.loads(a.out.read_text())
        diagnose(src, M71, "M7.1")
        diagnose(src, ARM_R, "arm R")
        diagnose(
            src,
            {"w": r2["w"], "tau": r2["tau"], "md": r2["match_max_d"], "eps": EPS_R2},
            "R2 (amended)",
        )
        return
    if a.arm == "r2":
        res2 = fit_r2(src, a.eps_override)
        a.out.write_text(json.dumps(res2, indent=1, sort_keys=True))
        print(json.dumps({k: v for k, v in res2.items() if "metrics" not in k}, indent=1))
        return
    base = evaluate(src, M71["w"], M71["tau"], M71["md"], M71["eps"])
    base_unknown = base["tune_in.unknown"]
    pool = np.concatenate([src["tune_in"].d, src["real_in"].d])
    pool_sim = np.concatenate([src["tune_in"].sim, src["real_in"].sim])
    best: tuple[float, dict[str, float], tuple[float, float, float, float]] | None = None
    n_feasible = 0
    for wt in GRID_W:
        scores = pool + wt * (1 - pool_sim)
        for tau in np.unique(np.quantile(scores, TAU_LEVELS)):
            for md in MD_GRID:
                for eps in EPS_GRID:
                    r = evaluate(src, wt, float(tau), float(md), eps)
                    if not feasible(r, base_unknown):
                        continue
                    n_feasible += 1
                    j = objective(r)
                    key = (j, wt, md)  # J is an error: minimise; ties: smaller w, smaller cap
                    if best is None or key < (best[0], best[2][0], best[2][2]):
                        best = (j, r, (wt, float(tau), float(md), eps))
    res: dict[str, object] = {
        "n_feasible": n_feasible,
        "m71_objective": objective(base),
        "m71_metrics": base,
        "m71_feasible": feasible(base, base_unknown),
    }
    if best is None:
        res["status"] = "no feasible point: stop and report (invariant 8)"
    else:
        j, r, (wt, tau, md, eps) = best
        res.update(
            status="ok", objective=j, w=wt, tau=tau, match_max_d=md, equivalent_delta=eps, metrics=r
        )
        res["delta_ood"] = fit_delta_ood(src, wt, tau, md, eps)
    a.out.write_text(json.dumps(res, indent=1, sort_keys=True))
    print(
        json.dumps({k: v for k, v in res.items() if k not in ("metrics", "m71_metrics")}, indent=1)
    )


def fit_delta_ood(src: dict[str, Lines], wt: float, tau: float, md: float, eps: float) -> object:
    """Smallest delta (product rule) with >= 60% of out-of-index and <= 25% of in-index
    approximate-with-rival lines inside the band tau-delta <= score <= tau; sources equal weight."""
    sel = {}
    for name, L in src.items():
        v = L.verdict(wt, tau, md, eps)
        s = L.d + wt * (1 - L.sim)
        sel[name] = (v == 3) & (L.rivgap < eps), s
    for delta in DELTA_GRID:

        def share(name: str, d: float = delta) -> float:
            m, s = sel[name]
            L = src[name]
            return wmean((s >= tau - d) & (s <= tau), L.w, m) if m.any() else 0.0

        a_out = 0.5 * share("tune_open") + 0.5 * share("real_out")
        a_in = 0.5 * share("tune_in") + 0.5 * share("real_in")
        if a_out >= 0.60 and a_in <= 0.25:
            return {"delta_ood": delta, "out_share": a_out, "in_share": a_in}
    return {"delta_ood": None, "note": "no feasible delta: the band is dropped and reported"}


def diagnose(src: dict[str, Lines], params: dict[str, float], title: str) -> None:
    """Reconcile in-index `unknown` definitions and the soft-cost check (calibration data only)."""
    print(
        f"\n## {title}: w {params['w']} tau {params['tau']:.3f} cap {params['md']} eps {params['eps']}"
    )
    for name in ("tune_in", "real_in"):
        L = src[name]
        v = L.verdict(params["w"], params["tau"], params["md"], params["eps"])
        subsets = {"all rows": np.ones(len(v), bool)}
        if name == "real_in":
            subsets = {
                "in_index + system_twin": np.ones(len(v), bool),
                "in_index only": L.tag == "in_index",
                "system_twin only": L.tag == "system_twin",
            }
        for sname, m in subsets.items():
            for den_name, den in (("all lines", m), ("top-1-correct lines", m & L.top1)):
                if den.sum() == 0:
                    continue
                raw = float((v == 0)[den].mean())
                pw = wmean(v == 0, L.w, den)
                print(
                    f"{name:8s} {sname:24s} {den_name:20s} n={int(den.sum()):4d} unknown raw {raw:.3f} page-weighted {pw:.3f}"
                )
        # soft cost: among unknown lines, is the true design the top / top-3 'closest alternative'?
        u = v == 0
        has = u & (L.d < 1e8)  # lines that carry a candidate list
        print(
            f"{name:8s} soft cost: {int(u.sum())} unknown lines, {int(has.sum())} with candidates; true design (group-aware, "
            f"near-dup-aware) is the top alternative in {float(L.top1_nd[has].mean()):.3f} "
            f"(strict group {float(L.top1[has].mean()):.3f}), in the top 3 in {float(L.in_top3[has].mean()):.3f}; "
            f"page-weighted top-1 {wmean(L.top1_nd, L.w, has):.3f}, top-3 {wmean(L.in_top3, L.w, has):.3f}"
        )


if __name__ == "__main__":
    main()
