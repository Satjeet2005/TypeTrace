"""M2 gate evaluation on a Synth suite: x-height accuracy and OCR character accuracy.

x-height: error = measured - ground truth (device px of the evaluated image). Measurable lines
are those whose text has a lowercase x-height letter; lines where our estimator returns
"unmeasurable" or mismatching components count as misses (never dropped). OCR accuracy is
1 - CER with CER aggregated as sum(edit distance) / sum(reference length).
"""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
import pandas as pd

from bench.generators.synth import load_labels
from typetrace.config import default_config
from typetrace.errors import TypeTraceError
from typetrace.ingest import load_image, preprocess
from typetrace.models import BBox
from typetrace.text import TesseractOcr, measure_line

log = logging.getLogger(__name__)
MARGIN_PX = 6
XH_TOL_PX = 0.5
SIZE_BUCKETS = ((11, 16), (17, 24), (25, 40), (41, 72))
LEN_BUCKETS = ((1, 3), (4, 6), (7, 15), (16, 99))


def edit_distance(a: str, b: str) -> int:
    """Levenshtein distance."""
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def _bucket(v: float, buckets: tuple[tuple[int, int], ...]) -> str:
    for lo, hi in buckets:
        if lo <= v <= hi:
            return f"{lo}-{hi}"
    return "other"


def weight_bucket(w: float | None) -> str:
    if w is None or pd.isna(w):
        return "n/a"
    return "<300" if w < 300 else "300-600" if w <= 600 else ">600"


def evaluate_row(row: pd.Series, root: Path, ocr: TesseractOcr) -> dict[str, object]:
    cfg = default_config()
    flat_round = cfg.metrics.flat_x_letters
    img = load_image(root / row["image"])
    box = BBox(
        x0=int(row.bbox_x0) - MARGIN_PX,
        y0=int(row.bbox_y0) - MARGIN_PX,
        x1=int(row.bbox_x1) + MARGIN_PX,
        y1=int(row.bbox_y1) + MARGIN_PX,
    )
    out: dict[str, object] = {"id": int(row["id"])}
    try:
        pre = preprocess(img, box)
    except TypeTraceError as exc:
        return {
            **out,
            "error": f"preprocess: {exc}",
            "ocr_text": "",
            "ed": len(row.text),
            "measurable": False,
            "xh_ok": False,
            "xh_ok_1px": False,
            "xh_err": np.nan,
        }
    crop_y0 = pre.bbox_px.y0
    # OCR
    try:
        line = ocr.recognize_line(pre.coverage)
        ocr_text, hyps = line.text, [h[0] for h in line.hypotheses]
    except TypeTraceError as exc:
        ocr_text, hyps, out["error"] = "", [], f"ocr: {exc}"
    out.update(
        ocr_text=ocr_text,
        ed=edit_distance(row.text, ocr_text),
        top3_hit=row.text in hyps[:3],
        exact=ocr_text == row.text,
    )
    # Metrics with ground-truth text (isolates the metric from OCR errors) and with OCR text.
    measurable = any(c in flat_round for c in row.text)
    out["measurable"] = measurable
    for tag, txt in (("", row.text), ("_ocr", ocr_text)):
        try:
            m = measure_line(pre.coverage, txt)
        except TypeTraceError:
            out[f"xh_ok{tag}"] = False
            out[f"xh_err{tag}"] = np.nan
            if tag == "":
                out["xh_ok_1px"] = False
            continue
        err = np.nan if m.x_height_px is None else m.x_height_px - float(row.xheight_px_gt)
        out[f"xh_err{tag}"] = err
        out[f"xh_ok{tag}"] = (
            bool(measurable and abs(err) <= XH_TOL_PX) if not np.isnan(err) else False
        )
        if tag == "":
            out["xh_ok_1px"] = bool(measurable and abs(err) <= 1.0) if not np.isnan(err) else False
        if tag == "":
            out["xh_measured"] = m.x_height_px
            out["xh_note"] = m.x_height_note
            out["baseline_err"] = m.baseline_px - (float(row.baseline_px) - crop_y0)
            out["baseline_meas"] = m.baseline_px
            out["cap_err"] = (
                np.nan if m.cap_height_px is None else m.cap_height_px - float(row.capheight_px_gt)
            )
            out["stroke_px"] = m.stroke_width_px
            out["unmeasurable_reported"] = m.x_height_status == "unmeasurable"
    return out


