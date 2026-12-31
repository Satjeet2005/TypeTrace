"""M7.3 confirmation report (frozen gate-only real set) (report-only, run once): M7.1/main vs R2b on the same rows.

uv run --no-sync python scripts/experiments/m73_confirm.py M71.parquet R2B.parquet
Rules are the pre-registered ones (docs/plans/M7.3.md, 61d0f01 and 246d36a). Nothing is fitted here.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from bench.capture import stats as st
from bench.capture.eval import score
from bench.capture.twins import load_twins

ROOT = Path(__file__).resolve().parents[2]
CHAIN = "opensans"


def sets() -> dict[str, frozenset[str]]:
    sl = json.loads((ROOT / "data/index/near_dups.json").read_text())["sets"]
    return {g: frozenset(s) for s in sl for g in s}


def load(path: str) -> pd.DataFrame:
    d = pd.read_parquet(path)
    s = score(d, load_twins()).set_index("id", drop=False)
    nd = sets()

    def same(a: str, b: str) -> bool:
        return a == b or (a in nd and b in nd[a])

    s["top1_nd"] = [
        bool(o and sc and same(str(p), str(t)))
        for o, sc, p, t in zip(s.ok_b, s.scored, s.get("pred_group", ""), s.tgroup, strict=True)
    ]
    gap = s["rival_gap"].astype(float).fillna(np.inf)
    s["v_likely"] = s.v_approx & (gap >= 0.1)
    s["v_best_guess"] = s.v_approx & (gap < 0.1)
    return s


def line(b: pd.DataFrame, a: pd.DataFrame, col: str, den: pd.Series, name: str) -> None:
    rb, ra = st.ratio(b, b[col].astype(bool), den), st.ratio(a, a[col].astype(bool), den)
    df = st.paired_diff(b, a, col, den)
    print(
        f"* {name}: M7.1 {rb} | R2b {ra} | diff {100 * df[0]:+.2f} pt "
        f"[{100 * df[1]:+.2f}, {100 * df[2]:+.2f}]"
    )


def main() -> None:
    b, a = load(sys.argv[1]), load(sys.argv[2])
    ids = b.index.intersection(a.index)
    b, a = b.loc[ids], a.loc[ids]
    print(f"rows {len(ids)}, pages {b.cluster.nunique()}\n")
    ok = b.ok_b & a.ok_b
    inn = b.scored & a.scored  # in-index rows both engines answered
    oo = (b.scls == "out_of_index") & ok
    print(
        f"## RULES (in-index rows {int(inn.sum())}, out-of-index rows {int(oo.sum())}, same rows for both)"
    )
    line(b, a, "top1_nd", inn, "R1 near-duplicate-aware top-1 (primary)")
    line(b, a, "top1", inn, "R1 strict top-1 (reported)")
    line(b, a, "v_unknown", oo, "R2 out-of-index correct `unknown`")
    line(
        b,
        a,
        "v_match",
        oo,
        "R3 out-of-index false `match` (paired increase upper bound must be <= +1.00)",
    )
    print("\n## in-index (unconditional)")
    for c in ["v_unknown", "v_match", "v_equiv", "v_likely", "v_best_guess", "top5"]:
        line(b, a, c, inn, c)
    print("\n## out-of-index (unconditional)")
    for c in ["v_equiv", "v_likely", "v_best_guess"]:
        line(b, a, c, oo, c)
    # sensitivity: rows with no candidate (ok False, verdict recorded) count as unknown
    o2 = b.scls == "out_of_index"
    for d in (b, a):
        d["unk2"] = d["verdict"].fillna("").eq("unknown")
    print(
        f"\nsensitivity, no-candidate rows kept as `unknown` (out-of-index rows {int(o2.sum())}): "
        f"M7.1 {b.unk2[o2].mean():.3f} -> R2b {a.unk2[o2].mean():.3f}; "
        f"rows not ok: M7.1 {int((~b.ok_b[o2]).sum())}, R2b {int((~a.ok_b[o2]).sum())}"
    )
    # chain row
    nd = sets()
    ch = nd.get(CHAIN, frozenset())
    print(f"\n## Open Sans / Noto chain ({len(ch)} designs)")
    for nm, d in (("M7.1", b), ("R2b", a)):
        inch = d.ok_b & d.get("pred_group", pd.Series("", index=d.index)).astype(str).isin(ch)
        eq = inch & d.v_equiv
        wrong = eq & ~d.top1_nd
        print(
            f"{nm}: answered inside chain {int(inch.sum())}; labelled equivalent_set {int(eq.sum())}; "
            f"of those, truth outside the chain/in another design: {int((eq & (d.scls == 'out_of_index')).sum())} "
            f"out-of-index, {int((wrong & d.scored).sum())} in-index wrong"
        )
    # soft cost
    print("\n## soft cost: in-index rows called `unknown`, is the true design still shown?")
    for nm, d in (("M7.1", b), ("R2b", a)):
        u = d.scored & d.v_unknown
        top = d.get("top_groups", pd.Series("", index=d.index)).fillna("").astype(str)
        strict = u & d.top1
        aware = u & d.top1_nd
        in3 = u & pd.Series(
            [
                any((g == t) or (g in nd and t in nd[g]) for t in tg.split("|")[:3])
                for g, tg in zip(d.tgroup, top, strict=True)
            ],
            index=d.index,
        )
        n = int(u.sum())
        print(
            f"{nm}: unknown in-index {n}; strict top {int(strict.sum())}, aware top {int(aware.sum())}, aware top-3 {int(in3.sum())}"
        )


if __name__ == "__main__":
    main()
