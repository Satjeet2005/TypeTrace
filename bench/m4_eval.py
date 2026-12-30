"""M4 evaluation: run the full pipeline on a Synth suite and record per-line results."""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path

import numpy as np
import pandas as pd
from tabulate import tabulate

from bench.generators.synth import load_labels
from bench.m4_split import identifiability
from typetrace.fit.search import get_font
from typetrace.fit.seed import observed_facts, size_seed
from typetrace.models import AnalyzeRequest, BBox
from typetrace.pipeline import Engine
from typetrace.text import measure_line

log = logging.getLogger(__name__)
MARGIN_PX = 6
GATE = {"weight": 0.90, "size": 0.90, "tracking": 0.80, "seed": 0.995, "p50_s": 3.0}


def _font_paths() -> dict[str, str]:
    root = Path(__file__).resolve().parent.parent / "data" / "fonts"
    return {p.name: str(p) for p in sorted(root.rglob("*.ttf"))}


def run_rows(
    engine: Engine,
    labels: pd.DataFrame,
    root: Path,
    tmp: Path,
    text_from_ocr: bool = True,
    force_truth_family: bool = False,
    only: str = "",
    leave_group_out: bool = False,
) -> pd.DataFrame:
    paths = _font_paths()
    out: list[dict[str, object]] = []
    for _, r in labels.iterrows():
        dpr = float(r.dpr) * float(r.image_scale)
        box = BBox(
            x0=max(0, int(r.bbox_x0) - MARGIN_PX),
            y0=max(0, int(r.bbox_y0) - MARGIN_PX),
            x1=int(r.bbox_x1) + MARGIN_PX,
            y1=int(r.bbox_y1) + MARGIN_PX,
        )
        rec: dict[str, object] = {"id": int(r["id"]), "ok": False}
        t0 = time.perf_counter()
        try:
            req = AnalyzeRequest(
                image_path=str(root / r["image"]),
                bbox_px=box,
                dpr=dpr,
                text=None if text_from_ocr else str(r["text"]),
            )
            f = engine.analyze(
                req,
                (str(r.family_slug),) if force_truth_family else (),
                only_slugs=[str(r.family_slug)] if only == "family" else None,
                only_files=[str(r.font_file)] if only == "file" else None,
                exclude_groups=(
                    [engine.index.group_of.get(str(r.family_slug), str(r.family_slug))]
                    if leave_group_out
                    else ()
                ),
            )
            res = f.result
            rec["latency_s"] = time.perf_counter() - t0
            rec.update({f"t_{k}": v for k, v in res.timing_ms.items()})
            rec["verdict"] = res.verdict
            if res.best is not None:
                b = res.best
                rec.update(
                    ok=True,
                    pred_file=b.font_id,
                    pred_family=b.family,
                    pred_weight=b.params.weight,
                    pred_size_css=b.params.size_px / b.params.dpr,
                    pred_tracking_em=b.params.tracking_px / b.params.size_px,
                    pred_hinting=b.params.hinting,
                    pred_advance=b.params.advance_mode,
                    d=b.d_score,
                    pred_text=f.text,
                    k=f.k,
                    outside_top10=f.from_outside_top10,
                    n_cand=len(f.shortlist),
                    cand_json=json.dumps(f.cand_info),
                    meta_json=json.dumps(f.meta_info),
                    retrieval_top1=f.retrieval_designs[0] if f.retrieval_designs else "",
                    retrieval_top10=";".join(f.retrieval_designs[:10]),
                )
                grp = engine.index.group_of
                files = {Path(e.path).name for e in f.shortlist}
                rec["in_sl_file"] = str(r.font_file) in files
                rec["in_sl_group"] = grp.get(str(r.family_slug), "") in {
                    e.group for e in f.shortlist
                }
                rec["n_files"] = len(files)
                pp = next((e.path for e in f.shortlist if Path(e.path).name == b.font_id), None)
                if pp is not None:
                    pf = get_font(pp)
                    rec["pred_wclass"] = pf.os2_weight_class
                    rec["pred_italic"] = (
                        "italic" in pf.style.lower() or "italic" in b.font_id.lower()
                    )
                tp0 = paths.get(str(r.font_file))
                if tp0 is not None:
                    tf = get_font(tp0)
                    rec["true_wclass"] = tf.os2_weight_class
                    rec["true_italic"] = (
                        "italic" in tf.style.lower() or "italic" in str(r.font_file).lower()
                    )
                slug = next((e.slug for e in f.shortlist if Path(e.path).name == b.font_id), "")
                rec["pred_slug"] = slug
                tpath = paths.get(str(r.font_file))
                if tpath is not None:
                    fnt = get_font(tpath)
                    obs_cov = _coverage(str(root / r["image"]), box)
                    ttext = str(r["text"])
                    facts = observed_facts(
                        obs_cov, ttext, measure_line(obs_cov, ttext, engine.cfg), engine.cfg
                    )
                    wt = None if pd.isna(r.weight) else float(r.weight)
                    s, _ = size_seed(fnt, str(r["text"]), facts, wt, dpr, engine.cfg)
                    tsize = float(r.size_px) * dpr
                    rec["seed_ratio"] = tsize / s.size_px
        except Exception as exc:
            rec["error"] = f"{type(exc).__name__}: {exc}"[:200]
            rec["latency_s"] = time.perf_counter() - t0
        out.append(rec)
        if len(out) % 10 == 0:
            log.info("%d/%d", len(out), len(labels))
    return pd.DataFrame(out)


