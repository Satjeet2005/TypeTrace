"""Label captured text against the TypeTrace corpus (evaluation tooling, no engine imports).

``label_class`` of a sample:

* ``in_index``     the face that actually rendered the text is an indexed family;
* ``holdout``      it is one of the held-out families (never indexed);
* ``out_of_index`` a named face we do not have (commercial, custom or unindexed Google Font);
* ``system``       an OS fallback or local face, not a usable ground truth;
* ``mixed``        more than one used face, or no used face: the sample is not scored;
* ``unnamed``      a custom face whose name table gives no readable family name (stripped
  or obfuscated): the design cannot be labelled, so it is not scored.

``system`` is any face that is not a web font of the page, even when the name matches an indexed
family (a locally installed Inter is the capture machine's choice, not the page's design).
"""

from __future__ import annotations

import re
import sqlite3
import tomllib
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LABEL_CLASSES = ("in_index", "holdout", "out_of_index", "system", "mixed", "unnamed")
UNSCORED = ("mixed", "unnamed")

_STYLE_WORDS = re.compile(
    r"\b(variable|regular|italic|oblique|bold|semibold|light|medium|thin|black|heavy|"
    r"extrabold|extralight|vf|var)\b"
)
# platform fonts Chromium reports for local (non web) faces on common systems
_SYSTEM = {
    "dejavusans", "dejavuserif", "dejavusansmono", "liberationsans", "liberationserif",
    "liberationmono", "arial", "helvetica", "helveticaneue", "timesnewroman", "times",
    "couriernew", "courier", "verdana", "tahoma", "georgia", "trebuchetms", "segoeui",
    "sfprotext", "sfprodisplay", "sfpro", "sfmono", "applesystem", "systemui", "menlo",
    "monaco", "consolas", "calibri", "cambria", "notocoloremoji", "applecoloremoji",
    "lucidagrande", "gillsans", "cantarell", "ubuntu", "freesans", "freeserif", "nimbussans",
    "nimbusromno9l", "arimo", "tinos", "cousine", "unifont",
}  # fmt: skip


def normalise(name: str) -> str:
    """Lower-case alphanumerics only, with style words stripped: ``"Inter Variable"`` -> ``inter``."""
    s = _STYLE_WORDS.sub(" ", name.lower())
    return re.sub(r"[^a-z0-9]", "", s)


@dataclass(frozen=True)
class FamilyRef:
    name: str
    slug: str
    group: str  # equivalence group; "" for holdout families


class Corpus:
    """Name lookup over the indexed and held-out families."""

    def __init__(self, indexed: dict[str, FamilyRef], holdout: dict[str, FamilyRef]) -> None:
        self.indexed = indexed
        self.holdout = holdout

    @classmethod
    def load(cls, corpus_toml: Path | None = None, index_meta: Path | None = None) -> Corpus:
        """Read ``configs/corpus.toml`` (names) and ``data/index/meta.sqlite`` (groups, optional)."""
        with open(corpus_toml or ROOT / "configs" / "corpus.toml", "rb") as fh:
            cfg = tomllib.load(fh)
        groups: dict[str, str] = {}
        meta = index_meta or ROOT / "data" / "index" / "meta.sqlite"
        if meta.exists():
            con = sqlite3.connect(f"file:{meta}?mode=ro", uri=True)
            try:
                groups = dict(con.execute("SELECT DISTINCT slug, latin_group FROM instances"))
            finally:
                con.close()
        indexed = {
            normalise(e["name"]): FamilyRef(e["name"], e["slug"], groups.get(e["slug"], e["slug"]))
            for e in cfg["indexed"]
            if not groups or e["slug"] in groups  # families dropped at licence screening
        }
        hold = {normalise(e["name"]): FamilyRef(e["name"], e["slug"], "") for e in cfg["holdout"]}
        return cls(indexed, hold)


@dataclass(frozen=True)
class Label:
    label_class: str
    family: str  # as reported by the browser for the used face ("" when mixed)
    slug: str = ""
    group: str = ""
    custom_font: bool = False


def classify(used: list[dict[str, object]], corpus: Corpus) -> Label:
    """Classify a sample from its used platform faces.

    ``used`` is CDP ``CSS.getPlatformFontsForNode``: dicts with ``familyName``, ``isCustomFont``
    and ``glyphCount``. Faces with no glyphs are ignored; more than one face means ``mixed``.
    """
    faces = [f for f in used if int(f.get("glyphCount", 0) or 0) > 0]  # type: ignore[call-overload]
    names = sorted({str(f["familyName"]) for f in faces})
    if len(names) != 1:
        return Label("mixed", "")
    name, custom = names[0], any(bool(f.get("isCustomFont")) for f in faces)
    key = normalise(name)
    if sum(ch.isalpha() for ch in name) < 2 or not name.isprintable():
        return Label("unnamed", name, custom_font=custom)
    if not custom:  # OS / locally installed face: never the page's own design
        return Label("system", name, custom_font=False)
    if key in corpus.indexed:
        ref = corpus.indexed[key]
        return Label("in_index", name, ref.slug, ref.group, True)
    if key in corpus.holdout:
        return Label("holdout", name, corpus.holdout[key].slug, "", True)
    return Label("out_of_index", name, custom_font=True)


def static_groups(index_meta: Path | None = None) -> set[str]:
    """Equivalence groups whose every indexed file is static (no ``wght`` axis)."""
    meta = index_meta or ROOT / "data" / "index" / "meta.sqlite"
    if not meta.exists():
        return set()
    con = sqlite3.connect(f"file:{meta}?mode=ro", uri=True)
    try:
        rows = con.execute(
            "SELECT latin_group, SUM(weight IS NOT NULL) FROM instances GROUP BY latin_group"
        ).fetchall()
    finally:
        con.close()
    return {g for g, variable in rows if not variable}
