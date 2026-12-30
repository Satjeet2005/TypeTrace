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
    for name, d in results.items():
        d = d[[part_of(str(u), man["split"]) == part for u in d["url"]]]
        s = score(d, twins)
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
    return out
