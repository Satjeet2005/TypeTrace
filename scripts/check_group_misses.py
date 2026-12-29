"""Find families whose Latin outlines are (nearly) identical but sit in different M3 groups.

The M3 grouping is an exact hash of the rounded outlines of 11 characters at the default instance
(``latin_signature``); there is no similarity threshold. This script renders every family's default
instance at 100 px and reports pairs inside the same first-word brand (e.g. "IBM Plex") whose
renders differ by less than ``--tol`` (mean abs coverage difference), yet have different groups.
Read-only: it changes nothing. Usage: ``python scripts/check_group_misses.py [--brand "IBM Plex"]``.
"""

from __future__ import annotations

import argparse
import itertools
import sqlite3
from pathlib import Path

import numpy as np

from typetrace.fonts.loader import load_font_info
from typetrace.models import RenderParams
from typetrace.render import render

ROOT = Path(__file__).resolve().parents[1]
TEXT = "Hamburgefonstiv Quick 0123 &@g"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--brand", default="IBM Plex")
    ap.add_argument("--tol", type=float, default=0.002)
    a = ap.parse_args()
    con = sqlite3.connect(f"file:{ROOT / 'data/index/meta.sqlite'}?mode=ro", uri=True)
    rows = con.execute(
        "SELECT DISTINCT family, slug, latin_group, path FROM instances WHERE style='normal' "
        "AND family LIKE ? ORDER BY slug, id",
        (f"{a.brand}%",),
    ).fetchall()
    first: dict[str, tuple[str, str, str]] = {}
    for fam, slug, grp, path in rows:  # prefer the Regular (400) file of static families
        if slug not in first or ("Regular" in Path(path).name and "Regular" not in first[slug][2]):
            first[slug] = (fam, grp, path)
    cov: dict[str, np.ndarray] = {}
    for slug, (fam, _g, path) in first.items():
        info = load_font_info(Path(path))
        try:
            r = render(
                TEXT, info, RenderParams(size_px=100.0, weight=400.0 if info.axis("wght") else None)
            )
        except Exception as exc:  # glyphs missing: not comparable
            print(f"skip {fam}: {exc}")
            continue
        cov[slug] = r.coverage
    print(f"{len(cov)} families under '{a.brand}'")
    print("| family A | group A | family B | group B | mean abs diff | verdict |")
    print("|---|---|---|---|---|---|")
    for s1, s2 in itertools.combinations(sorted(cov), 2):
        c1, c2 = cov[s1], cov[s2]
        h, w = max(c1.shape[0], c2.shape[0]), max(c1.shape[1], c2.shape[1])
        p1 = np.zeros((h, w), np.float32)
        p2 = np.zeros((h, w), np.float32)
        p1[: c1.shape[0], : c1.shape[1]] = c1
        p2[: c2.shape[0], : c2.shape[1]] = c2
        d = float(np.abs(p1 - p2).mean())
        same = first[s1][1] == first[s2][1]
        tag = (
            "same group"
            if same
            else ("NEAR-IDENTICAL, different groups" if d < a.tol else "different")
        )
        print(
            f"| {first[s1][0]} | {first[s1][1]} | {first[s2][0]} | {first[s2][1]} | {d:.5f} | {tag} |"
        )


if __name__ == "__main__":
    main()
