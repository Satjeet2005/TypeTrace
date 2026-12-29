"""M7.0 gate report: v0.1 vs v0.2 on the gate sets (reads gate RUN results, once per milestone).

Reads per-line result files that `typetrace bench m4 --gate-milestone ...` wrote for the gate-only
suites (each such run is logged in docs/reports/gate-reads.md), the two tune calibrations (JSON from
scripts/calibrate_verdict.py) and the tune runs for the distribution plot. Nothing is fitted here.

  uv run --no-sync python scripts/gate_report.py --out docs/reports/M7.0-gates.md
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
from scipy.stats import binomtest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from calibrate_verdict import group_sizes, verdicts  # noqa: E402

from bench.compare import paired  # noqa: E402

R = ROOT / "data" / "results" / "m7"
GATE_TOP1 = 0.875
GATE_SLICE_PT = 0.05
GATE_PRECISION = 0.98


def load(name: str) -> pd.DataFrame:
    d = pd.read_parquet(R / f"{name}.parquet")
    d["top_sim"] = [json.loads(m)["top_sim"] if isinstance(m, str) else np.nan for m in d.meta_json]
    return d


def wilson(k: int, n: int) -> tuple[float, float]:
    if n == 0:
        return 0.0, 0.0
    p, z = k / n, 1.96
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * ((p * (1 - p) + z * z / (4 * n)) / n) ** 0.5
    return (c - h) / d, (c + h) / d


def rate(k: int, n: int) -> str:
    lo, hi = wilson(k, n)
    return f"{k / n:.3f} [{lo:.3f}, {hi:.3f}] ({k}/{n})"


def open_metrics(d: pd.DataFrame) -> dict[str, float]:
    v = d.verdict.fillna("none")
    n = len(d)
    return {
        "n": n,
        "unknown": int((v == "unknown").sum()),
        "match": int((v == "match").sum()),
        "equivalent_set": int((v == "equivalent_set").sum()),
    }


def in_index_metrics(d: pd.DataFrame) -> dict[str, object]:
    fam = d.fam_top1.fillna(False).astype(bool)
    m = d.verdict == "match"
    n = len(d)
    out: dict[str, object] = {
        "top1": (int(fam.sum()), n),
        "match_precision": (int(fam[m].sum()), int(m.sum())),
    }
    for b in ("1-3", "4-6", "7-15", "16+"):
        s = d.len_bucket.astype(str) == b
        out[f"top1 {b}"] = (int(fam[s].sum()), int(s.sum()))
    return out


def mcnemar(a: pd.Series, b: pd.Series) -> tuple[int, int, float]:  # type: ignore[type-arg]
    g, ls = int((~a & b).sum()), int((a & ~b).sum())
    return g, ls, (binomtest(min(g, ls), g + ls, 0.5).pvalue if g + ls else 1.0)


def histogram_png(series: dict[str, np.ndarray], path: Path, w: float) -> None:  # type: ignore[type-arg]
    W, H, pad = 900, 420, 50
    img = np.full((H, W, 3), 255, np.uint8)
    hi = max(float(np.quantile(v, 0.995)) for v in series.values())
    bins = np.linspace(0, hi, 41)
    colors = [(200, 120, 30), (60, 60, 200), (40, 160, 60), (160, 40, 160)]
    peak = 0.0
    hists = {}
    for k, v in series.items():
        h, _ = np.histogram(np.clip(v, 0, hi), bins=bins)
        hists[k] = h / h.sum()
        peak = max(peak, hists[k].max())
    for i, (k, h) in enumerate(hists.items()):
        pts = [
            (int(pad + (j + 0.5) / 40 * (W - 2 * pad)), int(H - pad - h[j] / peak * (H - 2 * pad)))
            for j in range(40)
        ]
        cv2.polylines(img, [np.array(pts)], False, colors[i], 2)
        cv2.putText(img, f"{k} (n={len(series[k])})", (pad + 10, 28 + 18 * i),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, colors[i], 1)  # fmt: skip
    cv2.line(img, (pad, H - pad), (W - pad, H - pad), (0, 0, 0), 1)
    cv2.putText(img, f"score = D + {w:g} * (1 - top_sim)   (0 .. {hi:.2f}), share of lines per bin",
                (pad, H - 15), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 0), 1)  # fmt: skip
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(path), img)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=ROOT / "docs/reports/M7.0-gates.md")
    ap.add_argument(
        "--plot", type=Path, default=ROOT / "docs/reports/img/m7.0-score-distributions.png"
    )
    a = ap.parse_args()
    v1v, v1u = load("v01-val2"), load("v01-unknown2")
    v2v, v2u = load("v02-val2"), load("v02-unknown2")
    c1 = json.loads((R / "calib-v01.json").read_text())
    c2 = json.loads((R / "calib-v02.json").read_text())
    L: list[str] = ["# M7.0 gate numbers (synth-val2, synth-unknown2; one read each per engine)\n"]

    # ---- in-index
    i1, i2 = in_index_metrics(v1v), in_index_metrics(v2v)
    L += ["## In-index (synth-val2)\n", "| metric | v0.1 | v0.2 |", "|---|---|---|"]
    for k in i1:
        L.append(f"| {k} | {rate(*i1[k])} | {rate(*i2[k])} |")  # type: ignore[misc]
    # ---- open set
    o1, o2 = open_metrics(v1u), open_metrics(v2u)
    L += [
        "\n## Open set (synth-unknown2, 30 held-out families)\n",
        "| metric | v0.1 (own refit) | v0.2 (own refit) |",
        "|---|---|---|",
    ]
    for k, lab in (
        ("unknown", "correct unknown"),
        ("match", "false match"),
        ("equivalent_set", "equivalent_set"),
    ):
        L.append(f"| {lab} | {rate(int(o1[k]), int(o1['n']))} | {rate(int(o2[k]), int(o2['n']))} |")

    # ---- paired McNemar vs v0.1
    both = v1v.merge(v2v, on="id", suffixes=("0", "1"))
    rows = paired(v1v, v2v)
    L += ["\n## Paired comparison v0.2 vs v0.1 (exact McNemar, same lines)\n",
          "| bucket | metric | n | v0.1 | v0.2 | gained | lost | p | note |", "|---|---|---|---|---|---|---|---|---|"]  # fmt: skip
    sig_drops = []
    for r in rows:
        note = "SIGNIFICANT DROP (p<0.05)" if (r[6] > r[5] and r[7] < 0.05) else r[8]
        if note.startswith("SIGNIFICANT"):
            sig_drops.append(f"{r[0]}/{r[1]}")
        L.append("| " + " | ".join(str(x) for x in r[:8]) + f" | {note} |")
    del both

    # ---- gates
    top2 = i2["top1"][0] / i2["top1"][1]  # type: ignore[index]
    s1 = i1["top1 1-3"][0] / i1["top1 1-3"][1]  # type: ignore[index]
    s2 = i2["top1 1-3"][0] / i2["top1 1-3"][1]  # type: ignore[index]
    prec = i2["match_precision"][0] / max(1, i2["match_precision"][1])  # type: ignore[index]
    cu1, cu2 = o1["unknown"] / o1["n"], o2["unknown"] / o2["n"]
    fm1, fm2 = o1["match"] / o1["n"], o2["match"] / o2["n"]
    gates = [
        (f"val2 family top-1 >= {GATE_TOP1}", top2 >= GATE_TOP1, f"{top2:.3f}"),
        (
            f"1-3 char slice >= v0.1 + {GATE_SLICE_PT:.2f}",
            s2 >= s1 + GATE_SLICE_PT,
            f"{s2:.3f} vs {s1:.3f} + 0.05",
        ),
        ("correct-unknown >= clean v0.1 - 1 pt", cu2 >= cu1 - 0.01, f"{cu2:.3f} vs {cu1:.3f}"),
        ("false match <= clean v0.1", fm2 <= fm1, f"{fm2:.3f} vs {fm1:.3f}"),
        (f"in-index match precision >= {GATE_PRECISION}", prec >= GATE_PRECISION, f"{prec:.3f}"),
        ("no significant per-slice drop vs v0.1", not sig_drops, ", ".join(sig_drops) or "none"),
    ]
    L = [L[0], "## Gates\n", "| gate | met | value |", "|---|---|---|",
         *[f"| {g} | {'yes' if ok else '**NO**'} | {v} |" for g, ok, v in gates], "", *L[1:]]  # fmt: skip

    # ---- trade-off (thresholds from the tune calibration; not used to choose)
    sizes = group_sizes()
    for tag, c, dv, du in (("v0.2", c2, v2v, v2u), ("v0.1", c1, v1v, v1u)):
        L += [f"\n## Threshold trade-off, {tag} (w, tau from the tune calibration; reported on the gate sets)\n",
              "| w | tau (tune) | in-index unknown (val2) | in-index match precision (val2) | open-set false match | open-set correct unknown |",
              "|---|---|---|---|---|---|"]  # fmt: skip
        dvo = dv[dv.ok.fillna(False).astype(bool)].reset_index(drop=True)
        duo = du[du.ok.fillna(False).astype(bool)].reset_index(drop=True)
        for g in c["w_grid"]:
            vv = verdicts(dvo, g["w"], g["tau"], c["match_max_d"], c["equivalent_delta"], sizes)
            vu = verdicts(duo, g["w"], g["tau"], c["match_max_d"], c["equivalent_delta"], sizes)
            m = (vv == "match").values
            fam = dvo.fam_top1.astype(bool).values
            chosen = " **(chosen)**" if g["w"] == c["unknown_sim_weight"] else ""
            L.append(f"| {g['w']:g}{chosen} | {g['tau']:.3f} | {(vv == 'unknown').mean():.3f} | "
                     f"{fam[m].mean() if m.any() else float('nan'):.3f} | {(vu == 'match').mean():.3f} | "
                     f"{(vu == 'unknown').mean():.3f} |")  # fmt: skip

    # ---- plot
    w2 = float(c2["unknown_sim_weight"])
    tune_in = load("tune-v02")
    tune_lgo = load("tune-v02-lgo")
    sc = lambda d: (d.d + w2 * (1 - d.top_sim)).dropna().values  # noqa: E731
    series = {
        "in-index (synth-tune)": sc(tune_in[tune_in.ok.fillna(False).astype(bool)]),
        "simulated open (tune, group removed)": sc(
            tune_lgo[tune_lgo.ok.fillna(False).astype(bool)]
        ),
        "held-out families (synth-unknown2)": sc(v2u[v2u.ok.fillna(False).astype(bool)]),
        "in-index (synth-val2)": sc(v2v[v2v.ok.fillna(False).astype(bool)]),
    }
    histogram_png(series, a.plot, w2)
    q = pd.DataFrame(
        {k: pd.Series(v).quantile([0.1, 0.25, 0.5, 0.75, 0.9]) for k, v in series.items()}
    ).round(3)
    L += [f"\n## Score distributions (v0.2, w = {w2:g})\n", f"![score distributions]({a.plot.relative_to(ROOT / 'docs/reports').as_posix()})\n",
          "Quantiles of `D + w(1 - top_sim)`:\n", "| quantile | " + " | ".join(series) + " |", "|---|" + "---|" * len(series)]  # fmt: skip
    for qi, row in q.iterrows():
        L.append(f"| {qi} | " + " | ".join(f"{x:.3f}" for x in row) + " |")
    a.out.write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
