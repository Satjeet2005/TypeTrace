"""Evaluate any engine version on a real-capture dataset. Report only: nothing here tunes.

``run`` takes a dataset directory (``labels.parquet`` + ``images/``) and an engine checkout
(``--engine-root``; default: this checkout) and writes ``results-<label>.parquet`` next to it.
``compare`` turns several result files into one markdown report split by label class, DPR,
hinting flag and OS, with Wilson 95% intervals.

Metrics (never gated):

* ``in_index``: design (equivalence group) top-1 / top-5; weight within +-50 of the CSS value
  (synthesised bold and static families, which report no weight, are excluded); CSS size within +-1 px; letter-spacing within +-0.01 em. Parameter
  metrics are shown for all rows and for rows whose top-1 design is right.
* ``out_of_index`` and ``holdout``: share of verdict ``unknown`` (correct) and of ``match``
  (false match).
* ``system`` (OS fallback face): verdict mix only; there is no usable truth.
* ``mixed`` and ``unnamed`` rows are never scored.
"""

from __future__ import annotations

import logging
import math
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import binomtest
from tabulate import tabulate

from bench.capture.label import UNSCORED

log = logging.getLogger(__name__)
MARGIN_PX = 6
SIZE_TOL_PX, TRACK_TOL_EM, WEIGHT_TOL = 1.0, 0.01, 50.0

