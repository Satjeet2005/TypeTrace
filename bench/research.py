"""Research harness: run a named experiment on ``synth-val`` and compare it with the baseline.

An experiment is a config override (``--set research.scorer=my_scorer`` plus
``--set research.plugins='["my.module"]'``, or any other ``section.key=json``). Results go to
``data/results/research/<name>.{parquet,md}``; a non-baseline run is compared with the stored
baseline using the owner's paired rule (worse = loses >= 3 lines net AND exact McNemar p < 0.1).
``synth-test`` is refused here: it is read only by the frozen run (``bench run --frozen``).
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from tabulate import tabulate

from bench.compare import paired
from bench.generators.synth import LOCKED_SUITES
from bench.m4_eval import main as run_m4

OUT = Path("data/results/research")
HEADERS = ["bucket", "metric", "n", "before", "after", "gained", "lost", "p", "verdict"]


def compare_to_baseline(name: str, baseline: str) -> str:
    """Paired table of run ``name`` against run ``baseline`` (same lines, same suite)."""
    a = pd.read_parquet(OUT / f"{baseline}.parquet")
    b = pd.read_parquet(OUT / f"{name}.parquet")
    rows = paired(a, b)
    worse = [r for r in rows if r[-1] == "WORSE"]
    head = f"### {baseline} -> {name}: {len(worse)} bucket(s) worse\n\n"
    return head + tabulate(rows, headers=HEADERS, tablefmt="github")


def research(
    name: str,
    suite: str = "synth-val",
    n: int = 1000,
    workers: int = 8,
    sets: list[str] | None = None,
    baseline: str = "baseline",
) -> str:
    """Run the pipeline on ``suite`` as experiment ``name``; compare with ``baseline``."""
    if suite in LOCKED_SUITES:
        raise PermissionError(f"{suite} is locked; research runs use synth-val (or synth-tune)")
    run_m4(suite=suite, n=n, workers=workers, out=OUT, sets=sets or [], name=name)
    if name == baseline or not (OUT / f"{baseline}.parquet").exists():
        return f"saved {OUT / (name + '.parquet')}"
    text = compare_to_baseline(name, baseline)
    (OUT / f"{name}.compare.md").write_text(text)
    return text
