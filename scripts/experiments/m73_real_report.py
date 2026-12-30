"""M7.3 arm R2 real report (report-only): M7.1/main vs the R2 engine on one part of B's frozen split.

uv run --no-sync python scripts/experiments/m73_real_report.py BASE.parquet ARM.parquet PART
PART is passed on the command line; nothing is fitted or chosen here.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from bench.capture import stats as st
from bench.capture.eval import score
from bench.capture.split import part_of
from bench.capture.twins import load_twins

MAN = Path(__file__).resolve().parents[2] / "bench/capture/manifests/web500.json"


def load(path: str, part: str, split: dict[str, str]) -> pd.DataFrame:
    d = pd.read_parquet(path)
    if part != "all":
        d = d[[part_of(str(u), split) == part for u in d["url"]]]
    s = score(d, load_twins()).set_index("id", drop=False)
    s["v_likely"] = s.v_approx & (s.rival_gap.fillna(np.inf) >= 0.1)
    s["v_best_guess"] = s.v_approx & (s.rival_gap.fillna(np.inf) < 0.1)
    return s


def main() -> None:
    bp, ap_, part = sys.argv[1:4]
    split = json.loads(MAN.read_text())["split"]
    b, a = load(bp, part, split), load(ap_, part, split)
    ids = b.index.intersection(a.index)
    b, a = b.loc[ids], a.loc[ids]
    print(f"part={part} rows={len(ids)}\n")
    groups = {
        "in-index (+system twin)": b.scored,
        "out-of-index": (b.scls == "out_of_index") & b.ok_b,
    }
    for gname, den in groups.items():
        print(f"## {gname} (rows {int(den.sum())}, pages {b[den].cluster.nunique()})")
        cols = ["top1", "top5"] if gname.startswith("in") else []
        cols += ["v_unknown", "v_match", "v_equiv", "v_likely", "v_best_guess"]
        for col in cols:
            rb, ra = st.ratio(b, b[col].astype(bool), den), st.ratio(a, a[col].astype(bool), den)
            df = st.paired_diff(b, a, col, den)
            print(
                f"* {col}: M7.1 {rb} | R2 {ra} | diff {100 * df[0]:+.1f} pt "
                f"[{100 * df[1]:+.1f}, {100 * df[2]:+.1f}]"
            )
        print()
    # out-of-index rows that would read "Likely match"
    oo = (b.scls == "out_of_index") & b.ok_b
    print(
        f"out-of-index 'Likely match' share (R2): {a.v_likely[oo].mean():.3f}; match {a.v_match[oo].mean():.3f}"
    )
    # match share of in-index rows
    print(
        f"in-index match share: M7.1 {b.v_match[b.scored].mean():.3f} -> R2 {a.v_match[a.scored].mean():.3f}"
    )


if __name__ == "__main__":
    main()
