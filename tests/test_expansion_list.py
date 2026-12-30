"""Pure helpers of scripts/expansion_list.py (corpus-expansion prep, Agent B)."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "expansion_list", ROOT / "scripts" / "expansion_list.py"
)
assert _spec and _spec.loader
el = importlib.util.module_from_spec(_spec)
sys.modules["expansion_list"] = el
_spec.loader.exec_module(el)


def test_norm_and_xssi() -> None:
    assert el.norm("Noto Sans") == el.norm("notosans") == "notosans"
    assert el.strip_xssi(")]}'\n[1, 2]") == [1, 2]
    assert el.strip_xssi('{"a": 1}') == {"a": 1}


def _cat(name: str, script: str = "", latin: bool = True, oss: bool = True) -> dict[str, object]:
    return {
        "family": name, "primaryScript": script, "isOpenSource": oss,
        "subsets": ["latin"] if latin else ["arabic"],
    }  # fmt: skip


def test_latin_filter_and_ranking() -> None:
    cat = [_cat("A"), _cat("B", script="Arab"), _cat("C", latin=False), _cat("D", oss=False),
           _cat("Material Icons"), _cat("E"), _cat("F"), _cat("Held")]  # fmt: skip
    latin = el.latin_text_families(cat)
    assert set(latin) == {"A", "E", "F", "Held"}
    views = {"A": 10, "E": 50, "F": 50, "Held": 99, "B": 500}
    # known (indexed / held-out, by normalised name or slug) is removed, ties break by name
    assert el.rank_missing(views, latin, {"held"}) == [("E", 50), ("F", 50), ("A", 10)]


def test_view_share() -> None:
    views = {"A": 60, "B": 30, "C": 10, "Icons": 900}
    universe = {"A", "B", "C"}
    assert el.view_share(views, {"A"}, universe) == 0.6
    assert el.view_share(views, {"A", "Icons"}, universe) == 0.6  # outside the universe: ignored
    assert el.view_share({}, {"A"}, universe) == 0.0


def test_year_views_reads_the_stats_feed() -> None:
    raw = json.dumps(
        [{"family": "X", "viewsByDateRange": {"year": {"views": 7}, "30day": {"views": 1}}}]
    )
    assert el.year_views(json.loads(raw)) == {"X": 7}


def test_proposal_list_is_consistent_with_corpus() -> None:
    """The committed list never contains an indexed or held-out family, and has unique slugs."""
    import tomllib

    lst = ROOT / "docs" / "proposals" / "B-corpus-expansion.toml"
    if not lst.exists():
        return
    cfg = tomllib.loads(lst.read_text())
    idx, hold, _, _ = el.read_corpus_names()
    names = [e["name"] for e in cfg["vetted"]]
    assert len(names) == len({e["slug"] for e in cfg["vetted"]})
    assert all(el.norm(n) not in idx | hold for n in names)
    assert all(e["license"] in ("OFL", "APACHE2", "UFL") for e in cfg["vetted"])
