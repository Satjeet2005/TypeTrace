"""Page-clustered statistics and the report tables of the real-capture eval (report only).

Samples from one page share a font stack, a layout and a capture session, so rows are not
independent. Every proportion here carries a **page-clustered bootstrap 95% interval**: pages are
resampled with replacement (``B`` draws, fixed seed), each draw recomputes the ratio of sums. The
per-page sample cap stays in the capture. Paired differences between engine versions use the same
page draws for both versions.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
import pandas as pd
from tabulate import tabulate

B_DRAWS = 2000
SEED = 20261230


@dataclass(frozen=True)
class Ratio:
    k: int
    n: int
    pages: int
    lo: float
    hi: float

    def __str__(self) -> str:
        if self.n == 0:
            return "n/a"
        return f"{100 * self.k / self.n:.1f}% [{100 * self.lo:.0f}-{100 * self.hi:.0f}] {self.n}/{self.pages}p"


def _page_sums(d: pd.DataFrame, num: pd.Series, den: pd.Series) -> tuple[np.ndarray, np.ndarray]:
    g = pd.DataFrame({"c": d["cluster"], "k": (num & den).astype(int), "n": den.astype(int)})
    s = g.groupby("c").sum()
    return s["k"].to_numpy(), s["n"].to_numpy()


def ratio(d: pd.DataFrame, num: pd.Series, den: pd.Series, draws: int = B_DRAWS) -> Ratio:
    """``sum(num & den) / sum(den)`` with a page-clustered bootstrap interval."""
    k, n = _page_sums(d, num, den)
    keep = n > 0
    k, n = k[keep], n[keep]
    if n.sum() == 0:
        return Ratio(0, 0, 0, np.nan, np.nan)
    rng = np.random.default_rng(SEED)
    idx = rng.integers(0, len(n), (draws, len(n)))
    nn = n[idx].sum(axis=1)
    p = k[idx].sum(axis=1) / np.maximum(nn, 1)
    lo, hi = np.percentile(p[nn > 0], [2.5, 97.5])
    return Ratio(int(k.sum()), int(n.sum()), len(n), float(lo), float(hi))


def paired_diff(
    a: pd.DataFrame, b: pd.DataFrame, num: str, den: pd.Series, draws: int = B_DRAWS
) -> tuple[float, float, float]:
    """``rate_b - rate_a`` over the rows in ``den`` (same index in both frames), page-clustered."""
    ka, n = _page_sums(a, a[num].astype(bool), den)
    kb, _ = _page_sums(b, b[num].astype(bool), den)
    keep = n > 0
    ka, kb, n = ka[keep], kb[keep], n[keep]
    if n.sum() == 0:
        return (np.nan, np.nan, np.nan)
    rng = np.random.default_rng(SEED + 1)
    idx = rng.integers(0, len(n), (draws, len(n)))
    nn = np.maximum(n[idx].sum(axis=1), 1)
    diff = (kb[idx].sum(axis=1) - ka[idx].sum(axis=1)) / nn
    lo, hi = np.percentile(diff, [2.5, 97.5])
    return (float(kb.sum() - ka.sum()) / float(n.sum()), float(lo), float(hi))


Metric = tuple[str, Callable[[pd.DataFrame], pd.Series], Callable[[pd.DataFrame], pd.Series]]

IN_METRICS: list[Metric] = [
    ("top-1", lambda d: d.top1, lambda d: d.scored),
    ("top-5", lambda d: d.top5, lambda d: d.scored),
    ("size ±1px", lambda d: d.size_ok, lambda d: d.scored),
    ("weight_exact", lambda d: d.weight_exact, lambda d: d.w_applies),
    (
        "weight_exact (variable fam.)",
        lambda d: d.weight_exact,
        lambda d: d.w_applies & ~d.static_truth,
    ),
    ("weight_exact_given_family", lambda d: d.weight_exact, lambda d: d.w_fam),
    (
        "weight_exact_given_family (variable fam.)",
        lambda d: d.weight_exact,
        lambda d: d.w_fam & ~d.static_truth,
    ),
    ("tracking ±0.01em", lambda d: d.track_ok, lambda d: d.scored),
]
TWIN_METRICS = [m for m in IN_METRICS if not m[0].startswith("weight")]
OPEN_METRICS: list[Metric] = [
    ("unknown", lambda d: d.v_unknown, lambda d: d.ok_b),
    ("equivalent_set", lambda d: d.v_equiv, lambda d: d.ok_b),
    ("approximate", lambda d: d.v_approx, lambda d: d.ok_b),
    ("match", lambda d: d.v_match, lambda d: d.ok_b),
]


def block(
    title: str,
    frames: dict[str, pd.DataFrame],
    subset: Callable[[pd.DataFrame], pd.Series],
    metrics: list[Metric],
) -> str:
    """One table: a row per engine version, a column per metric, restricted by ``subset``."""
    rows = []
    for name, d in frames.items():
        s = d[subset(d)]
        rows.append([name, *(str(ratio(s, m(s), den(s))) for _, m, den in metrics)])
    return (
        f"### {title}\n\n"
        + tabulate(rows, headers=["version", *(m[0] for m in metrics)], tablefmt="github")
        + "\n"
    )


def splits(
    frames: dict[str, pd.DataFrame],
    base: Callable[[pd.DataFrame], pd.Series],
    metrics: list[Metric],
    label: str,
    cols: list[str],
) -> list[str]:
    """``block`` per value of each split column (the first frame defines the values)."""
    out = []
    first = next(iter(frames.values()))
    for col in cols:
        if col not in first:
            continue
        for val in sorted(first.loc[base(first), col].dropna().unique(), key=str):
            out.append(
                block(
                    f"{label}, {col} = {val}",
                    frames,
                    lambda d, c=col, v=val: base(d) & (d[c] == v),
                    metrics,
                )
            )
    return out
