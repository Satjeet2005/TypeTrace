"""Adaptive shortlist: retrieval top-K designs plus the common-UI prior, expanded to font files."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from typetrace.config import Config, default_config
from typetrace.index.store import FamilyHit, FontIndex


def adaptive_k(
    n_chars: int, est_size_css: float | None, dpr: float | None, config: Config | None = None
) -> int:
    """K = ``k_wide`` for <= 3 characters, a small estimated size or DPR 1; else ``k_default``."""
    sc = (config or default_config()).shortlist
    small = est_size_css is not None and est_size_css <= sc.small_size_css
    if n_chars <= 3 or small or dpr is None or dpr == 1:
        return sc.k_wide
    return sc.k_default


@dataclass(frozen=True)
class ShortlistEntry:
    """One font file in the shortlist and why it is there."""

    path: str
    slug: str
    group: str
    retrieval_rank: int | None  # 1-based rank of its design in the retrieval list, else None
    prior: bool


def build_shortlist(
    hits: list[FamilyHit],
    index: FontIndex,
    config: Config | None = None,
    force_slugs: Sequence[str] = (),
) -> list[ShortlistEntry]:
    """Files of the retrieved designs plus every UI-prior family, de-duplicated, sorted.

    ``retrieval_rank`` is the 1-based rank of the file's design (ranks above ``k_default`` exist
    only because of the adaptive widening).
    """
    cfg = config or default_config()
    out: dict[str, ShortlistEntry] = {}
    for rank, hit in enumerate(hits, start=1):
        for inst in hit.instances:
            out.setdefault(
                str(inst.path), ShortlistEntry(str(inst.path), inst.slug, inst.group, rank, False)
            )
    for slug in force_slugs:  # benchmark oracle only
        for inst in index.instances_of(slug):
            out.setdefault(
                str(inst.path), ShortlistEntry(str(inst.path), inst.slug, inst.group, None, False)
            )
    for slug in cfg.shortlist.ui_prior:
        for inst in index.instances_of(slug):
            p = str(inst.path)
            if p in out:
                e = out[p]
                out[p] = ShortlistEntry(e.path, e.slug, e.group, e.retrieval_rank, True)
            else:
                out[p] = ShortlistEntry(p, inst.slug, inst.group, None, True)
    return sorted(out.values(), key=lambda e: Path(e.path).as_posix())
