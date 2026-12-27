"""Corpus loading: families from ``configs/corpus.toml`` and their renderable instances."""

from __future__ import annotations

import logging
import math
import tomllib
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from typetrace.config import Config, default_config
from typetrace.errors import FontLoadError, IndexError_, LicenseError
from typetrace.fonts import FontInfo, load_font_info

log = logging.getLogger(__name__)

CORPUS_CONFIG_PATH = Path(__file__).resolve().parents[2] / "configs" / "corpus.toml"


@dataclass(frozen=True)
class FamilyEntry:
    """One family of the corpus config. ``slug`` is the directory name under the fonts dir."""

    name: str
    slug: str
    license: str
    category: str


@dataclass(frozen=True)
class FontInstance:
    """A renderable instance: a font file plus a weight (``None`` for static fonts).

    ``weight`` is the ``wght`` value for variable files and ``None`` for static files.
    """

    family: str
    slug: str
    category: str
    style: str  # "normal" | "italic"
    weight: float | None
    path: Path
    license: str

    @property
    def key(self) -> str:
        w = "static" if self.weight is None else f"w{self.weight:g}"
        return f"{self.slug}/{self.path.name}/{w}"


def load_corpus_config(
    path: Path | None = None,
) -> tuple[list[FamilyEntry], list[FamilyEntry]]:
    """Read ``(indexed, holdout)`` family lists from the corpus TOML."""
    p = path or CORPUS_CONFIG_PATH
    try:
        with open(p, "rb") as fh:
            data = tomllib.load(fh)
        indexed = [FamilyEntry(**e) for e in data["indexed"]]
        holdout = [FamilyEntry(**e) for e in data["holdout"]]
    except (OSError, KeyError, TypeError, tomllib.TOMLDecodeError) as exc:
        raise IndexError_(f"cannot read corpus config {p}: {exc}") from exc
    return indexed, holdout


def weight_values(font: FontInfo, step: int) -> Sequence[float | None]:
    """Weights to index for ``font``: every ``step`` inside the ``wght`` range, else ``[None]``."""
    ax = font.axis("wght")
    if ax is None:
        return [None]
    lo, hi = math.ceil(ax.min / step) * step, math.floor(ax.max / step) * step
    vals = [float(w) for w in range(lo, hi + 1, step)]
    return vals or [float(min(max(ax.default, ax.min), ax.max))]


def enumerate_instances(
    fonts_dir: Path, families: list[FamilyEntry], config: Config | None = None
) -> list[tuple[FontInstance, FontInfo]]:
    """All instances of ``families`` found under ``fonts_dir/<slug>/*.ttf``, sorted for determinism.

    Fonts whose licence is not accepted are skipped with a warning (invariant 5).
    """
    cfg = config or default_config()
    out: list[tuple[FontInstance, FontInfo]] = []
    for fam in sorted(families, key=lambda f: f.slug):
        files = sorted((fonts_dir / fam.slug).glob("*.ttf"))
        if not files:
            log.warning("no font files for %s", fam.slug)
        for path in files:
            try:
                info = load_font_info(path, config=cfg)
            except (FontLoadError, LicenseError) as exc:
                log.warning("skipping %s: %s", path.name, exc)
                continue
            style = "italic" if "italic" in path.stem.lower() else "normal"
            for w in weight_values(info, cfg.index.weight_step):
                inst = FontInstance(
                    fam.name,
                    fam.slug,
                    fam.category,
                    style,
                    w if w is not None else None,
                    path,
                    info.license or fam.license,
                )
                out.append((inst, info))
    return out