Analyzer = Callable[[pd.Series, Path], dict[str, Any]]


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson score interval for ``k`` successes in ``n`` trials."""
    if n == 0:
        return (math.nan, math.nan)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def pct(k: int, n: int) -> str:
    if n == 0:
        return "n/a (n=0)"
    lo, hi = wilson(k, n)
    return f"{100 * k / n:.1f}% [{100 * lo:.0f}-{100 * hi:.0f}] n={n}"


def git_sha(root: Path) -> str:
    try:
        out = subprocess.run(
            ["git", "-C", str(root), "describe", "--tags", "--always", "--dirty"],
            capture_output=True, text=True, check=True,
        )  # fmt: skip
        return out.stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def make_engine_analyzer(engine_root: Path, use_label_text: bool, dpr_known: bool) -> Analyzer:
    """An analyzer running the ``typetrace`` package found under ``engine_root``."""
    sys.path.insert(0, str(engine_root))
    for m in [m for m in sys.modules if m == "typetrace" or m.startswith("typetrace.")]:
        del sys.modules[m]
    import cv2

    import typetrace
    from typetrace.models import AnalyzeRequest, BBox
    from typetrace.pipeline import Engine

    if not Path(typetrace.__file__).resolve().is_relative_to(engine_root.resolve()):
        raise RuntimeError(f"typetrace imported from {typetrace.__file__}, not {engine_root}")
    engine = Engine()
    from bench.capture.label import Corpus, normalise

    corpus = Corpus.load()
    by_name = {k: v.group for k, v in corpus.indexed.items()}

    def group_of(c: Any) -> str:
        """Design id of a candidate: its ``group`` (v0.2+) or the group of its family name."""
        return str(getattr(c, "group", "") or by_name.get(normalise(c.family), c.font_id))

    def analyze(row: pd.Series, root: Path) -> dict[str, Any]:
        path = root / str(row["image"])
        img = cv2.imread(str(path))
        h, w = img.shape[:2]
        box = BBox(
            x0=max(0, int(row.bbox_x0) - MARGIN_PX), y0=max(0, int(row.bbox_y0) - MARGIN_PX),
            x1=min(w, int(row.bbox_x1) + MARGIN_PX), y1=min(h, int(row.bbox_y1) + MARGIN_PX),
        )  # fmt: skip
        text = str(row["text"]) if use_label_text and str(row["text"]) else None
        req = AnalyzeRequest(
            image_path=str(path),
            bbox_px=box,
            dpr=float(row["dpr"]) if dpr_known else None,
            text=text,
        )
        res = engine.analyze(req).result
        out: dict[str, Any] = {
            "verdict": str(res.verdict),
            "rendering_profile": res.rendering_profile,
        }
        out["warnings"] = ",".join(
            sorted(str(getattr(x, "code", x)) for x in getattr(res, "warnings", []))
        )
        if res.best is not None:
            b = res.best
            dpr = float(row["dpr"])
            groups: list[str] = []
            for c in res.candidates:
                g = group_of(c)
                if g not in groups:
                    groups.append(g)
            out.update(
                pred_family=getattr(b, "canonical_family", "") or b.family, pred_group=group_of(b),
                top_groups="|".join(groups[:10]),
                pred_size_css=b.params.size_px / dpr, pred_weight=b.params.weight,
                pred_tracking_em=b.params.tracking_px / b.params.size_px,
                pred_hinting=b.params.hinting,
            )  # fmt: skip
        return out

    return analyze


def run(dataset: Path, analyzer: Analyzer, limit: int | None = None) -> pd.DataFrame:
    """Analyse every scorable row (``mixed`` skipped); one result row per sample."""
    labels = pd.read_parquet(dataset / "labels.parquet")
    labels = labels[~labels.label_class.isin(UNSCORED)].reset_index(drop=True)
    if limit:
        labels = labels.iloc[:limit]
    rows: list[dict[str, Any]] = []
    for _, r in labels.iterrows():
        t0 = time.perf_counter()
        rec: dict[str, Any] = {"id": r["id"], "ok": False}
        try:
            rec.update(analyzer(r, dataset))
            rec["ok"] = "pred_group" in rec
        except Exception as exc:  # a failed line is a result, not a crash
            rec["error"] = f"{type(exc).__name__}: {str(exc)[:160]}"
        rec["latency_s"] = time.perf_counter() - t0
        rows.append(rec)
    return labels.merge(pd.DataFrame(rows), on="id", how="left")


def score(df: pd.DataFrame) -> pd.DataFrame:
    """Add boolean score columns (``NaN``-free: ``<NA>`` where a metric does not apply)."""
    d = df.copy()
    ok = d["ok"].fillna(False).astype(bool)
    inx = d.label_class == "in_index"
    top = d.get("top_groups", pd.Series("", index=d.index)).fillna("").astype(str)
    d["top1"] = inx & ok & (d.get("pred_group", "") == d.group)
    in5 = pd.Series(
        [g in t.split("|")[:5] for g, t in zip(d.group, top, strict=True)], index=d.index
    )
    d["top5"] = inx & ok & in5
    pw = d.get("pred_weight", pd.Series(np.nan, index=d.index))
    # static families return no weight: not a miss, the metric does not apply
    w_applies = inx & ok & ~d.synthesized.astype(bool) & d.truth_weight.notna() & pw.notna()
    d["weight_ok"] = w_applies & (
        (d.get("pred_weight", np.nan) - d.truth_weight).abs() <= WEIGHT_TOL
    )
    d["w_applies"] = w_applies
    d["size_ok"] = (
        inx & ok & ((d.get("pred_size_css", np.nan) - d.truth_size_css).abs() <= SIZE_TOL_PX)
    )
    d["track_ok"] = inx & ok & (
        (d.get("pred_tracking_em", np.nan) - d.truth_tracking_em).abs() <= TRACK_TOL_EM
    )  # fmt: skip
    d["says_unknown"] = d.get("verdict", "") == "unknown"
    d["says_match"] = d.get("verdict", "") == "match"
    return d


def _table(d: pd.DataFrame, by: str) -> str:
    out = []
    for key, g in d.groupby(by, dropna=False, sort=True):
        inx = g[g.label_class == "in_index"]
        unk = g[g.label_class.isin(["out_of_index", "holdout"])]
        out.append(
            [
                key, len(g), pct(int(inx.top1.sum()), len(inx)), pct(int(inx.top5.sum()), len(inx)),
                pct(int(inx.size_ok.sum()), len(inx)),
                pct(int(unk.says_unknown.sum()), len(unk)), pct(int(unk.says_match.sum()), len(unk)),
            ]
        )  # fmt: skip
    return tabulate(
        out,
        headers=[
            by,
            "rows",
            "in-index top-1",
            "top-5",
            "size ±1px",
            "unknown: says unknown",
            "says match",
        ],
        tablefmt="github",
    )


def report(d: pd.DataFrame, title: str) -> str:
    """Markdown report of one scored result frame."""
    d = score(d)
    parts = [
        f"# {title}",
        "",
        f"rows scored: {len(d)}; engine failures: {int((~d.ok.fillna(False).astype(bool)).sum())}",
        "",
    ]
    parts += ["## By label class", "", tabulate(
        [[c, int((d.label_class == c).sum()), *(
            [pct(int(g.top1.sum()), len(g)), pct(int(g.top5.sum()), len(g)),
             pct(int(g.weight_ok.sum()), int(g.w_applies.sum())),
             pct(int(g.size_ok.sum()), len(g)), pct(int(g.track_ok.sum()), len(g))]
            if c == "in_index" else
            [pct(int(g.says_unknown.sum()), len(g)), "", "", pct(int(g.says_match.sum()), len(g)), ""]
        )] for c in ("in_index", "holdout", "out_of_index", "system")
         for g in [d[d.label_class == c]]],
        headers=["class", "rows", "top-1 | unknown", "top-5", "weight ±50", "size ±1px | false match", "tracking ±0.01em"],
        tablefmt="github"), ""]  # fmt: skip
    for by in ("profile_dpr", "profile_hinting", "profile_os", "kind", "flat_bg"):
        if by in d:
            parts += [f"## By {by}", "", _table(d, by), ""]
    return "\n".join(parts)


def compare(results: dict[str, pd.DataFrame]) -> str:
    """Side-by-side report of several engine versions on the same dataset (paired McNemar)."""
    sc = {k: score(v).set_index("id") for k, v in results.items()}
    names = list(sc)
    base = sc[names[0]]
    lines = [f"# Engine versions on the real-capture set ({', '.join(names)})", ""]
    ids = base.index
    for k in names:
        ids = ids.intersection(sc[k].index)
    lines += [f"shared rows: {len(ids)}", ""]

    def block(title: str, cond: Callable[[pd.DataFrame], pd.Series], metric: str) -> None:
        rows = []
        for k in names:
            s = sc[k].loc[ids]
            sel = cond(s)
            n = int(sel.sum())
            rows.append([k, pct(int(s.loc[sel, metric].sum()), n)])
        lines.extend(
            [f"### {title}", "", tabulate(rows, headers=["version", metric], tablefmt="github"), ""]
        )

    for cls in ("in_index",):
        for by in ("all", "profile_dpr"):
            groups = [("all", base.loc[ids])] if by == "all" else list(base.loc[ids].groupby(by))
            for gk, g in groups:
                gid = g.index
                rows = []
                for k in names:
                    s = sc[k].loc[gid]
                    s = s[s.label_class == cls]
                    rows.append([k, pct(int(s.top1.sum()), len(s)), pct(int(s.top5.sum()), len(s)),
                                 pct(int(s.size_ok.sum()), len(s)), pct(int(s.weight_ok.sum()), int(s.w_applies.sum())),
                                 pct(int(s.track_ok.sum()), len(s))])  # fmt: skip
                lines += [
                    f"### {cls}, {by}={gk}",
                    "",
                    tabulate(
                        rows,
                        headers=[
                            "version",
                            "top-1",
                            "top-5",
                            "size ±1px",
                            "weight ±50",
                            "tracking ±0.01em",
                        ],
                        tablefmt="github",
                    ),
                    "",
                ]
    for cls in ("out_of_index", "holdout", "system"):
        rows = []
        for k in names:
            s = sc[k].loc[ids]
            s = s[s.label_class == cls]
            rows.append(
                [
                    k,
                    len(s),
                    pct(int(s.says_unknown.sum()), len(s)),
                    pct(int(s.says_match.sum()), len(s)),
                ]
            )
        lines += [
            f"### {cls}",
            "",
            tabulate(rows, headers=["version", "rows", "unknown", "match"], tablefmt="github"),
            "",
        ]
    for cls in ("out_of_index", "holdout", "system"):
        for by in ("profile_dpr",):
            for gk, g in base.loc[ids][base.loc[ids].label_class == cls].groupby(by):
                rows = []
                for k in names:
                    s = sc[k].loc[g.index]
                    rows.append(
                        [
                            k,
                            len(s),
                            pct(int(s.says_unknown.sum()), len(s)),
                            pct(int(s.says_match.sum()), len(s)),
                        ]
                    )
                lines += [
                    f"### {cls}, {by}={gk}",
                    "",
                    tabulate(
                        rows, headers=["version", "rows", "unknown", "match"], tablefmt="github"
                    ),
                    "",
                ]
    # paired in-index top-1 tests against the first version
    inx = ids[base.loc[ids].label_class == "in_index"]
    for k in names[1:]:
        a, b = base.loc[inx].top1, sc[k].loc[inx].top1
        n01, n10 = int((~a & b).sum()), int((a & ~b).sum())
        p = binomtest(n01, n01 + n10, 0.5).pvalue if n01 + n10 else 1.0
        lines.append(
            f"- in-index top-1, {names[0]} -> {k}: {n10} lost, {n01} gained (McNemar exact p = {p:.3f}, n = {len(inx)})"
        )
    return "\n".join(lines) + "\n"
