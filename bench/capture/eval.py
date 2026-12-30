"""Evaluate any engine version on a real-capture dataset. Report only: nothing here tunes.

``run`` takes a dataset directory (``labels.parquet`` + ``images/``) and an engine checkout
(``--engine-root``; default: this checkout) and writes ``results-<label>.parquet`` next to it.
``compare`` turns several result files into one markdown report split by label class, DPR,
hinting flag and OS, with Wilson 95% intervals.

Metrics (never gated):

* ``in_index``: design (equivalence group) top-1 / top-5; ``weight_exact`` / ``weight_exact_given_family`` as in Agent A's M7.2b metrics (CSS weights
  snapped to the nearest 100; a static answer counts with the file's usWeightClass; synthesised bold
  excluded), also shown for variable families only; CSS size within +-1 px; letter-spacing within +-0.01 em. Parameter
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

from bench.capture.label import UNSCORED, static_groups

log = logging.getLogger(__name__)
MARGIN_PX = 6
SIZE_TOL_PX, TRACK_TOL_EM = 1.0, 0.01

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


def rival_gap(best: Any, cands: list[Any], group_of: Callable[[Any], str]) -> float | None:
    """Smallest ``D(other design) - D(best)`` over the candidates of other designs (``None``:
    no rival). A rival within ``equivalent_delta`` is what turns ``approximate`` into
    "one of these" instead of "Likely match" (M7.3 plan section 4). Computed here from the ranked
    candidates, so it is defined the same way for every engine version."""
    g = group_of(best)
    gaps = [float(c.d_score) - float(best.d_score) for c in cands if group_of(c) != g]
    return min(gaps) if gaps else None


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
    from typetrace.fit.search import get_font

    fpaths = {p.name: p for p in sorted((engine_root / "data" / "fonts").rglob("*.ttf"))}

    def wclass_of(font_id: str) -> float | None:
        """OS/2 usWeightClass of the predicted file (what main now reports for a static answer)."""
        p = fpaths.get(font_id)
        return float(get_font(str(p)).os2_weight_class) if p is not None else None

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
                pred_font_id=b.font_id, pred_wclass=wclass_of(b.font_id),
                d_best=float(b.d_score), margin_to_next=getattr(b, "margin_to_next", None),
                in_equivalent_set=bool(getattr(b, "in_equivalent_set", False)),
                n_candidates=len(res.candidates),
                rival_gap=rival_gap(b, res.candidates, group_of),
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


def with_twins(df: pd.DataFrame, twins: dict[str, dict[str, Any]] | None = None) -> pd.DataFrame:
    """Add ``scls`` (scored class) and ``tgroup`` (truth design) columns.

    ``scls`` is the label class, except that ``system`` rows whose loaded face has a verified
    outline-identical twin in the index become ``system_twin`` (scored like ``in_index`` against
    the twin's design; weight is not scored because the fallback face's real weight is not known).
    """
    from bench.capture.twins import load_twins, twin_for

    tw = load_twins() if twins is None else twins
    d = df.copy()
    d["scls"] = d.label_class
    d["tgroup"] = d.group
    d["twin_slug"] = ""
    for i, r in d[d.label_class == "system"].iterrows():
        slug, group = twin_for(str(r["family"]), tw)
        if slug:
            d.loc[i, ["scls", "tgroup", "twin_slug"]] = ["system_twin", group, slug]
    d["cluster"] = np.where(d["url"].astype(str) != "", d["url"].astype(str), d["id"].astype(str))
    return d


def score(df: pd.DataFrame, twins: dict[str, dict[str, Any]] | None = None) -> pd.DataFrame:
    """Add boolean score columns (``scored``: rows scored against a design truth)."""
    d = with_twins(df, twins) if "scls" not in df else df.copy()
    ok = d["ok"].fillna(False).astype(bool)
    d["ok_b"] = ok
    inx = d.scls.isin(["in_index", "system_twin"])
    d["scored"] = inx & ok
    top = d.get("top_groups", pd.Series("", index=d.index)).fillna("").astype(str)
    d["top1"] = inx & ok & (d.get("pred_group", "") == d.tgroup)
    in5 = pd.Series(
        [g in t.split("|")[:5] for g, t in zip(d.tgroup, top, strict=True)], index=d.index
    )
    d["top5"] = inx & ok & in5
    # weight, Agent A's definitions (100-scale CSS weights): a static answer counts with the file's
    # usWeightClass (``pred_wclass``) when the engine itself returned none (versions before main)
    pw = d.get("pred_weight", pd.Series(np.nan, index=d.index))
    pw = pw.fillna(d.get("pred_wclass", pd.Series(np.nan, index=d.index)))
    fw = d.face_weight.astype(str)
    single = fw.str.fullmatch(r"\d+") & (d.css_face.astype(str) != "")
    d["truth_weight_eff"] = np.where(single, pd.to_numeric(fw, errors="coerce"), d.truth_weight)
    tw = d["truth_weight_eff"]
    w_applies = (d.scls == "in_index") & ok & ~d.synthesized.astype(bool) & pw.notna() & tw.notna()
    d["w_applies"] = w_applies
    d["static_truth"] = d.tgroup.isin(static_groups())
    d["weight_exact"] = w_applies & ((pw / 100).round() == (tw / 100).round())
    d["w_fam"] = w_applies & d.top1
    d["weight_exact_given_family"] = d.weight_exact & d.top1
    d["size_ok"] = (
        inx & ok & ((d.get("pred_size_css", np.nan) - d.truth_size_css).abs() <= SIZE_TOL_PX)
    )
    d["track_ok"] = (
        inx & ok & ((d.get("pred_tracking_em", np.nan) - d.truth_tracking_em).abs() <= TRACK_TOL_EM)
    )
    v = d.get("verdict", pd.Series("", index=d.index)).fillna("")
    d["v_unknown"], d["v_match"] = v == "unknown", v == "match"
    d["v_equiv"], d["v_approx"] = v == "equivalent_set", v == "approximate"
    d["says_unknown"], d["says_match"] = d.v_unknown, d.v_match
    return d


def _is_class(cls: str) -> Callable[[pd.DataFrame], pd.Series]:
    return lambda d: d.scls == cls


def report(d: pd.DataFrame, title: str, twins: dict[str, dict[str, Any]] | None = None) -> str:
    """Markdown report of one engine on one dataset (page-clustered 95% intervals)."""
    return compare({title: d}, twins=twins, heading=title)


def compare(
    results: dict[str, pd.DataFrame],
    twins: dict[str, dict[str, Any]] | None = None,
    heading: str = "",
) -> str:
    """Side-by-side report of engine versions on the same dataset (page-clustered bootstrap)."""
    from bench.capture import stats as st

    sc = {k: score(v, twins).set_index("id", drop=False) for k, v in results.items()}
    names = list(sc)
    ids = sc[names[0]].index
    for k in names:
        ids = ids.intersection(sc[k].index)
    fr = {k: sc[k].loc[ids].copy() for k in names}
    first = fr[names[0]]
    n_pages = first.cluster.nunique()
    lines = [
        f"# {heading or 'Engine versions on the real-capture set'}",
        "",
        f"versions: {', '.join(names)}; shared rows: {len(ids)} from {n_pages} pages. Intervals are "
        f"page-clustered bootstrap 95% ({st.B_DRAWS} draws); cells read `rate [lo-hi] rows/pages`.",
        "",
        "Row counts per class: "
        + ", ".join(f"{k} {v}" for k, v in first.scls.value_counts().items()),
        "",
    ]
    inx = lambda d: d.scls == "in_index"  # noqa: E731
    twin = lambda d: d.scls == "system_twin"  # noqa: E731
    lines += ["## Headline", ""]
    lines.append(st.block("in_index (web fonts of the page, indexed)", fr, inx, st.IN_METRICS))
    lines.append(
        st.block(
            "system_twin (Linux fallback face with an outline-identical indexed design)",
            fr,
            twin,
            st.TWIN_METRICS,
        )
    )
    for cls in ("out_of_index", "holdout", "system"):
        sub = _is_class(cls)
        if int(sub(first).sum()):
            lines.append(
                st.block(
                    f"{cls}: verdict mix"
                    + (
                        " (no verified twin: Liberation Sans/Mono, DejaVu, ...)"
                        if cls == "system"
                        else ""
                    ),
                    fr,
                    sub,
                    st.OPEN_METRICS,
                )
            )
    # paired differences against the first version, page-clustered
    lines += ["## Paired differences vs " + names[0], ""]
    for k in names[1:]:
        for label, mask, col in (
            ("in_index top-1", inx(first), "top1"),
            ("in_index top-5", inx(first), "top5"),
            ("out_of_index says unknown", first.scls == "out_of_index", "v_unknown"),
        ):
            den = mask & first.ok_b
            dlt, lo, hi = st.paired_diff(fr[names[0]], fr[k], col, den)
            lines.append(
                f"- {label}, {names[0]} to {k}: {100 * dlt:+.1f} pt [{100 * lo:+.1f}, {100 * hi:+.1f}] over {int(den.sum())} rows"
            )
    lines.append("")
    lines += ["## Splits", ""]
    cols = [
        "profile_dpr",
        "profile_hinting",
        "profile_os",
        "profile_mobile",
        "category",
        "kind",
        "flat_bg",
    ]
    for title, base, met in (
        ("in_index", inx, st.IN_METRICS),
        (
            "out_of_index",
            lambda d: d.scls == "out_of_index",
            st.OPEN_METRICS[:1] + st.OPEN_METRICS[3:],
        ),
    ):
        lines += st.splits(fr, base, met, title, cols)
    return "\n".join(lines) + "\n"
