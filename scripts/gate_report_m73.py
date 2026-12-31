"""M7.3 gate report: M7.1 (v03) vs the R2b engine (v04) on the gate-only sets (reads gate RUN results; fits nothing).

uv run --no-sync python scripts/gate_report_m73.py --out docs/reports/M7.3-gates.md
Also writes docs/reports/verdict-tiers.json (measured precision per verdict tier, Wilson 95%).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import binomtest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from bench.compare import paired  # noqa: E402

R71, R73 = ROOT / "data/results/m71", ROOT / "data/results/m73"
EPS = 0.10  # configs/default.toml verdict.equivalent_delta (unchanged since M7.1)


def load(tag: str, suite: str) -> pd.DataFrame:
    return pd.read_parquet((R71 if tag == "v03" else R73) / f"{tag}-{suite}.parquet")


def fam(d: pd.DataFrame) -> pd.Series:  # type: ignore[type-arg]
    return d.fam_top1.fillna(False).astype(bool)


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / d
    return (c - h, c + h)


def mc(a: pd.Series, b: pd.Series) -> tuple[int, int, float]:  # type: ignore[type-arg]
    g, ls = int((~a & b).sum()), int((a & ~b).sum())
    return g, ls, (binomtest(min(g, ls), g + ls, 0.5).pvalue if g + ls else 1.0)


def nd_sets() -> dict[str, frozenset[str]]:
    sets = json.loads((ROOT / "data/index/near_dups.json").read_text())["sets"]
    return {g: frozenset(s) for s in sets for g in s}


def tier(row: pd.Series) -> str:  # type: ignore[type-arg]
    """match / likely_match / best_guess / equivalent_set / unknown, as the UI derives them (top 5 candidates)."""
    v = row.verdict
    if v != "approximate":
        return str(v)
    c = sorted(json.loads(row.cand_json), key=lambda x: x["d"])[:5]
    seen = {c[0]["group"]}
    riv = [
        x
        for x in c[1:]
        if x["group"] not in seen and not seen.add(x["group"]) and x["d"] - c[0]["d"] < EPS
    ]  # type: ignore[func-returns-value]
    return "best_guess" if riv else "likely_match"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=ROOT / "docs/reports/M7.3-gates.md")
    a = ap.parse_args()
    nd = nd_sets()
    V = {t: load(t, "val2") for t in ("v03", "v04")}
    U = {t: load(t, "unknown2") for t in ("v03", "v04")}
    S = {t: load(t, "short2") for t in ("v03", "v04")}
    L = ["# M7.3 gate numbers: M7.1 (v03) vs arm R2b (v04), one read per gate set\n"]

    def tops(d: pd.DataFrame) -> tuple[pd.Series, pd.Series]:  # type: ignore[type-arg]
        near = pd.Series(
            [
                bool(p) and (p == t or t in nd.get(p, frozenset()))
                for p, t in zip(d.pred_group, d.true_group, strict=True)
            ],
            index=d.index,
        )
        return fam(d), near

    m = {t: d.verdict == "match" for t, d in V.items()}
    prec = {
        t: (fam(d)[m[t]].mean(), tops(d)[1][m[t]].mean(), int(m[t].sum())) for t, d in V.items()
    }
    unk_in = {t: (d.verdict == "unknown").mean() for t, d in V.items()}
    fmatch = {t: (d.verdict == "match").mean() for t, d in U.items()}
    cu = {t: (d.verdict == "unknown").mean() for t, d in U.items()}
    # near-duplicate-aware false match on unknown2: a match on a near-duplicate of the removed design is not false
    nd_fm = {t: float(((d.verdict == "match") & ~tops(d)[1]).mean()) for t, d in U.items()}
    top = {t: tops(d) for t, d in V.items()}
    g_top = mc(top["v03"][0], top["v04"][0])
    rows = paired(V["v03"], V["v04"])
    drops = [f"{r[0]}/{r[1]}" for r in rows if r[6] > r[5] and r[7] < 0.05]
    share = {t: (d.verdict == "match").mean() for t, d in V.items()}
    L += [
        "## Adoption rules (b), hygiene on the gate sets (docs/plans/M7.3.md)\n",
        "| rule | met | value |",
        "|---|---|---|",
        f"| match precision >= 0.98 (group / near-duplicate-aware, n) | {'yes' if prec['v04'][1] >= 0.98 else '**NO**'} | {prec['v04'][0]:.3f} / {prec['v04'][1]:.3f}, n {prec['v04'][2]} (M7.1 {prec['v03'][0]:.3f} / {prec['v03'][1]:.3f}) |",
        f"| unknown2 false match <= M7.1 | {'yes' if fmatch['v04'] <= fmatch['v03'] else '**NO**'} | plain {fmatch['v04']:.3f} (M7.1 {fmatch['v03']:.3f}); near-duplicate-aware {nd_fm['v04']:.3f} (M7.1 {nd_fm['v03']:.3f}) |",
        f"| val2 in-index unknown <= M7.1 + 3 pt | {'yes' if unk_in['v04'] <= unk_in['v03'] + 0.03 else '**NO**'} | {unk_in['v03']:.3f} -> {unk_in['v04']:.3f} |",
        f"| no significant per-slice drop | {'yes' if not drops else '**NO**'} | {', '.join(drops) or 'none'} |",
        f"| top-1 unchanged (verdict-only change; strict group) | {'yes' if g_top[0] == g_top[1] else 'differs'} | {top['v03'][0].mean():.3f} -> {top['v04'][0].mean():.3f} (gained {g_top[0]} lost {g_top[1]}); near-duplicate-aware {top['v04'][1].mean():.3f} |",
        f"| plan section 3: false match <= M7.1 + 1 pt; correct-unknown >= M7.1 - 1 pt | {'yes' if fmatch['v04'] <= fmatch['v03'] + 0.01 and cu['v04'] >= cu['v03'] - 0.01 else '**NO**'} | false match {fmatch['v04']:.3f}; correct unknown {cu['v03']:.3f} -> {cu['v04']:.3f} |",
        f"| plan section 3: match share on val2 >= 0.608 or a stated reason | {'yes' if share['v04'] >= 0.608 else 'reason needed'} | {share['v03']:.3f} -> {share['v04']:.3f} |",
        "| latency | not part of this report | |\n",
    ]
    L += [
        "## Verdict shares\n",
        "| set | match | equivalent_set | approximate | unknown |",
        "|---|---|---|---|---|",
    ]
    for nm, d in (
        ("val2 M7.1", V["v03"]),
        ("val2 R2b", V["v04"]),
        ("unknown2 M7.1", U["v03"]),
        ("unknown2 R2b", U["v04"]),
    ):
        v = d.verdict.fillna("none").value_counts(normalize=True)
        L.append(
            f"| {nm} | "
            + " | ".join(
                f"{v.get(k, 0):.3f}" for k in ("match", "equivalent_set", "approximate", "unknown")
            )
            + " |"
        )
    # short2 slice
    s1 = {t: fam(d[d.len_bucket.astype(str) == "1-3"]).mean() for t, d in S.items()}
    gs = mc(
        fam(S["v03"][S["v03"].len_bucket.astype(str) == "1-3"]),
        fam(S["v04"][S["v04"].len_bucket.astype(str) == "1-3"]),
    )
    L += [
        f"\nshort2 1-3 char top-1: {s1['v03']:.3f} -> {s1['v04']:.3f} (gained {gs[0]} lost {gs[1]}, p {gs[2]:.3f}).\n"
    ]
    # tiers on val2 (measured precision, Wilson 95%)
    d4 = V["v04"].copy()
    d4["tier"] = d4.apply(tier, axis=1)
    out: dict[str, dict[str, float]] = {}
    L += [
        "## Tier precision on val2 (top-1 design correct, group-aware), R2b\n",
        "| tier | lines | precision | 95% interval |",
        "|---|---|---|---|",
    ]
    for key in ("match", "likely_match", "best_guess"):
        sub = d4[d4.tier == key]
        k, n = int(fam(sub).sum()), len(sub)
        lo, hi = wilson(k, n)
        if n:
            out[key] = {"n": n, "precision": k / n, "lo": lo, "hi": hi}
        L.append(f"| {key} | {n} | {k / n if n else float('nan'):.3f} | [{lo:.3f}, {hi:.3f}] |")
    bg = d4[d4.tier == "best_guess"]
    inset = (
        np.mean(
            [
                any(
                    g == t or t in nd.get(g, frozenset())
                    for g in {
                        x["group"]
                        for x in sorted(json.loads(cj), key=lambda x: x["d"])[:5]
                        if x["d"] - sorted(json.loads(cj), key=lambda x: x["d"])[0]["d"] < EPS
                    }
                )
                for cj, t in zip(bg.cand_json, bg.true_group, strict=True)
            ]
        )
        if len(bg)
        else float("nan")
    )
    L.append(
        f"\n'Best guess' truth inside the shown set (best + every rival within {EPS}): {inset:.3f} (n {len(bg)}).\n"
    )
    (ROOT / "docs/reports/verdict-tiers.json").write_text(
        json.dumps(out, indent=1, sort_keys=True) + "\n"
    )
    # Open Sans / Noto chain row
    chain = next((s for s in nd.values() if "opensans" in s), frozenset())
    L += ["## Open Sans / Noto chain (near-duplicate set containing `opensans`)\n"]
    for nm, d in (("val2", V["v04"]), ("unknown2", U["v04"])):
        inch = d.pred_group.isin(chain)
        eq = d[inch & (d.verdict == "equivalent_set")]
        wrong_open = len(eq) if nm == "unknown2" else int((~tops(eq)[1]).sum())
        L.append(
            f"* {nm}: {int(inch.sum())} lines answered inside the chain, {len(eq)} labelled `equivalent_set`, of which "
            f"{wrong_open} are wrong ({'removed design is not in the index: any set claim is wrong' if nm == 'unknown2' else 'truth not in the chain'})."
        )
    for tag, nm in (("v03", "M7.1"), ("v04", "R2b")):
        d = V[tag]
        inch = d.true_group.isin(chain)
        L.append(
            f"* val2 {nm}: truth in the chain on {int(inch.sum())} lines; top-1 near-duplicate-aware {tops(d[inch])[1].mean():.3f}, strict {fam(d[inch]).mean():.3f}."
        )
    # paired per slice
    L += [
        "\n## Paired M7.1 -> R2b (val2)\n",
        "| bucket | metric | n | before | after | gained | lost | p | note |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        L.append(
            "| "
            + " | ".join(str(x) for x in r[:8])
            + f" | {'SIGNIFICANT DROP' if (r[6] > r[5] and r[7] < 0.05) else r[8]} |"
        )
    a.out.write_text("\n".join(L) + "\n")
    print("\n".join(L[:20]))


if __name__ == "__main__":
    main()
