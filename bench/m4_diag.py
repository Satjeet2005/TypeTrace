"""M4 diagnostic pass: OCR / oracle-text / oracle-family runs, failure attribution, latency."""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path

import numpy as np
import pandas as pd
from tabulate import tabulate

from bench.generators.synth import load_labels
from bench.m4_eval import add_ident, run_rows, score
from typetrace.config import Config, default_config
from typetrace.pipeline import Engine

log = logging.getLogger(__name__)
OUT = Path("data/results/m4-diag")
BASE = OUT  # run directories live under ``OUT / tag`` for tagged runs

# name -> (text from OCR, force truth family into shortlist, restrict shortlist to: "" | family | file)
MODES: dict[str, tuple[bool, bool, str]] = {
    "a_ocr": (True, False, ""),
    "b_oracle_text": (False, False, ""),
    "c_oracle_family": (False, True, ""),
    "d_family_only": (False, True, "family"),
    "d_file_only": (False, True, "file"),
}
DEFAULT_MODES = "a_ocr,b_oracle_text,c_oracle_family,d_family_only,d_file_only"


def stratified_ids(labels: pd.DataFrame, n: int, seed: int = 4242) -> list[int]:
    """``n`` ids spread over length bucket x size bucket x DPR x hinting (round-robin by cell)."""
    d = labels.copy()
    d["lb"] = pd.cut(d.text_len, [0, 3, 6, 15, 10_000], labels=False)
    d["sb"] = pd.cut(d.size_px, [0, 16, 32, 10_000], labels=False)
    rng = np.random.default_rng(seed)
    cells = {
        k: list(rng.permutation(g.id.to_numpy()))
        for k, g in d.groupby(["lb", "sb", "dpr", "hinting"])
    }
    order = sorted(cells)
    out: list[int] = []
    while len(out) < n and any(cells.values()):
        for k in order:
            if cells[k] and len(out) < n:
                out.append(int(cells[k].pop()))
    return sorted(out)


def attribute(d: pd.DataFrame) -> pd.Series:
    """Failure bucket per row of a scored mode-(a) frame; ``""`` for rows that pass."""
    passed = d.fam_top1 & d.weight_ok & d.size_ok.fillna(False) & d.track_ok.fillna(False)
    norm = lambda t: " ".join(str(t).split())  # noqa: E731
    ocr_bad = d.pred_text.map(norm) != d.text.map(norm)
    seed_bad = ~((d.seed_ratio > 0.85) & (d.seed_ratio < 1.15)) & d.seed_ratio.notna()
    same_group = d.fam_top1
    lab = []
    for i in d.index:
        if passed[i]:
            lab.append("")
        elif ocr_bad[i]:
            lab.append("ocr_error")
        elif not d.in_sl_group[i]:
            lab.append("shortlist_miss")
        elif same_group[i] and d.pred_file[i] != d.font_file[i]:
            if bool(d.pred_italic[i]) != bool(d.true_italic[i]):
                lab.append("wrong_instance:italic_upright")
            else:
                lab.append("wrong_instance:adjacent_weight")
        elif seed_bad[i]:
            lab.append("seed_out_of_bounds")
        else:
            lab.append("fit_objective")
    return pd.Series(lab, index=d.index)


def _acc(d: pd.DataFrame, col: str) -> float:
    return float(d[col].fillna(False).astype(bool).mean()) if len(d) else float("nan")