def breakdown(df: pd.DataFrame, by: str) -> pd.DataFrame:
    """Per-group x-height pass rate (measurable lines) and OCR accuracy (1 - CER)."""
    rows = []
    for key, g in df.groupby(by, sort=True, observed=True):
        gm = g[g.measurable]
        rows.append(
            {
                by: key,
                "n": len(g),
                "n_xh": len(gm),
                "xh_pass": float(gm.xh_ok.mean()) if len(gm) else np.nan,
                "xh_pass_1px": float(gm.xh_ok_1px.mean()) if len(gm) else np.nan,
                "ocr_acc": 1.0 - g.ed.sum() / max(g.text_len.sum(), 1),
                "ocr_exact": float(g.exact.mean()),
            }
        )
    return pd.DataFrame(rows)


def run_m2(
    suite: str, report_dir: Path, worst_dir: Path | None = None, workers: int = 8
) -> pd.DataFrame:
    labels, root = load_labels(suite)
    ocr = TesseractOcr()
    with ThreadPoolExecutor(workers) as ex:
        res = list(ex.map(lambda r: evaluate_row(r, root, ocr), [r for _, r in labels.iterrows()]))
    df = labels.merge(pd.DataFrame(res), on="id")
    df["size_bucket"] = df.size_px.map(lambda v: _bucket(v, SIZE_BUCKETS))
    df["weight_bucket"] = df.weight.map(weight_bucket)
    df["len_bucket"] = df.text_len.map(lambda v: _bucket(v, LEN_BUCKETS))
    df["dpr_s"] = df.dpr.astype(str)
    report_dir.mkdir(parents=True, exist_ok=True)
    df.to_parquet(report_dir / f"{suite}_m2.parquet")

    meas = df[df.measurable]
    lines = [f"# M2 evaluation: {suite} ({len(df)} samples)\n"]
    lines.append(
        f"- x-height within ±{XH_TOL_PX} px on measurable lines: **{meas.xh_ok.mean():.4f}** "
        f"({int(meas.xh_ok.sum())}/{len(meas)}); gate ≥ 0.95\n"
        f"- measurable lines (text has a flat-topped x-height letter, one of "
        f"{default_config().metrics.flat_x_letters!r}): {len(meas)}/{len(df)} "
        f"({len(meas) / len(df):.1%}); the rest are reported unmeasurable with the cap-height fallback\n"
        f"- x-height within ±1.0 px (informational): {meas.xh_ok_1px.mean():.4f}\n"
        f"- same, using OCR text instead of ground-truth text: {meas.xh_ok_ocr.mean():.4f}\n"
        f"- OCR character accuracy (1 - CER): **{1 - df.ed.sum() / df.text_len.sum():.4f}**; gate ≥ 0.98\n"
        f"- OCR exact-line rate: {df.exact.mean():.4f}; top-3 hit on ≤3-char strings: "
        f"{df[df.text_len <= 3].top3_hit.mean():.4f}\n"
        f"- non-measurable lines (no x-height letters): {int((~df.measurable).sum())}; "
        f"x-height reported unmeasurable on measurable lines: "
        f"{int(meas.unmeasurable_reported.sum())}\n"
        f"- x-height error (measured lines): mean {meas.xh_err.mean():+.3f} px, "
        f"median {meas.xh_err.median():+.3f}, p95 |err| {meas.xh_err.abs().quantile(0.95):.3f}\n"
        f"- baseline error: median {df.baseline_err.median():+.3f} px, p95 |err| "
        f"{df.baseline_err.abs().quantile(0.95):.3f}\n"
    )
    for col, name in (
        ("size_bucket", "size bucket (CSS px)"),
        ("weight_bucket", "weight bucket"),
        ("dpr_s", "DPR"),
        ("hinting", "Chromium hinting flag"),
        ("degradation", "degradation"),
        ("len_bucket", "text length"),
    ):
        lines += [f"\n## By {name}\n", breakdown(df, col).round(4).to_markdown(index=False)]
    text = "\n".join(lines)
    (report_dir / f"{suite}_m2.md").write_text(text)
    print(text)
    if worst_dir is not None:
        save_worst(df, labels, root, worst_dir, suite)
    return df


