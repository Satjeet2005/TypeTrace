"""System-face twins: which Linux fallback faces have an outline-identical design in our index.

A page that falls back to a system face (Liberation Serif, Noto Sans, ...) has a known truth: the
loaded face. If an *indexed* design has identical Latin outlines (``latin_signature``, the same
test the index uses for its equivalence groups), the line can be scored as ``in_index`` against
that design. Anything without a verified twin stays ``system``.

These faces are Linux fallbacks: they are not what macOS or Windows users see.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from typing import Any

from bench.capture.label import ROOT, normalise

TWIN_FILE = Path(__file__).resolve().parent / "twins.json"
_WEIGHT_WORDS = re.compile(
    r"\s+(thin|extralight|extra light|light|regular|book|medium|semibold|semi bold|bold|"
    r"extrabold|extra bold|black|heavy|italic|condensed|extracondensed|semicondensed)\b.*$",
    re.I,
)


def base_family(name: str) -> str:
    """``"Noto Sans SemiBold"`` -> ``"Noto Sans"`` (static instance names carry the style)."""
    return _WEIGHT_WORDS.sub("", name).strip()


def system_regular_file(family: str) -> Path | None:
    """Path of the upright Regular file of an installed family (``fc-list``), if any."""
    try:
        out = subprocess.run(
            ["fc-list", ":", "family", "style", "file"], capture_output=True, text=True, check=True
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        return None
    want = base_family(family).lower()
    best: Path | None = None
    for line in out.splitlines():
        path, _, rest = line.partition(": ")
        fam, _, style = rest.partition(":style=")
        fams = [f.strip().lower() for f in fam.split(",")]
        styles = [s.strip().lower() for s in style.split(",")]
        if want in fams and "regular" in styles and "italic" not in line.lower():
            if "condensed" in path.lower() or "narrow" in path.lower():
                continue
            best = Path(path)
            if path.lower().endswith(
                ("-regular.ttf", "regular.ttf", f"{want.replace(' ', '')}.ttf")
            ):
                return best
    return best


def index_signatures(index_meta: Path | None = None) -> dict[str, list[str]]:
    """``signature -> [family slugs]`` over every indexed family (default instance, Regular file
    for static families)."""
    import sqlite3

    from typetrace.index.corpus import latin_signature

    meta = index_meta or ROOT / "data" / "index" / "meta.sqlite"
    con = sqlite3.connect(f"file:{meta}?mode=ro", uri=True)
    try:
        rows = con.execute(
            "SELECT slug, latin_group, path, style FROM instances ORDER BY id"
        ).fetchall()
    finally:
        con.close()
    pick: dict[str, tuple[str, str]] = {}
    for slug, group, path, style in rows:
        if style != "normal":
            continue
        cur = pick.get(slug)
        if cur is None or (
            "regular" in Path(path).name.lower() and "regular" not in Path(cur[0]).name.lower()
        ):
            pick[slug] = (path, group)
    sigs: dict[str, list[str]] = {}
    for slug, (path, _) in sorted(pick.items()):
        sig = latin_signature(Path(path))
        if sig:
            sigs.setdefault(sig, []).append(slug)
    return sigs


def build_twin_map(
    families: list[str], index_meta: Path | None = None
) -> dict[str, dict[str, Any]]:
    """Twin entry per base system family: ``{"slug", "group", "file"}`` or ``{"slug": ""}``."""
    import sqlite3

    from typetrace.index.corpus import latin_signature

    sigs = index_signatures(index_meta)
    meta = index_meta or ROOT / "data" / "index" / "meta.sqlite"
    con = sqlite3.connect(f"file:{meta}?mode=ro", uri=True)
    groups = dict(con.execute("SELECT DISTINCT slug, latin_group FROM instances"))
    con.close()
    out: dict[str, dict[str, Any]] = {}
    for fam in sorted({base_family(f) for f in families}):
        f = system_regular_file(fam)
        sig = latin_signature(f) if f else None
        slugs = sigs.get(sig or "", [])
        out[normalise(fam)] = {
            "family": fam,
            "file": f.name if f else "",
            "slug": slugs[0] if slugs else "",
            "group": groups.get(slugs[0], "") if slugs else "",
            "same_outlines_as": slugs,
        }
    return out


def load_twins() -> dict[str, dict[str, Any]]:
    return json.loads(TWIN_FILE.read_text()) if TWIN_FILE.exists() else {}


def twin_for(family: str, twins: dict[str, dict[str, Any]]) -> tuple[str, str]:
    """``(slug, group)`` of the verified twin of a system face name, or ``("", "")``."""
    e = twins.get(normalise(base_family(family)))
    return (e["slug"], e["group"]) if e and e["slug"] else ("", "")