def _coverage(path: str, box: BBox) -> np.ndarray:  # type: ignore[type-arg]
    from typetrace.ingest import load_image, preprocess

    return preprocess(load_image(path), box).coverage


def add_ident(d: pd.DataFrame) -> pd.DataFrame:
    """Identifiability flags and device-px errors (idempotent)."""
    d = identifiability(d)
    dpr_eff = d.dpr * d.image_scale
    n_gaps = (d.text.map(len) - 1).clip(lower=0)
    d["track_err_px"] = (d.pred_tracking_em - d.tracking_em).abs() * d.size_px * dpr_eff * n_gaps
    d["size_err_px"] = (d.pred_size_css - d.size_px).abs() * d.size_sens_px
    return d


def add_weight_exact(d: pd.DataFrame) -> pd.DataFrame:
    """Add the M7.2b weight metrics (owner decision 2026-12-30), 100-scale CSS weights.

    `weight_exact`: predicted CSS weight == true weight on all lines (usWeightClass for a static
    answer/truth, `wght` for a variable one, both snapped to the nearest 100).
    `weight_exact_fam`: the same, only meaningful where `fam_top1` (equivalence-group aware).
    `weight_ok` stays the legacy file-identity metric (`weight_file_exact`).
    """
    pw = d.pred_weight.fillna(d.pred_wclass)
    tw = d.weight.fillna(d.true_wclass)
    ok = d.ok.fillna(False).astype(bool) & pw.notna() & tw.notna()
    d["weight_exact"] = ok & ((pw / 100).round() == (tw / 100).round())
    d["weight_exact_fam"] = d.weight_exact & d.fam_top1
    return d


def score(labels: pd.DataFrame, rows: pd.DataFrame, engine: Engine) -> pd.DataFrame:
    d = labels.merge(rows, on="id", how="left")
    grp = engine.index.group_of
    d["true_group"] = d.family_slug.map(lambda s: grp.get(s, s))
    d["pred_group"] = d.pred_slug.map(lambda s: grp.get(s, s) if isinstance(s, str) else "")
    d["fam_top1"] = d.true_group == d.pred_group
    d["ret_top1"] = (
        d.retrieval_top1.map(lambda x: grp.get(x, x) if isinstance(x, str) else "") == d.true_group
    )
    static = d.weight.isna()
    wexact = np.where(static, d.pred_file == d.font_file, (d.pred_weight - d.weight).abs() <= 50)
    d["weight_ok"] = np.where(d.ok.fillna(False), wexact, False)  # legacy: file identity
    d = add_weight_exact(d)
    d["size_ok"] = (d.pred_size_css - d.size_px).abs() <= 1.0
    d["track_ok"] = (d.pred_tracking_em - d.tracking_em).abs() <= 0.01
    d = add_ident(d)
    d["len_bucket"] = pd.cut(
        d.text_len, [0, 3, 6, 15, 10_000], labels=["1-3", "4-6", "7-15", "16+"]
    )
    return d


def _a(d: pd.DataFrame, col: str) -> float:
    return float(d[col].fillna(False).astype(bool).mean()) if len(d) else float("nan")


