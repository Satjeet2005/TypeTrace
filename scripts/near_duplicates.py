"""Near-duplicate design sets (docs/plans/M7.3.md section 1). Offline, tune-free, reads font files only.

uv run --no-sync python scripts/near_duplicates.py [--out data/index/near_dups.json] [--report PATH]

Distance of two designs = mean absolute difference (0..1) of normalised 48x48 glyph renders over the
characters both fonts cover from `a-z A-Z 0-9` (>= 40 shared), using each design's regular upright
instance (weight nearest 400). Near-duplicate = distance <= 0.02; sets = connected components.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from typetrace.fit.search import get_font
from typetrace.index.glyph_render import GlyphRaster, load_glyph_instances, normalize_glyph
from typetrace.index.store import FontIndex

ROOT = Path(__file__).resolve().parents[1]
CHARS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
THRESH, MIN_SHARED, RENDER_PX = 0.02, 40, 96.0


def static_weight(path: object) -> float:
    """OS/2 usWeightClass of a static file (instances of static families carry no weight)."""
    return float(get_font(str(path)).os2_weight_class)


def regular_instances(index: FontIndex) -> dict[str, int]:
    """design -> row of its regular upright instance (weight nearest 400, non-italic)."""
    best: dict[str, tuple[float, int]] = {}
    for k, inst in enumerate(index.instances):
        if "italic" in (inst.style or "").lower():
            continue
        w = inst.weight if inst.weight is not None else static_weight(inst.path)
        cur = best.get(inst.group)
        if cur is None or (abs(w - 400.0), k) < cur:
            best[inst.group] = (abs(w - 400.0), k)
    return {g: v[1] for g, v in best.items()}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=ROOT / "data/index/near_dups.json")
    ap.add_argument("--report", type=Path, default=ROOT / "docs/reports/M7.3-neardups.md")
    a = ap.parse_args()
    index = FontIndex(ROOT / "data/index")
    ginst, groups = load_glyph_instances(index)
    reg = regular_instances(index)
    raster = GlyphRaster()
    imgs = np.zeros((len(groups), len(CHARS), 48, 48), np.uint8)
    have = np.zeros((len(groups), len(CHARS)), bool)
    for gi, g in enumerate(groups):
        inst = ginst[reg[g]]
        for ci, ch in enumerate(CHARS):
            try:
                n = normalize_glyph(raster.render(inst, ch, RENDER_PX))
            except Exception:
                n = None
            if n is not None:
                imgs[gi, ci], have[gi, ci] = n, True
    n_g = len(groups)
    dist = np.full((n_g, n_g), np.nan, np.float32)
    f = imgs.astype(np.float32) / 255.0
    for i in range(n_g):
        both = have[i][None, :] & have  # (n_g, chars)
        diff = np.abs(f[i][None] - f).mean(axis=(2, 3))  # (n_g, chars)
        cnt = both.sum(axis=1)
        d = np.where(both, diff, 0).sum(axis=1) / np.maximum(cnt, 1)
        dist[i] = np.where(cnt >= MIN_SHARED, d, np.nan)
    # connected components of the <= THRESH graph
    parent = list(range(n_g))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i in range(n_g):
        for j in range(i + 1, n_g):
            if dist[i, j] <= THRESH:
                parent[find(i)] = find(j)
    comps: dict[int, list[str]] = {}
    for i, g in enumerate(groups):
        comps.setdefault(find(i), []).append(g)
    sets = sorted((sorted(v) for v in comps.values() if len(v) > 1), key=lambda s: s[0])
    a.out.write_text(
        json.dumps({"threshold": THRESH, "sets": sets}, indent=1, sort_keys=True) + "\n"
    )
    tri = dist[np.triu_indices(n_g, 1)]
    tri = tri[~np.isnan(tri)]
    lines = [
        "# M7.3 near-duplicate sets (tune-free, offline)",
        "",
        f"Designs: {n_g}. Distance: mean |diff| of normalised 48x48 glyph renders over up to {len(CHARS)} "
        f"characters (>= {MIN_SHARED} shared), regular upright instance. Threshold <= {THRESH}.",
        f"Pairs: median {np.median(tri):.3f}, p10 {np.percentile(tri, 10):.3f}, "
        f"pairs <= {THRESH}: {int((tri <= THRESH).sum())}.",
        f"Sets with more than one design: {len(sets)} ({sum(len(s) for s in sets)} designs).",
        "",
        "| set | designs | max pair distance |",
        "|---|---|---|",
    ]
    ix = {g: i for i, g in enumerate(groups)}
    for s in sets:
        m = max(dist[ix[x], ix[y]] for x in s for y in s if x != y)
        lines.append(f"| {len(lines) - 7} | {', '.join(s)} | {m:.3f} |")
    # nearest pairs just above the threshold (sanity: what the cut excludes)
    order = np.argsort(
        np.where(np.isnan(dist) | (np.tril(np.ones_like(dist)) > 0), np.inf, dist), axis=None
    )
    lines += ["", "Closest pairs just above the cut (not merged):", ""]
    shown = 0
    for flat in order:
        i, j = divmod(int(flat), n_g)
        d = dist[i, j]
        if np.isnan(d) or d <= THRESH:
            continue
        lines.append(f"* {groups[i]} / {groups[j]}: {d:.3f}")
        shown += 1
        if shown == 10:
            break
    a.report.write_text("\n".join(lines) + "\n")
    print(f"{len(sets)} sets, {sum(len(s) for s in sets)} designs -> {a.out}")


if __name__ == "__main__":
    main()