def metrics_row(d: pd.DataFrame) -> dict[str, float]:
    seed = d.seed_ratio.dropna()
    return {
        "n": len(d),
        "weight": float(d.weight_ok.mean()),
        "size": float(d.size_ok.fillna(False).mean()),
        "tracking": float(d.track_ok.fillna(False).mean()),
        "seed_cov": float(((seed > 0.85) & (seed < 1.15)).mean()) if len(seed) else float("nan"),
        "fam_top1": float(d.fam_top1.mean()),
        "w|fam": float(d[d.fam_top1].weight_ok.mean()) if d.fam_top1.any() else float("nan"),
        "s|fam": float(d[d.fam_top1].size_ok.fillna(False).mean())
        if d.fam_top1.any()
        else float("nan"),
        "t|fam": float(d[d.fam_top1].track_ok.fillna(False).mean())
        if d.fam_top1.any()
        else float("nan"),
        "t_id": _acc(d[d.track_ident], "track_ok"),
        "s_id": _acc(d[d.size_ident], "size_ok"),
        "p50_s": float(d.latency_s.median()),
        "p95_s": float(d.latency_s.quantile(0.95)),
    }


def abc_table(frames: dict[str, pd.DataFrame]) -> str:
    rows = []
    for scope in ["all", "1-3", "4-6", "7-15", "16+"]:
        for name, d in frames.items():
            sub = d if scope == "all" else d[d.len_bucket.astype(str) == scope]
            if len(sub):
                rows.append([scope, name, *metrics_row(sub).values()])
    return tabulate(
        rows,
        headers=[
            "len",
            "run",
            "n",
            "weight",
            "size",
            "tracking",
            "seed cov",
            "fam top-1",
            "w|fam",
            "s|fam",
            "t|fam",
            "t ident",
            "s ident",
            "p50 s",
            "p95 s",
        ],
        floatfmt=".3f",
        tablefmt="github",
    )


def unident_table(frames: dict[str, pd.DataFrame]) -> str:
    """Unidentifiable lines shown alongside: count, accuracy and median error in device px."""
    rows = []
    for name, d in frames.items():
        tu, su = d[~d.track_ident], d[~d.size_ident]
        rows.append(
            [
                name,
                len(tu),
                _acc(tu, "track_ok"),
                float(tu.track_err_px.median()) if len(tu) else float("nan"),
                len(su),
                _acc(su, "size_ok"),
                float(su.size_err_px.median()) if len(su) else float("nan"),
            ]
        )
    return tabulate(
        rows,
        headers=[
            "run",
            "n track-unid",
            "tracking ok",
            "median width err px",
            "n size-unid",
            "size ok",
            "median height err px",
        ],
        floatfmt=".3f",
        tablefmt="github",
    )


def weight_confusion(d: pd.DataFrame) -> tuple[str, int, int]:
    s = d[d.weight.isna() & d.ok.fillna(False).astype(bool) & d.true_wclass.notna()]
    cm = pd.crosstab(s.true_wclass.astype(int), s.pred_wclass.astype(int))
    ital = int((s.true_italic != s.pred_italic).sum())
    n = len(s)
    return tabulate(cm, headers="keys", tablefmt="github"), ital, n


def apply_overrides(cfg: Config, sets: list[str]) -> Config:
    """``section.key=json`` overrides applied to a config copy (benchmarks only)."""
    for item in sets:
        key, _, val = item.partition("=")
        sec, _, name = key.partition(".")
        section = getattr(cfg, sec)
        cfg = cfg.model_copy(update={sec: section.model_copy(update={name: json.loads(val)})})
    return cfg


def run_modes(
    n: int,
    workers: int,
    device: str = "cpu",
    modes: list[str] | None = None,
    sets: list[str] | None = None,
) -> None:
    labels, root = load_labels("synth-tune")
    OUT.mkdir(parents=True, exist_ok=True)
    ids = stratified_ids(labels, n)
    (OUT / "ids.json").write_text(json.dumps(ids))
    sub = labels[labels.id.isin(ids)].reset_index(drop=True)
    engine = Engine(
        config=apply_overrides(default_config(), sets or []), workers=workers, device=device
    )
    for name in modes or list(MODES):
        ocr, force, only = MODES[name]
        t0 = time.time()
        rows = run_rows(
            engine, sub, root, OUT, text_from_ocr=ocr, force_truth_family=force, only=only
        )
        d = score(sub, rows, engine)
        d.to_parquet(OUT / f"{name}.parquet")
        log.info("%s done in %.0fs", name, time.time() - t0)


