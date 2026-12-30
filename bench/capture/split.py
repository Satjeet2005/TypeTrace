"""Frozen page-level 50/50 split of the real web set: ``real-calib`` / ``real-eval``.

Unit = registrable host (the capture keeps one page per host, so a host is a page). Each page gets one
stratum from its labelled rows: ``in_index`` if any row is in_index, else ``out_of_index`` if any row is,
else ``system``, else ``other`` (holdout / mixed / unnamed only). Inside a stratum the hosts are ordered
by ``sha256(f"{SEED}:{host}")`` and dealt alternately to the two parts (calib first), so the split is a
pure function of the host list and the seed and stays 50/50 in every stratum (+/- 1 page).

``real-eval`` is report-only. ``real-calib`` may be used for calibration only by Agent A's
pre-registered plans. The split and its hash are written to the manifest by ``python -m bench.capture
split``; ``verify`` recomputes both.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from bench.capture.pages import host_of

SEED = 20261231
CALIB = "real-calib"
EVAL = "real-eval"
PARTS = (CALIB, EVAL)
STRATA = ("in_index", "out_of_index", "system", "other")


def stratum(classes: Iterable[str]) -> str:
    """One stratum per page from the label classes of its samples."""
    cs = set(classes)
    for s in STRATA[:3]:
        if s in cs:
            return s
    return "other"


def _key(host: str) -> str:
    return hashlib.sha256(f"{SEED}:{host}".encode()).hexdigest()


def assign(samples: Iterable[Mapping[str, Any]]) -> dict[str, str]:
    """``{host: part}`` for every host that has at least one sample."""
    classes: dict[str, set[str]] = {}
    for s in samples:
        classes.setdefault(host_of(str(s["url"])), set()).add(str(s["label_class"]))
    out: dict[str, str] = {}
    for st in STRATA:
        hosts = sorted((h for h, c in classes.items() if stratum(c) == st), key=_key)
        for i, h in enumerate(hosts):
            out[h] = PARTS[i % 2]
    return dict(sorted(out.items()))


def split_sha256(split: Mapping[str, str]) -> str:
    return hashlib.sha256(json.dumps(sorted(split.items())).encode()).hexdigest()


def write(manifest: Path) -> dict[str, Any]:
    """Add ``split`` (host -> part), ``split_seed`` and ``split_sha256`` to a manifest file, once."""
    man = json.loads(manifest.read_text())
    if "split" in man:
        raise SystemExit("split already frozen in this manifest; verify instead")
    sp = assign(man["samples"])
    man.update(split=sp, split_seed=SEED, split_sha256=split_sha256(sp))
    manifest.write_text(json.dumps(man, indent=1, sort_keys=True, default=str) + "\n")
    return man


def verify(manifest: Path) -> bool:
    man = json.loads(manifest.read_text())
    sp = man["split"]
    return (
        sp == assign(man["samples"])
        and man["split_sha256"] == split_sha256(sp)
        and man["split_seed"] == SEED
    )


def part_of(url: str, split: Mapping[str, str]) -> str:
    return split.get(host_of(url), "")