def _pad_to(a: np.ndarray, w: int) -> np.ndarray:  # type: ignore[type-arg]
    return np.pad(a, ((0, 0), (0, w - a.shape[1]), (0, 0)), constant_values=255)


def save_worst(df: pd.DataFrame, labels: pd.DataFrame, root: Path, out: Path, suite: str) -> None:
    """Save the 5 worst x-height errors and the 5 worst OCR lines as annotated images."""
    out.mkdir(parents=True, exist_ok=True)
    meas = df[df.measurable].copy()
    meas["abs_err"] = meas.xh_err.abs().fillna(99.0)
    picks = [("xh", r) for _, r in meas.nlargest(5, "abs_err").iterrows()]
    df = df.assign(cer=df.ed / df.text_len)
    picks += [("ocr", r) for _, r in df.nlargest(5, "cer").iterrows()]
    for rank, (kind, r) in enumerate(picks, 1):
        img = cv2.imread(str(root / r["image"]))
        x0, y0 = int(r.bbox_x0) - MARGIN_PX, int(r.bbox_y0) - MARGIN_PX
        crop = img[
            max(y0, 0) : int(r.bbox_y1) + MARGIN_PX, max(x0, 0) : int(r.bbox_x1) + MARGIN_PX
        ].copy()
        k = max(1, int(600 / max(crop.shape[1], 1)) if crop.shape[1] < 600 else 1)
        k = min(k, 8)
        crop = cv2.resize(crop, None, fx=k, fy=k, interpolation=cv2.INTER_NEAREST)
        yb = (float(r.baseline_px) - max(y0, 0)) * k
        cv2.line(crop, (0, round(yb)), (crop.shape[1], round(yb)), (0, 160, 0), 1)
        gt = yb - float(r.xheight_px_gt) * k
        cv2.line(crop, (0, round(gt)), (crop.shape[1], round(gt)), (255, 0, 0), 1)
        if not pd.isna(r.get("xh_measured", np.nan)) and r.get("xh_measured") is not None:
            ym = (float(r.baseline_meas) - float(r.xh_measured)) * k
            cv2.line(crop, (0, round(ym)), (crop.shape[1], round(ym)), (0, 0, 255), 1)
        cap = np.full((46, max(crop.shape[1], 520), 3), 255, np.uint8)
        cv2.putText(
            cap,
            f"{kind} #{r['id']} {r.family} w{int(r.weight)} {r.size_px}px dpr{r.dpr} {r.hinting} {r.degradation}",
            (4, 16),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.45,
            (0, 0, 0),
            1,
        )
        cv2.putText(
            cap,
            f"gt={r.text!r} ocr={r.ocr_text!r} xh_err={r.xh_err:+.2f}"[:90],
            (4, 36),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.45,
            (0, 0, 0),
            1,
        )
        w = max(crop.shape[1], cap.shape[1])
        cv2.imwrite(
            str(out / f"{suite}_{rank:02d}_{kind}_{int(r['id'])}.png"),
            np.concatenate([_pad_to(cap, w), _pad_to(crop, w)], axis=0),
        )
