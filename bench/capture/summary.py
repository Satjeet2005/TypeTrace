"""Machine-readable headline numbers for one split part (feeds the README results table)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

from bench.capture import stats as st
from bench.capture.eval import score
from bench.capture.split import part_of

CELLS: list[tuple[str, str, str]] = [
    # (key, class, metric name in stats)
    ("in_index_top1", "in_index", "top-1"),
    ("in_index_top5", "in_index", "top-5"),
    ("in_index_size", "in_index", "size ±1px"),
    ("in_index_tracking", "in_index", "tracking ±0.01em"),
    ("in_index_weight_given_family", "in_index", "weight_exact_given_family"),
    ("out_of_index_unknown", "out_of_index", "unknown"),
    ("out_of_index_match", "out_of_index", "match"),
]


def summarise(
    results: dict[str, pd.DataFrame], manifest: Path, part: str, twins: dict[str, Any]
) -> dict[str, Any]:
    man = json.loads(manifest.read_text())
    metrics = {m[0]: m for m in st.IN_METRICS + st.OPEN_METRICS}
    out: dict[str, Any] = {
        "part": part,
        "split_sha256": man["split_sha256"],
        "engines": {},
    }
    scored: dict[str, pd.DataFrame] = {}
    for name, d in results.items():
        if part != "all":
            d = d[[part_of(str(u), man["split"]) == part for u in d["url"]]]
        s = score(d, twins)
        scored[name] = s.set_index("id", drop=False)
        cells: dict[str, Any] = {}
        for key, cls, metric in CELLS:
            sub = s[s.scls == cls]
            _, num, den = metrics[metric]
            r = st.ratio(sub, num(sub), den(sub))
            cells[key] = {
                "rate": r.k / r.n if r.n else None,
                "lo": r.lo,
                "hi": r.hi,
                "rows": r.n,
                "pages": r.pages,
            }
        out["engines"][name] = cells
    out["paired"] = _paired(scored)
    return out


def _paired(scored: dict[str, pd.DataFrame]) -> dict[str, Any]:
    """Paired differences of every engine against the first, same page draws (page-clustered)."""
    names = list(scored)
    ids = scored[names[0]].index
    for k in names[1:]:
        ids = ids.intersection(scored[k].index)
    fr = {k: scored[k].loc[ids] for k in names}
    base = fr[names[0]]
    res: dict[str, Any] = {"base": names[0]}
    for k in names[1:]:
        for key, mask, col in (
            ("in_index_top1", base.scls == "in_index", "top1"),
            ("out_of_index_unknown", base.scls == "out_of_index", "v_unknown"),
        ):
            den = mask & base.ok_b
            d, lo, hi = st.paired_diff(base, fr[k], col, den)
            res.setdefault(k, {})[key] = {"diff": d, "lo": lo, "hi": hi, "rows": int(den.sum())}
    return res
