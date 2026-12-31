"""Regenerate the results block of README.md from the report files (no number is typed by hand).

Sources
  * docs/reports/M7.3-real-eval2-confirm.md  real-web, frozen gate-only set ``real-eval2``: pre-registered
                                      rules, paired differences, caveats (the v0.3 headline)
  * docs/reports/M7.3-gates.md        synthetic gate sets: verdict tiers and their measured precision
  * docs/reports/M7.1-gates.md        synthetic gate sets for the previous release
  * docs/reports/real-web-full.json   previous release only: real-capture FULL set (v0.2.0 involved no real tuning)
  * docs/reports/M7.3-false-match-breakdown.md  the out-of-index false-match figures, raw and by kind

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
GATES73 = ROOT / "docs/reports/M7.3-gates.md"
CONFIRM = ROOT / "docs/reports/M7.3-real-eval2-confirm.md"
FALSE_MATCH = ROOT / "docs/reports/M7.3-false-match-breakdown.md"
REAL = ROOT / "docs/reports/real-web-full.json"
START, END = "<!-- results:start -->", "<!-- results:end -->"

GATES_LINK = "docs/reports/M7.1-gates.md#top-1-and-verdict-shares"
GATES73_LINK = "docs/reports/M7.3-gates.md"
CONFIRM_LINK = "docs/reports/M7.3-real-eval2-confirm.md"
REAL_LINK = "docs/reports/real-web-full.md"
PREV = [("v0.1", "v0.1"), ("M7.0", "M7.0"), ("M7.1", "v0.2.0 (M7.1)")]


def gate_table(text: str) -> dict[str, list[float]]:
    """Rows of the 'Top-1 and verdict shares' table: label -> [v0.1, M7.0, M7.1]."""
    sec = text.split("## Top-1 and verdict shares", 1)[1].split("\n## ", 1)[0]
    rows: dict[str, list[float]] = {}
    for line in sec.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 4 and re.fullmatch(r"[0-9.]+", cells[1]):
            rows[cells[0]] = [float(c) for c in cells[1:]]
    return rows


def section(text: str, title: str) -> str:
    """The body of the ``## title`` section (up to the next ``## ``)."""
    return text.split(f"## {title}", 1)[1].split("\n## ", 1)[0]


def table_rows(sec: str) -> dict[str, list[str]]:
    """Markdown table rows of a section: first cell -> the remaining cells."""
    rows: dict[str, list[str]] = {}
    for line in sec.splitlines():
        if line.startswith("|") and not re.match(r"\|[-| ]+\|$", line):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            rows[cells[0]] = cells[1:]
    return rows


def pct(x: float) -> str:
    return f"{100 * x:.1f}%"


def cell(c: dict[str, float]) -> str:
    return f"{pct(c['rate'])} [{100 * c['lo']:.0f}-{100 * c['hi']:.0f}]"


def render_v03() -> list[str]:
    """The v0.3 headline: real-eval2 paired differences, with the costs and the yield bias next to them."""
    text = CONFIRM.read_text()
    head = re.search(r"\((\d[\d,]*) scorable rows, (\d+) pages", text.replace("\n", " "))
    rules = table_rows(section(text, "Rules"))
    cond = table_rows(section(text, "Reported unconditionally (in-index, 975 rows)"))
    y = re.search(
        r"real-eval2 captured (\d+)% of approved pages \((\d+) of (\d+)\)", text.replace("\n", " ")
    )
    ru = next(v for k, v in rules.items() if k.startswith("R2 "))
    rf = next(v for k, v in rules.items() if k.startswith("R3 "))
    rs = next(v for k, v in rules.items() if k.startswith("(strict top-1"))
    r1 = next(v for k, v in rules.items() if k.startswith("R1 "))
    unk, mat, eqs = cond["`unknown`"], cond["`match`"], cond["`equivalent_set`"]
    assert head and y, "M7.3-real-eval2-confirm.md changed shape"
    flat = text.replace("\n", " ")
    shown = re.search(r"still the shown answer (\d+)% of the time", flat)
    top3 = re.search(r"top 3\s+designs (\d+)% of the time", flat)
    chain = re.search(r"(\d+) of those (\d+) are out-of-index truths", flat)
    assert shown and top3 and chain, "M7.3-real-eval2-confirm.md caveats changed shape"
    return [
        f"**Real web pages, `real-eval2`** (v0.3 headline; {head.group(1)} scorable rows from {head.group(2)} pages, "
        "captured after the thresholds were fixed and never fitted on; page-clustered 95% intervals; paired against "
        f"v0.2.0 on the same rows; [source]({CONFIRM_LINK})):",
        "",
        "| metric | v0.2.0 | v0.3.0 | paired difference |",
        "|---|---|---|---|",
        f"| out-of-index font correctly answered `unknown` | {ru[0]} | {ru[1]} | **{ru[2]}** pt |",
        f"| out-of-index font called `match` (false match) | {rf[0]} | {rf[1]} | {rf[2]} pt |",
        f"| in-index design top-1, near-duplicate-aware | {r1[0]} | {r1[1]} | {r1[2]} pt |",
        f"| in-index design top-1, strict | {rs[0]} | {rs[1]} | {rs[2]} pt |",
        f"| in-index font answered `unknown` (the cost) | {unk[0]} | {unk[1]} | **{unk[2]}** pt |",
        f"| in-index `match` | {mat[0]} | {mat[1]} | {mat[2]} pt |",
        f"| in-index `equivalent_set` | {eqs[0]} | {eqs[1]} | {eqs[2]} pt |",
        "",
        f"Read these with the costs: the in-index `unknown` rate rises {unk[2].split()[0].lstrip('+')} pt on real pages (the "
        f"answer shown is still the right design in {shown.group(1)}% of those lines, and the right design is in the top 3 in {top3.group(1)}%); "
        f"the out-of-index false-match rate is {rf[1]} and unchanged, not low; and the Open Sans / Noto family of "
        f"near-identical designs is the known weak spot ({chain.group(1)} of {chain.group(2)} `equivalent_set` answers inside it are for fonts that "
        f"are not in the index). **Yield bias:** `real-eval2` captured {y.group(1)}% of approved pages "
        f"({y.group(2)} of {y.group(3)}); the missing pages are mostly top-sites pages that timed out, likely bot "
        "blocking, so bot-blocking sites are under-represented.",
        *false_match_lines(),
    ]


