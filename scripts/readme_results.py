"""Regenerate the results block of README.md from the report files (no number is typed by hand).

Sources
  * docs/reports/M7.1-gates.md        synthetic gate sets (synth-val2, synth-short2, synth-unknown2)
  * docs/reports/real-web-full.json   real-capture, FULL set, page-clustered 95% intervals and paired
                                      differences (``python -m bench.capture summary --part all``, see
                                      docs/RELEASING.md)

Usage: ``python scripts/readme_results.py`` rewrites the block between the markers,
``--check`` exits 1 when README.md is stale.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"
GATES = ROOT / "docs/reports/M7.1-gates.md"
REAL = ROOT / "docs/reports/real-web-full.json"
START, END = "<!-- results:start -->", "<!-- results:end -->"

GATES_LINK = "docs/reports/M7.1-gates.md#top-1-and-verdict-shares"
REAL_LINK = "docs/reports/real-web-full.md"
ENGINES = [("v0.1", "v0.1"), ("M7.0", "M7.0"), ("M7.1", "v0.2.0 (M7.1)")]


def gate_table(text: str) -> dict[str, list[float]]:
    """Rows of the 'Top-1 and verdict shares' table: label -> [v0.1, M7.0, M7.1]."""
    sec = text.split("## Top-1 and verdict shares", 1)[1].split("\n## ", 1)[0]
    rows: dict[str, list[float]] = {}
    for line in sec.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 4 and re.fullmatch(r"[0-9.]+", cells[1]):
            rows[cells[0]] = [float(c) for c in cells[1:]]
    return rows


def pct(x: float) -> str:
    return f"{100 * x:.1f}%"


def cell(c: dict[str, float]) -> str:
    return f"{pct(c['rate'])} [{100 * c['lo']:.0f}-{100 * c['hi']:.0f}]"


def render() -> str:
    g = gate_table(GATES.read_text())
    real = json.loads(REAL.read_text())
    out: list[str] = []
    out += [
        "**Synthetic, gate-only sets** (Chromium renders; each set read once per milestone; "
        f"[source]({GATES_LINK})):",
        "",
        "| metric | " + " | ".join(n for _, n in ENGINES) + " |",
        "|---|" + "---|" * len(ENGINES),
    ]
    synth = [
        ("val2 family top-1 (1,000 lines)", "val2 family top-1", False),
        ("short2 top-1, 1-3 characters (400 lines)", "short2 1-3 char top-1", False),
        ("unknown2 false match (lower is better)", "unknown2 false match", True),
        ("unknown2 correct unknown", "unknown2 correct unknown", False),
    ]
    for title, key, _ in synth:
        out.append(f"| [{title}]({GATES_LINK}) | " + " | ".join(pct(v) for v in g[key]) + " |")
    first = next(iter(real["engines"].values()))["in_index_top1"]
    oo = next(iter(real["engines"].values()))["out_of_index_unknown"]
    out += [
        "",
        f"**Real web pages, full capture set** ({first['pages']} pages with in-index fonts, {oo['pages']} with "
        "out-of-index fonts; page-clustered bootstrap 95% intervals in brackets; "
        f"[source]({REAL_LINK})). Nothing was tuned on these pages:",
        "",
        "| metric | " + " | ".join(n for _, n in ENGINES) + " |",
        "|---|" + "---|" * len(ENGINES),
    ]
    rows = [
        ("in_index_top1", "in-index family top-1"),
        ("in_index_top5", "in-index family top-5"),
        ("in_index_size", "size within 1 CSS px"),
        ("in_index_tracking", "tracking within 0.01 em"),
        ("in_index_weight_given_family", "weight exact, given the right family"),
        ("out_of_index_unknown", "out-of-index font: says `unknown`"),
        ("out_of_index_match", "out-of-index font: claims `match` (false match)"),
    ]
    for key, title in rows:
        rowsn = f"{real['engines']['M7.1'][key]['rows']} rows"
        out.append(
            f"| [{title}]({REAL_LINK}) ({rowsn}) | "
            + " | ".join(cell(real["engines"][e][key]) for e, _ in ENGINES)
            + " |"
        )
    last = ENGINES[-1][0]
    pd_ = real["paired"][last]
    t, u = pd_["in_index_top1"], pd_["out_of_index_unknown"]
    out += [
        "",
        f"Paired against v0.1 on the same pages ([source]({REAL_LINK})): the glyph channel "
        f"(M7.1) changes in-index top-1 by {100 * t['diff']:+.1f} pt "
        f"[{100 * t['lo']:+.1f}, {100 * t['hi']:+.1f}] over {t['rows']} rows, and the share of out-of-index "
        f"fonts answered `unknown` by {100 * u['diff']:+.1f} pt "
        f"[{100 * u['lo']:+.1f}, {100 * u['hi']:+.1f}].",
        "",
        "> From v0.3, real-web numbers are reported on the held-out `real-eval` half only, because "
        "thresholds are calibrated on `real-calib`.",
    ]
    return "\n".join(out)


def apply(readme: str, block: str) -> str:
    pre, rest = readme.split(START, 1)
    _, post = rest.split(END, 1)
    return f"{pre}{START}\n{block}\n{END}{post}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    cur = README.read_text()
    new = apply(cur, render())
    if a.check:
        if new != cur:
            print("README results block is stale: run python scripts/readme_results.py")
            return 1
        return 0
    README.write_text(new)
    return 0


if __name__ == "__main__":
    sys.exit(main())