def report() -> str:
    frames = {
        k: add_ident(pd.read_parquet(OUT / f"{k}.parquet"))
        for k in MODES
        if (OUT / f"{k}.parquet").exists()
    }
    out = ["## a / b / c / d", "", abc_table(frames)]
    out += [
        "",
        "## Unidentifiable lines (shown alongside; excluded from the 't ident' / 's ident' gates)",
        "",
        unident_table(frames),
    ]
    a = frames.get("a_ocr")
    if a is not None:
        rt = [
            [sc, float((a if sc == "all" else a[a.len_bucket.astype(str) == sc]).ret_top1.mean())]
            for sc in ["all", "1-3", "4-6", "7-15", "16+"]
        ]
        out += ["", "## Retrieval-only top-1 (grouped, same lines)", ""]
        out.append(tabulate(rt, headers=["len", "top-1"], floatfmt=".3f", tablefmt="github"))
        a = a.assign(fail=attribute(a))
        fails = a[a.fail != ""]
        out += ["", f"## Failure attribution (run a: {len(fails)} of {len(a)} lines fail)", ""]
        tab = fails.fail.value_counts().rename_axis("cause").reset_index(name="lines")
        tab["share"] = tab.lines / max(len(fails), 1)
        out.append(
            tabulate(tab, headers="keys", floatfmt=".3f", tablefmt="github", showindex=False)
        )
        cm, ital, n = weight_confusion(a)
        out += [
            "",
            f"## Weight confusion (static families; rows true, cols predicted; n={n})",
            "",
            cm,
        ]
        out += ["", f"Italic/upright confusions: {ital} of {n} static-family lines."]
    return "\n".join(out)


VARIANTS = {
    "baseline": (False, False),
    "halving": (True, False),
    "piecewise": (False, True),
    "halving+piecewise": (True, True),
}


def run_latency(workers: int, step: int = 3, device: str = "cpu") -> str:
    """Latency (and accuracy) of the search-strategy variants on every ``step``-th diag line."""
    labels, root = load_labels("synth-tune")
    ids = json.loads((OUT / "ids.json").read_text())[::step]
    sub = labels[labels.id.isin(ids)].reset_index(drop=True)
    base = Engine(workers=0, device=device)  # only to score (group map); not used for fitting
    cfg0 = base.cfg
    frames: dict[str, pd.DataFrame] = {}
    for name, (hv, pw) in VARIANTS.items():
        cfg = cfg0.model_copy(
            update={"search": cfg0.search.model_copy(update={"halving": hv, "piecewise": pw})}
        )
        eng = Engine(config=cfg, workers=workers, device=device)
        try:
            rows = run_rows(eng, sub, root, OUT, text_from_ocr=True)
        finally:
            eng.close()
        d = score(sub, rows, base)
        d.to_parquet(OUT / f"lat_{name}.parquet")
        frames[name] = d
    out = []
    for name, d in frames.items():
        for sc in ["all", "1-3", "4-6", "7-15", "16+"]:
            sub_d = d if sc == "all" else d[d.len_bucket.astype(str) == sc]
            if len(sub_d):
                out.append([name, sc, *metrics_row(sub_d).values()])
    text = tabulate(
        out,
        headers=[
            "variant",
            "len",
            "n",
            "weight",
            "size",
            "tracking",
            "seed cov",
            "top-1",
            "w|fam",
            "s|fam",
            "t|fam",
            "t ident",
            "s ident",
            "p50 s",
            "p95 s",
        ],
        floatfmt=".3f",
        tablefmt="github",
    )
    (OUT / "latency.md").write_text(text)
    return text