def false_match_lines() -> list[str]:
    """The false-match breakdown of the real-eval2 confirmation, raw and excluding same-design renames."""
    t = FALSE_MATCH.read_text()
    fig = table_rows(t.split("| Figure", 1)[1].join(["| Figure", ""]).split("\n\n", 1)[0])
    raw = fig["False `match`, raw"]
    ren = fig["Excluding same-design renames (A)"]
    diff = fig["Genuinely different designs only (C)"]
    return [
        "",
        f"**Out-of-index false matches, by kind** ([source]({FALSE_MATCH.relative_to(ROOT).as_posix()})): raw "
        f"{raw[1]}; excluding rows where the engine named the same design under another name or version "
        f"(for example Source Sans Pro to Source Sans 3) {ren[1]}; genuinely different designs only {diff[1]}. "
        "The kind of each row was assigned by reading names, not by comparing font files, so the split is a "
        "judgement. Frozen sets are not relabelled; the raw figure is the one to compare across releases.",
    ]


def render_tiers() -> list[str]:
    t = GATES73.read_text()
    tiers = table_rows(
        section(t, "Tier precision on val2 (top-1 design correct, group-aware), R2b")
    )
    shares = table_rows(section(t, "Verdict shares"))
    rows = [
        ("`match`", tiers["match"]),
        ('"Likely match"', tiers["likely_match"]),
        ('"Best guess"', tiers["best_guess"]),
    ]
    out = [
        "",
        "**Verdict tiers, synthetic gate set `synth-val2`** (1,000 lines; the share of answers that name the right "
        f"design, group-aware; [source]({GATES73_LINK})):",
        "",
        "| tier | lines | precision | 95% interval |",
        "|---|---|---|---|",
    ]
    out += [f"| {n} | {c[0]} | {c[1]} | {c[2]} |" for n, c in rows]
    uk = shares["unknown2 R2b"]
    out += [
        "",
        f"On `synth-unknown2` (fonts removed from the index) v0.3.0 answers `unknown` on {float(uk[3]):.1%} of lines "
        f"with {float(uk[0]):.1%} false matches.",
    ]
    return out


def render_prev() -> list[str]:
    g = gate_table(GATES.read_text())
    real = json.loads(REAL.read_text())
    e = real["engines"]["M7.1"]
    out = [
        "",
        "**Previous release, v0.2.0 (M7.1)**, for comparison. Its real-web numbers use the full capture set because "
        f"v0.2.0 involved no real-web tuning ([source]({REAL_LINK}); not comparable with the `real-eval2` table):",
        "",
        "| metric | v0.2.0 |",
        "|---|---|",
        f"| [synthetic val2 family top-1]({GATES_LINK}) | {pct(g['val2 family top-1'][2])} |",
        f"| [synthetic 1-3 character top-1]({GATES_LINK}) | {pct(g['short2 1-3 char top-1'][2])} |",
        f"| [synthetic unknown2 false match]({GATES_LINK}) | {pct(g['unknown2 false match'][2])} |",
        f"| [real web in-index family top-1]({REAL_LINK}) ({e['in_index_top1']['rows']} rows) | {cell(e['in_index_top1'])} |",
        f"| [real web out-of-index says `unknown`]({REAL_LINK}) ({e['out_of_index_unknown']['rows']} rows) | {cell(e['out_of_index_unknown'])} |",
        f"| [real web out-of-index false match]({REAL_LINK}) ({e['out_of_index_match']['rows']} rows) | {cell(e['out_of_index_match'])} |",
        "",
        "> From v0.3 real-web numbers come only from held-out sets (`real-eval`, `real-eval2`): the thresholds are "
        "now fitted on `real-calib`, so no full-set number is reported for v0.3.",
    ]
    return out


def render() -> str:
    return "\n".join(render_v03() + render_tiers() + render_prev())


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