def summarize(d: pd.DataFrame, name: str) -> str:
    n = len(d)
    lines = [f"### {name} (n={n})", ""]
    ok = d.ok.fillna(False).astype(bool)
    seed = d.seed_ratio.dropna()
    cov = float(((seed > 0.85) & (seed < 1.15)).mean()) if len(seed) else float("nan")
    ti, si = d[d.track_ident], d[d.size_ident]
    short = d[d.text_len <= 6]
    ocr_ok = d.pred_text.map(lambda t: " ".join(str(t).split())) == d.text.map(
        lambda t: " ".join(str(t).split())
    )
    rows = [
        ["weight exact (>=90%)", float(d.weight_exact.mean())],
        ["weight exact | family correct", float(d.weight_exact[d.fam_top1].mean())],
        ["weight file exact (legacy)", float(d.weight_ok.mean())],
        ["size +-1 css px, identifiable lines (>=90%)", _a(si, "size_ok")],
        ["tracking +-0.01 em, identifiable lines (>=80%)", _a(ti, "track_ok")],
        ["  size, all lines", _a(d, "size_ok")],
        ["  tracking, all lines", _a(d, "track_ok")],
        ["seed coverage +-15% (>=99.5%)", cov],
        ["family top-1 (grouped)", float(d.fam_top1.mean())],
        ["  retrieval-only top-1 (same lines)", float(d.ret_top1.mean())],
        ["family top-1, <= 6 chars", float(short.fam_top1.mean())],
        ["  retrieval-only top-1, <= 6 chars", float(short.ret_top1.mean())],
        [
            "answer from outside retrieval top-10",
            float(d.outside_top10.fillna(False).astype(bool).mean()),
        ],
        ["OCR exact-line accuracy", float(ocr_ok.mean())],
        ["answered", float(ok.mean())],
        ["latency p50 s (<=3)", float(d.latency_s.quantile(0.5))],
        ["latency p95 s", float(d.latency_s.quantile(0.95))],
        [
            "adaptive K=20 lines (share) / p50 s with K=20 / K=10",
            f"{(d.k == 20).mean():.3f} / {d[d.k == 20].latency_s.median():.2f} / {d[d.k == 10].latency_s.median():.2f}",
        ],
    ]
    unid = [
        ["tracking-unidentifiable lines", int((~d.track_ident).sum()), _a(d[~d.track_ident], "track_ok"),
         float(d[~d.track_ident].track_err_px.median()) if (~d.track_ident).any() else float("nan")],
        ["size-unidentifiable lines", int((~d.size_ident).sum()), _a(d[~d.size_ident], "size_ok"),
         float(d[~d.size_ident].size_err_px.median()) if (~d.size_ident).any() else float("nan")],
    ]  # fmt: skip
    lines.append(tabulate(rows, headers=["metric", "value"], floatfmt=".4f", tablefmt="github"))
    lines += [
        "",
        tabulate(
            unid,
            headers=["unidentifiable", "n", "accuracy", "median error px"],
            floatfmt=".3f",
            tablefmt="github",
        ),
    ]
    by = []
    for col in ("len_bucket", "dpr", "hinting", "font_category"):
        for k, g in d.groupby(col, observed=True):
            by.append(
                [
                    col,
                    k,
                    len(g),
                    g.fam_top1.mean(),
                    g.weight_ok.mean(),
                    g.size_ok.fillna(False).mean(),
                    g.track_ok.fillna(False).mean(),
                    g.latency_s.median(),
                ]
            )
    lines += [
        "",
        tabulate(
            by,
            headers=["by", "value", "n", "top1", "weight", "size", "track", "p50 s"],
            floatfmt=".3f",
            tablefmt="github",
        ),
    ]
    return "\n".join(lines)


def main(
    suite: str = "synth-tune",
    n: int = 100,
    stride: int = 0,
    out: Path = Path("data/results/m4"),
    workers: int = 8,
    device: str = "cpu",
    sets: list[str] | None = None,
    name: str = "",
    leave_group_out: bool = False,
    gate_milestone: str = "",
    ids_file: Path | None = None,
) -> None:
    from contextlib import nullcontext

    from bench.generators.synth import GATE_SUITES, gate_read
    from bench.m4_diag import apply_overrides
    from typetrace.config import default_config

    gate = (
        gate_read(gate_milestone, f"bench m4 --suite {suite} --n {n} --name {name} {sets or ''}")
        if suite in GATE_SUITES and gate_milestone
        else nullcontext()
    )
    with gate:  # gate-only suites need a milestone and are logged in docs/reports/gate-reads.md
        labels, root = load_labels(suite)
    if (
        "family_slug" not in labels.columns
    ):  # flat fixture-font suites (synth-hinted): slug = family
        labels["family_slug"] = labels.family.str.lower().str.replace(" ", "", regex=False)
    if ids_file is not None:  # an explicit id list (tune-side experiments)
        keep = set(json.loads(Path(ids_file).read_text()))
        sub = labels[labels.id.isin(keep)].sort_values("id").reset_index(drop=True)
    else:
        stride = stride or max(1, len(labels) // n)
        sub = labels.iloc[::stride].head(n).reset_index(drop=True)
    engine = Engine(
        config=apply_overrides(default_config(), sets or []), workers=workers, device=device
    )
    rows = run_rows(engine, sub, root, out, leave_group_out=leave_group_out)
    out.mkdir(parents=True, exist_ok=True)
    d = score(sub, rows, engine)
    tag = name or f"{suite}-n{n}"
    d.to_parquet(out / f"{tag}.parquet")
    text = summarize(d, suite)
    (out / f"{tag}.md").write_text(text)
    print(text)
