"""Optimiser-vs-objective split and identifiability analyses on saved M4 diagnostic runs."""

from __future__ import annotations

import glob
from pathlib import Path

import numpy as np
import pandas as pd
from tabulate import tabulate

from typetrace.config import Config, default_config
from typetrace.fit.objective import evaluate, make_observation
from typetrace.fit.search import get_font
from typetrace.ingest import load_image, preprocess
from typetrace.models import BBox, RenderParams
from typetrace.text import measure_line

MARGIN_PX = 6
TOL_PX = 0.5  # identifiability threshold in device px


def identifiability(d: pd.DataFrame) -> pd.DataFrame:
    """Add device-px sensitivities and identifiability flags (needs label columns)."""
    d = d.copy()
    dpr_eff = d.dpr * d.image_scale
    size_dev = d.size_px * dpr_eff
    n_gaps = (d.text.map(len) - 1).clip(lower=0)
    d["track_sens_px"] = 0.01 * size_dev * n_gaps
    ink_h = (d.bbox_y1 - d.bbox_y0).astype(float)
    d["size_sens_px"] = ink_h / d.size_px  # device px of ink height per CSS px of size
    d["track_ident"] = d.track_sens_px >= TOL_PX
    d["size_ident"] = d.size_sens_px >= TOL_PX
    return d


def _paths() -> dict[str, str]:
    return {Path(p).name: p for p in glob.glob("data/fonts/**/*.ttf", recursive=True)}


def d_split(d: pd.DataFrame, root: Path, cfg: Config | None = None) -> pd.DataFrame:
    """For failing lines of a truth-file-only run: D at the true vs the found parameters."""
    cfg = cfg or default_config()
    paths = _paths()
    fail = d[
        ~(d.weight_ok & d.size_ok.fillna(False) & d.track_ok.fillna(False)) & d.ok.fillna(False)
    ]
    rows = []
    for _, r in fail.iterrows():
        dpr = float(r.dpr) * float(r.image_scale)
        box = BBox(
            x0=max(0, int(r.bbox_x0) - MARGIN_PX),
            y0=max(0, int(r.bbox_y0) - MARGIN_PX),
            x1=int(r.bbox_x1) + MARGIN_PX,
            y1=int(r.bbox_y1) + MARGIN_PX,
        )
        cov = preprocess(load_image(root / r["image"]), box).coverage
        text = str(r["text"])
        try:
            obs = make_observation(cov, measure_line(cov, text, cfg).baseline_px, cfg)
            font = get_font(paths[str(r.font_file)])
            w = None if pd.isna(r.weight) else float(r.weight)
            sz = float(r.size_px) * dpr
            true_p = RenderParams(
                size_px=sz,
                weight=w,
                tracking_px=float(r.tracking_em) * sz,
                hinting="light" if r.hinting == "slight" else "none",
                dpr=dpr,
            )
            psz = float(r.pred_size_css) * dpr
            found_p = RenderParams(
                size_px=psz,
                weight=None
                if r.pred_weight is None or pd.isna(r.pred_weight)
                else float(r.pred_weight),
                tracking_px=float(r.pred_tracking_em) * psz,
                hinting=r.pred_hinting,
                advance_mode=r.pred_advance,
                dpr=dpr,
            )
            dt = evaluate(obs, font, text, true_p, cfg).terms.d
            df = evaluate(obs, font, text, found_p, cfg).terms.d
        except Exception:
            continue
        rows.append({"id": r["id"], "d_true": dt, "d_found": df, "size_dev": sz})
    out = pd.DataFrame(rows)
    if len(out):
        out["kind"] = np.where(out.d_true < out.d_found - 1e-4, "optimiser miss", "objective miss")
        out["size_bucket"] = pd.cut(
            out.size_dev,
            [0, 24, 40, 64, 100, 10_000],
            labels=["<=24", "24-40", "40-64", "64-100", ">100"],
        ).astype(str)
    return out


def d_split_table(out: pd.DataFrame) -> str:
    t = pd.crosstab(out.size_bucket, out.kind, margins=True).reset_index()
    return tabulate(t, headers="keys", tablefmt="github", showindex=False)
