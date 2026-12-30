"""Freeze a captured real set as gate-only and report-only (``real-eval2``).

Unlike web500 there is no calibration part: every page belongs to the gate set. Freezing records, in the
committed manifest, a hash of the sample table (sorted by id) and of the approved URL list, plus the usage
rule. ``verify`` recomputes the hash; a changed sample, label or page breaks it. Reads of the set are made
only through the milestone gate (``gate_read``, logged in ``docs/reports/gate-reads.md``) and only when
Agent A's gate asks; nothing here runs an engine.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from bench.capture.pages import host_of

ROLE = "gate-only, report-only: never used for calibration or tuning"


def samples_sha256(samples: list[dict[str, Any]]) -> str:
    rows = sorted(samples, key=lambda s: str(s["id"]))
    return hashlib.sha256(json.dumps(rows, sort_keys=True, default=str).encode()).hexdigest()


def freeze(manifest: Path) -> dict[str, Any]:
    """Write the ``frozen`` block into ``manifest`` (refuses to overwrite an existing one)."""
    man = json.loads(manifest.read_text())
    if "frozen" in man:
        raise ValueError(f"{manifest.name} is already frozen")
    s = man["samples"]
    cls: dict[str, int] = {}
    for r in s:
        cls[r["label_class"]] = cls.get(r["label_class"], 0) + 1
    man["frozen"] = {
        "role": ROLE,
        "samples_sha256": samples_sha256(s),
        "url_list_sha256": man["url_list_sha256"],
        "samples": len(s),
        "pages_with_samples": len({host_of(r["url"]) for r in s}),
        "rows_by_class": dict(sorted(cls.items())),
    }
    manifest.write_text(json.dumps(man, indent=1, sort_keys=True, default=str) + "\n")
    return man["frozen"]  # type: ignore[no-any-return]


def verify(manifest: Path) -> bool:
    man = json.loads(manifest.read_text())
    fr = man.get("frozen")
    return (
        bool(fr) and fr["samples_sha256"] == samples_sha256(man["samples"]) and fr["role"] == ROLE
    )