def run_tune(n: int, workers: int, name: str = "tune_a", device: str = "cpu") -> None:
    """Calibration run (OCR text) on stratified lines that are NOT in the diagnostic sample."""
    labels, root = load_labels("synth-tune")
    diag = set(json.loads((OUT / "ids.json").read_text()))
    rest = labels[~labels.id.isin(diag)]
    ids = stratified_ids(rest, n, seed=9191)
    (OUT / "tune_ids.json").write_text(json.dumps(ids))
    sub = labels[labels.id.isin(ids)].reset_index(drop=True)
    engine = Engine(workers=workers, device=device)
    rows = run_rows(engine, sub, root, OUT, text_from_ocr=True)
    score(sub, rows, engine).to_parquet(OUT / f"{name}.parquet")


def tune_fusion(name: str = "tune_a") -> dict[str, list[float]]:
    """Per-bucket alpha maximising grouped top-1 on the calibration run (ties -> larger alpha)."""
    d = pd.read_parquet(OUT / f"{name}.parquet")
    d = d[d.ok.fillna(False).astype(bool)].copy()
    d["n_chars"] = d.text.map(lambda t: len(str(t).replace(" ", "")))
    edges = [3, 6, 15]
    grid = [0.0, 0.05, 0.1, 0.2, 0.3, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 5.0, 10.0, 100.0]
    best_alpha: list[float] = []
    table = []
    for bi in range(len(edges) + 1):
        lo = 0 if bi == 0 else edges[bi - 1]
        hi = edges[bi] if bi < len(edges) else 10_000
        sub = d[(d.n_chars > lo) & (d.n_chars <= hi)]
        res = []
        for a in grid:
            hit = 0
            for _, r in sub.iterrows():
                cands = json.loads(r.cand_json)
                meta = json.loads(r.meta_json)
                if not cands:
                    continue
                sc = [
                    c["d"]
                    + a * (meta["top_sim"] - (meta["floor_sim"] if c["sim"] is None else c["sim"]))
                    for c in cands
                ]
                k = int(np.argmin(sc))
                hit += int(cands[k]["group"] == r.true_group)
            res.append((a, hit / max(len(sub), 1)))
        top = max(v for _, v in res)
        a_best = max(a for a, v in res if v >= top - 1e-9)
        best_alpha.append(a_best)
        table.append(
            [
                f"{lo + 1}-{hi if hi < 10_000 else '+'}",
                len(sub),
                float(sub.ret_top1.mean()),
                res[0][1],
                top,
                a_best,
            ]
        )
    print(
        tabulate(
            table,
            headers=["chars", "n", "retrieval top-1", "fit-only (alpha 0)", "best fused", "alpha"],
            floatfmt=".3f",
            tablefmt="github",
        )
    )
    return {"alpha": best_alpha}


def run_tune_fit(sets: list[str], name: str, workers: int = 4) -> dict[str, float]:
    """Truth-file-only parameter recovery on the calibration lines (never the diagnostic 300)."""
    labels, root = load_labels("synth-tune")
    ids = json.loads((BASE / "tune_ids.json").read_text())
    sub = labels[labels.id.isin(ids)].reset_index(drop=True)
    engine = Engine(config=apply_overrides(default_config(), sets), workers=workers, device="cpu")
    rows = run_rows(
        engine, sub, root, BASE, text_from_ocr=False, force_truth_family=True, only="file"
    )
    d = add_ident(score(sub, rows, engine))
    (BASE / "tune_fit").mkdir(exist_ok=True)
    d.to_parquet(BASE / "tune_fit" / f"{name}.parquet")
    ok = d.ok.fillna(False).astype(bool)
    res = {
        "answered": float(ok.mean()),
        "weight": float(d.weight_ok.mean()),
        "size_id": _acc(d[d.size_ident], "size_ok"),
        "track_id": _acc(d[d.track_ident], "track_ok"),
        "all3": float(
            (
                d.weight_ok & d.size_ok.fillna(False) & (d.track_ok.fillna(False) | ~d.track_ident)
            ).mean()
        ),
        "median_d": float(d.d.median()),
        "p50_s": float(d.latency_s.median()),
    }
    print(name, json.dumps({k: round(v, 3) for k, v in res.items()}))
    return res
