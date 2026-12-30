"""M7.1 gate report: v0.1 / M7.0 / M7.1 on the gate sets (reads gate RUN results; fits nothing).

uv run --no-sync python scripts/gate_report_m71.py --out docs/reports/M7.1-gates.md
"""

from __future__ import annotations

import argparse
import sys
from itertools import pairwise
from pathlib import Path

import pandas as pd
from scipy.stats import binomtest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from bench.compare import paired  # noqa: E402

R7, R71 = ROOT / "data/results/m7", ROOT / "data/results/m71"


def load(name: str) -> pd.DataFrame:
    return pd.read_parquet((R71 if name.startswith("v03") else R7) / f"{name}.parquet")


def fam(d: pd.DataFrame) -> pd.Series:  # type: ignore[type-arg]
    return d.fam_top1.fillna(False).astype(bool)


def mc(a: pd.Series, b: pd.Series) -> tuple[int, int, float]:  # type: ignore[type-arg]
    g, ls = int((~a & b).sum()), int((a & ~b).sum())
    return g, ls, (binomtest(min(g, ls), g + ls, 0.5).pvalue if g + ls else 1.0)


def shares(d: pd.DataFrame) -> str:
    v = d.verdict.fillna("none").value_counts(normalize=True)
    return " / ".join(
        f"{k} {v.get(k, 0):.3f}" for k in ("match", "equivalent_set", "approximate", "unknown")
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=ROOT / "docs/reports/M7.1-gates.md")
    a = ap.parse_args()
    s = {t: load(f"{t}-short2") for t in ("v01", "v02", "v03")}
    v = {t: load(f"{t}-val2") for t in ("v01", "v02", "v03")}
    u = {t: load(f"{t}-unknown2") for t in ("v01", "v02", "v03")}
    L = [
        "# M7.1 gate numbers (one read per gate set; v0.1 = clean baseline, M7.0 = v02, M7.1 = v03)\n"
    ]

    sl = {t: d[d.len_bucket.astype(str) == "1-3"] for t, d in s.items()}
    g1 = mc(fam(sl["v01"]), fam(sl["v03"]))
    g1b = mc(fam(sl["v02"]), fam(sl["v03"]))
    t1 = {t: fam(d).mean() for t, d in sl.items()}
    top = {t: fam(d).mean() for t, d in v.items()}
    g2 = mc(fam(v["v02"]), fam(v["v03"]))
    m3 = v["v03"].verdict == "match"
    prec = fam(v["v03"])[m3].mean()
    fm = {t: (d.verdict == "match").mean() for t, d in u.items()}
    cu = {t: (d.verdict == "unknown").mean() for t, d in u.items()}
    rows = paired(v["v02"], v["v03"])
    drops = [f"{r[0]}/{r[1]}" for r in rows if r[6] > r[5] and r[7] < 0.05]
    gates = [
        (
            "G1 short2 1-3 char top-1: v0.1 -> M7.1 >= +5 pt, p < 0.05",
            t1["v03"] - t1["v01"] >= 0.05 and g1[2] < 0.05,
            f"{t1['v01']:.3f} -> {t1['v03']:.3f} ({(t1['v03'] - t1['v01']) * 100:+.1f} pt), gained {g1[0]} lost {g1[1]}, p {g1[2]:.4f}",
        ),
        (
            "G2 val2 top-1 >= M7.0 + 1.2 pt, paired not negative",
            top["v03"] >= top["v02"] + 0.012 and g2[0] >= g2[1],
            f"{top['v02']:.3f} -> {top['v03']:.3f}, gained {g2[0]} lost {g2[1]}, p {g2[2]:.3f}",
        ),
        (
            "G3 false match <= 0.020 and correct-unknown >= 0.673",
            fm["v03"] <= 0.020 and cu["v03"] >= 0.673,
            f"false match {fm['v03']:.3f}, correct unknown {cu['v03']:.3f}",
        ),
        (
            "G4 in-index match precision >= 0.98",
            prec >= 0.98,
            f"{prec:.3f} ({int(fam(v['v03'])[m3].sum())}/{int(m3.sum())})",
        ),
        ("G5 no significant per-slice drop vs M7.0", not drops, ", ".join(drops) or "none"),
    ]
    L += [
        "## Gates (G6 latency and G7 hygiene are in the report)\n",
        "| gate | met | value |",
        "|---|---|---|",
    ]
    L += [f"| {g} | {'yes' if ok else '**NO**'} | {x} |" for g, ok, x in gates]
    L += ["\n## Top-1 and verdict shares\n", "| set | v0.1 | M7.0 | M7.1 |", "|---|---|---|---|"]
    L.append(f"| val2 family top-1 | {top['v01']:.3f} | {top['v02']:.3f} | {top['v03']:.3f} |")
    L.append(f"| short2 1-3 char top-1 | {t1['v01']:.3f} | {t1['v02']:.3f} | {t1['v03']:.3f} |")
    L.append(
        f"| short2 all-length top-1 | {fam(s['v01']).mean():.3f} | {fam(s['v02']).mean():.3f} | {fam(s['v03']).mean():.3f} |"
    )
    L.append(f"| unknown2 false match | {fm['v01']:.3f} | {fm['v02']:.3f} | {fm['v03']:.3f} |")
    L.append(f"| unknown2 correct unknown | {cu['v01']:.3f} | {cu['v02']:.3f} | {cu['v03']:.3f} |")
    L.append(f"\nShort2 1-3 char M7.0 -> M7.1: gained {g1b[0]} lost {g1b[1]} p {g1b[2]:.4f}.\n")
    L += ["Verdict shares on val2 (match / equivalent_set / approximate / unknown):\n"]
    L += [f"* {n}: {shares(v[t])}" for n, t in (("v0.1", "v01"), ("M7.0", "v02"), ("M7.1", "v03"))]
    L += ["\nVerdict shares on unknown2:\n"]
    L += [f"* {n}: {shares(u[t])}" for n, t in (("v0.1", "v01"), ("M7.0", "v02"), ("M7.1", "v03"))]
    for name, a0, b0 in (
        ("M7.0 -> M7.1 (val2)", v["v02"], v["v03"]),
        ("v0.1 -> M7.1 (val2)", v["v01"], v["v03"]),
    ):
        L += [
            f"\n## Paired {name}\n",
            "| bucket | metric | n | before | after | gained | lost | p | note |",
            "|---|---|---|---|---|---|---|---|---|",
        ]
        for r in paired(a0, b0):
            note = "SIGNIFICANT DROP" if (r[6] > r[5] and r[7] < 0.05) else r[8]
            L.append("| " + " | ".join(str(x) for x in r[:8]) + f" | {note} |")
    ap_ = v["v03"][v["v03"].verdict == "approximate"]
    L += ["\n## Top-1 family precision inside the `approximate` band (M7.1, val2, by D)\n",
          "| D bucket | lines | top-1 correct | precision |", "|---|---|---|---|"]  # fmt: skip
    edges = [0.0, 0.1, 0.2, 0.35, 0.6, 1.0, 99.0]
    for lo, hi in pairwise(edges):
        sub = ap_[(ap_.d >= lo) & (ap_.d < hi)]
        if len(sub):
            L.append(
                f"| {lo:g} - {hi if hi < 99 else 'inf'} | {len(sub)} | {int(fam(sub).sum())} | {fam(sub).mean():.3f} |"
            )
    L.append(f"| all approximate | {len(ap_)} | {int(fam(ap_).sum())} | {fam(ap_).mean():.3f} |")
    # split by reason (mirrors verdict v2): rival within equivalent_delta vs no rival
    import json as _json

    eps = 0.10  # configs/default.toml verdict.equivalent_delta at M7.1

    def has_rival(cj: str) -> bool:
        c = sorted(_json.loads(cj), key=lambda x: x["d"])
        return any(x["group"] != c[0]["group"] and x["d"] - c[0]["d"] < eps for x in c[1:])

    riv = ap_.cand_json.map(has_rival)
    L += ["\n## `approximate` split by reason (M7.1, val2): proposed UI groups\n",
          "| group | lines | top-1 correct | precision |", "|---|---|---|---|"]  # fmt: skip
    for lab, sub in (("Likely match (no rival within equivalent_delta)", ap_[~riv]),
                     ("Best guess: one of these (a rival within equivalent_delta)", ap_[riv])):  # fmt: skip
        L.append(f"| {lab} | {len(sub)} | {int(fam(sub).sum())} | {fam(sub).mean():.3f} |")

    def lo_hi(sub: pd.DataFrame) -> str:
        k, n = int(fam(sub).sum()), len(sub)
        z = 1.96
        c = (k / n + z * z / (2 * n)) / (1 + z * z / n)
        h = z * ((k / n * (1 - k / n) + z * z / (4 * n)) / n) ** 0.5 / (1 + z * z / n)
        return f"[{c - h:.3f}, {c + h:.3f}]"

    def in_set(r: pd.Series) -> bool:  # type: ignore[type-arg]
        c = sorted(_json.loads(r.cand_json), key=lambda x: x["d"])
        shown = {
            r.pred_group,
            c[0]["group"],
            *(x["group"] for x in c[1:] if x["d"] - c[0]["d"] < eps),
        }
        return bool(r.true_group in shown)

    best = ap_[riv]
    cont = best.apply(in_set, axis=1)
    L.append(f"\nWilson 95% intervals: Likely match {lo_hi(ap_[~riv])}; Best guess top-1 {lo_hi(best)}. "
             f"Best guess, truth among the shown set (top-1 plus every rival within equivalent_delta): "
             f"{int(cont.sum())}/{len(best)} = {cont.mean():.3f}.")  # fmt: skip
    mt = v["v03"][v["v03"].verdict == "match"]
    L.append(f"| `match` (reference) | {len(mt)} | {int(fam(mt).sum())} | {fam(mt).mean():.3f} |")
    # approximate lines whose rival is a near-identical design are split off by the diagnosis script
    a.out.write_text("\n".join(L) + "\n")
    print("\n".join(L[:30]))


if __name__ == "__main__":
    main()
