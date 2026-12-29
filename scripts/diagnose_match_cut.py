"""Tune-only diagnosis: why does rule 2' cut ``match_max_d`` to 0.20 under the glyph channel?

Reads only the two synth-tune runs (in-index ``tune-v03`` and leave-group-out ``tune-v03-lgo``) and
the font index. For the simulated-open lines (true group removed) that would be ``match`` at a
given D cap, reports how many sit between the old cap (0.35) and the new one (0.20) and how many
of them are near-duplicates of the removed design: same family-name prefix, or small rendered
outline distance (mean |difference| of normalised 48x48 glyph renders over 62 characters).

  uv run --no-sync python scripts/diagnose_match_cut.py --out docs/reports/M7.1-match-cut.md
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from calibrate_verdict import group_sizes, load, verdicts, wilson_lb  # noqa: E402

from typetrace.index.glyph_render import (  # noqa: E402
    GlyphRaster,
    load_glyph_instances,
    normalize_glyph,
)
from typetrace.index.store import FontIndex  # noqa: E402

R = ROOT / "data" / "results" / "m71"
W, TAU, EPS = 12.0, 5.181447993371584, 0.1
ND_THRESHOLD = (
    0.02  # outline distance below which two designs are treated as near-duplicates (diagnosis)
)
CHARS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"


class Dist:
    """Rendered-outline distance between two designs (their regular-weight instances)."""

    def __init__(self, index: FontIndex) -> None:
        self.insts, _ = load_glyph_instances(index)
        self.gr = GlyphRaster()
        self.cache: dict[str, np.ndarray] = {}  # type: ignore[type-arg]
        self.rep: dict[str, object] = {}
        best: dict[str, float] = {}
        for it in self.insts:
            name = Path(it.path).name.lower()
            italic = "italic" in name or "italic" in str(index.instances[it.idx].style).lower()
            if it.weight is None:  # static file: use it only if it is the Regular
                gap = 0.0 if "regular" in name else 900.0
            else:
                gap = abs(it.weight - 400.0)
            gap += 5000.0 if italic else 0.0
            if it.group not in best or gap < best[it.group]:
                best[it.group], self.rep[it.group] = gap, it

    def glyphs(self, group: str) -> np.ndarray:  # type: ignore[type-arg]
        if group not in self.cache:
            it = self.rep[group]
            out = np.zeros((len(CHARS), 48, 48), np.float32)
            for k, c in enumerate(CHARS):
                try:
                    g = normalize_glyph(self.gr.render(it, c, 48.0, dpr=1.0))  # type: ignore[arg-type]
                except Exception:
                    g = None
                if g is not None:
                    out[k] = g / 255.0
            self.cache[group] = out
        return self.cache[group]

    def __call__(self, a: str, b: str) -> float:
        return float(np.abs(self.glyphs(a) - self.glyphs(b)).mean())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=ROOT / "docs/reports/M7.1-match-cut.md")
    a = ap.parse_args()
    ina, ope = load(R / "tune-v03.parquet"), load(R / "tune-v03-lgo.parquet")
    sizes = group_sizes()
    index = FontIndex(ROOT / "data" / "index")
    fam_of = {i.group: i.family for i in index.instances}
    dist = Dist(index)

    def first(g: str) -> str:
        return fam_of.get(g, g).split()[0].lower()

    L = ["# M7.1 diagnosis: what forces `match_max_d` below 0.35 (synth-tune only)\n",
         "Inputs: `tune-v03` (1,000 in-index lines) and `tune-v03-lgo` (the same lines with the true "
         "design removed). No validation, gate or test result is read.\n"]  # fmt: skip

    # pooled precision as a function of the D cap (same rule as calibrate_verdict, A1)
    fam = ina.fam_top1.astype(bool).values
    L += ["## Pooled precision vs D cap (w 12, tau 5.181, eps 0.10)\n",
          "| D cap | in-index match | in-index precision | open-sim match | pooled precision | Wilson LB |",
          "|---|---|---|---|---|---|"]  # fmt: skip
    nd_rows: list[str] = []
    for md in (0.1, 0.15, 0.2, 0.25, 0.3, 0.35, 0.5):
        v = verdicts(ina, W, TAU, md, EPS, sizes)
        m = (v == "match").values
        k, n = int(fam[m].sum()), int(m.sum())
        vo = verdicts(ope, W, TAU, md, EPS, sizes)
        no = int((vo == "match").sum())
        ne = n + no * len(ina) / len(ope)
        L.append(
            f"| {md:g} | {n} | {k / n:.3f} | {no} | {k / ne:.3f} | {wilson_lb(k, round(ne)):.3f} |"
        )
        sel = ope[(vo == "match").values]
        ndo = sum(
            1 for r in sel.itertuples()
            if r.pred_group in dist.rep and r.true_group in dist.rep
            and dist(r.true_group, r.pred_group) <= ND_THRESHOLD
        )  # fmt: skip
        kk = k + ndo * len(ina) / len(ope)  # near-duplicate open-sim matches count as correct
        nd_rows.append(
            f"| {md:g} | {no} | {ndo} | {kk / ne:.3f} | {wilson_lb(round(kk), round(ne)):.3f} |"
        )

    L += [f"\n## Near-duplicate-aware pooled precision (outline distance <= {ND_THRESHOLD} counts as correct)\n",
          "| D cap | open-sim match | of which near-duplicates | pooled precision | Wilson LB |", "|---|---|---|---|---|", *nd_rows]  # fmt: skip

    # the open-sim lines that are "match" at the old cap but not the new one
    old = (verdicts(ope, W, TAU, 0.35, EPS, sizes) == "match").values
    new = (verdicts(ope, W, TAU, 0.20, EPS, sizes) == "match").values
    forced = ope[old & ~new].copy()
    kept = ope[new].copy()
    rows = []
    for r in pd.concat(
        [
            forced.assign(band="0.20 < D <= 0.35 (cut away)"),
            kept.assign(band="D <= 0.20 (still match)"),
        ]
    ).itertuples():
        d = (
            dist(r.true_group, r.pred_group)
            if r.pred_group in dist.rep and r.true_group in dist.rep
            else float("nan")
        )
        rows.append(
            (
                r.band,
                r.id,
                r.text,
                r.true_group,
                r.pred_group,
                r.d,
                d,
                first(r.true_group) == first(r.pred_group),
            )
        )
    t = pd.DataFrame(
        rows,
        columns=["band", "id", "text", "removed", "predicted", "D", "outline_dist", "same_prefix"],
    )
    short = int((forced.text_len <= 6).sum())
    L += [f"\n{short} of the {len(forced)} cut-away lines are 6 characters or shorter.\n"]
    L += [f"\n## Simulated-open lines that are `match` at cap 0.35: {len(forced) + len(kept)}; "
          f"{len(forced)} are cut by 0.20, {len(kept)} stay\n"]  # fmt: skip
    nd = lambda s, th: int((s.outline_dist <= th).sum())  # noqa: E731
    L += ["| band | lines | same family-name prefix | outline distance <= 0.02 | <= 0.05 | <= 0.10 | median distance |", "|---|---|---|---|---|---|---|"]  # fmt: skip
    for band, s in t.groupby("band"):
        L.append(
            f"| {band} | {len(s)} | {int(s.same_prefix.sum())} | {nd(s, 0.02)} | {nd(s, 0.05)} | {nd(s, 0.10)} | {s.outline_dist.median():.3f} |"
        )
    # reference scale: known near-duplicates and random pairs
    gs = sorted(dist.rep)
    rng = np.random.default_rng(1)
    rnd = [dist(gs[int(i)], gs[int(j)]) for i, j in rng.integers(0, len(gs), (200, 2)) if i != j]
    pairs = [("inter", "inter-tight"), ("ibm-plex-sans", "ibm-plex-sans-arabic")]
    ref = []
    for x, y in pairs:
        gx = next((g for g in gs if fam_of[g].lower().replace(" ", "-") == x), None)
        gy = next((g for g in gs if fam_of[g].lower().replace(" ", "-") == y), None)
        if gx and gy:
            ref.append(f"{fam_of[gx]} vs {fam_of[gy]}: {dist(gx, gy):.3f}")
    L += ["\nReference scale of the outline distance: random design pairs median "
          f"{np.median(rnd):.3f} (10th percentile {np.quantile(rnd, 0.1):.3f}); " + ("; ".join(ref) or "known pairs not found") + ".\n"]  # fmt: skip
    L += ["## The cut-away lines\n", "| text | removed design | predicted | D | outline distance | same prefix |", "|---|---|---|---|---|---|"]  # fmt: skip
    for r in t[t.band.str.startswith("0.20")].sort_values("D").itertuples():
        L.append(
            f"| {r.text} | {r.removed} | {r.predicted} | {r.D:.3f} | {r.outline_dist:.3f} | {'yes' if r.same_prefix else ''} |"
        )
    a.out.write_text("\n".join(L) + "\n")
    print("\n".join(L[:40]))


if __name__ == "__main__":
    main()
