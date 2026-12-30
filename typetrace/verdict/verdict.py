"""Verdict labels and disambiguating characters."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

import numpy as np
from numpy.typing import NDArray

from typetrace.config import Config, default_config
from typetrace.errors import RenderError
from typetrace.fonts import FontInfo
from typetrace.models import RenderParams, VerdictLabel
from typetrace.render import render

CHARSET = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789&@%$"


@dataclass(frozen=True)
class Ranked:
    """A fitted candidate for ranking: file, family slug, equivalence group, best D."""

    path: str
    slug: str
    group: str
    d: float
    members: int = 1  # families sharing this design's identical Latin outlines


@dataclass(frozen=True)
class Decision:
    """Verdict label with the rivals that could not be separated from the best candidate."""

    label: VerdictLabel
    rivals: list[Ranked] = field(default_factory=list)
    reason: str = ""
    equivalents: list[Ranked] = field(default_factory=list)  # near-duplicate designs within delta


def decide(
    ranked: list[Ranked],
    integer_win: bool,
    config: Config | None = None,
    top_sim: float | None = None,
    near_dups: Mapping[str, frozenset[str]] | None = None,
) -> Decision:
    """Label the best of ``ranked`` (sorted by D, best first).

    * ``unknown``: ``D + w * (1 - top_sim)`` above ``unknown_max_score`` (the font is probably not
      in the corpus). ``top_sim`` is the best retrieval similarity; a large D alone mostly means a
      failed fit, so the retrieval similarity carries most of the weight. ``None`` (no
      retrieval) drops the similarity term.
    * ``approximate``: another *design* (different equivalence group) is within
      ``equivalent_delta`` of the best D (the data cannot choose between designs), or the best D
      is above ``match_max_d``.
    * ``equivalent_set``: the best design is an identical-outline group of several families
      (``Ranked.members > 1``) or has a near-duplicate design (``near_dups``, outline distance
      <= 0.02) within ``equivalent_delta``: the fit cannot tell them apart. Near-duplicate rivals
      are not counted as rival designs.
    * ``match``: a single-family design, best D at most ``match_max_d``, no rival design.
    * ``integer_win`` (hinted integer advances) caps the label at ``approximate``.
    """
    vc = (config or default_config()).verdict
    if not ranked:
        return Decision("unknown", reason="no candidate could be fitted")
    best = ranked[0]
    sim = 1.0 if top_sim is None else top_sim
    score = best.d + vc.unknown_sim_weight * (1.0 - sim)
    if score > vc.unknown_max_score:
        return Decision(
            "unknown",
            [],
            f"best D {best.d:.3f}, retrieval similarity {sim:.2f}: "
            f"score {score:.2f} above {vc.unknown_max_score:.3f}",
        )
    twins = (near_dups or {}).get(best.group, frozenset())
    close = [r for r in ranked[1:] if r.group != best.group and r.d - best.d < vc.equivalent_delta]
    rivals = [r for r in close if r.group not in twins]
    equivalents = [r for r in close if r.group in twins]
    label: VerdictLabel
    if rivals:
        label, reason = "approximate", f"{len(rivals)} other design(s) within {vc.equivalent_delta}"
    elif best.d > vc.match_max_d:
        label, reason = "approximate", f"best D {best.d:.3f} above match threshold {vc.match_max_d}"
    elif best.members > 1:
        label, reason = "equivalent_set", f"{best.members} families share these outlines"
    elif equivalents:
        label, reason = (
            "equivalent_set",
            f"{len(equivalents)} near-duplicate design(s) within {vc.equivalent_delta}",
        )
    else:
        label, reason = "match", ""
    if integer_win and label in ("match", "equivalent_set"):
        label, reason = "approximate", "capped: hinted integer advances won"
    return Decision(label, rivals, reason, equivalents if label == "equivalent_set" else [])


def disambiguating_chars(
    font_a: FontInfo,
    params_a: RenderParams,
    font_b: FontInfo,
    params_b: RenderParams,
    n: int | None = None,
    config: Config | None = None,
) -> list[str]:
    """The ``n`` characters whose renders differ most between two fitted candidates.

    Each character is rendered with the fitted size/weight of its own candidate and compared on
    a common canvas aligned on the baseline and the left edge (normalised L1).
    """
    cfg = config or default_config()
    n = n or cfg.verdict.n_disambiguating_chars
    scored: list[tuple[float, str]] = []
    size = params_a.size_px
    for ch in CHARSET:
        try:
            ra = render(ch, font_a, params_a.model_copy(update={"size_px": size}), cfg)
            rb = render(ch, font_b, params_b.model_copy(update={"size_px": size}), cfg)
        except RenderError:
            continue
        scored.append(
            (_glyph_distance(ra.coverage, ra.baseline_px, rb.coverage, rb.baseline_px), ch)
        )
    scored.sort(key=lambda t: (-t[0], t[1]))
    return [c for _, c in scored[:n]]


def _glyph_distance(
    a: NDArray[np.float32],
    base_a: float,
    b: NDArray[np.float32],
    base_b: float,
) -> float:
    up = int(max(base_a, base_b)) + 1
    down = int(max(a.shape[0] - base_a, b.shape[0] - base_b)) + 1
    w = max(a.shape[1], b.shape[1])
    ca = np.zeros((up + down, w), np.float32)
    cb = np.zeros_like(ca)
    for src, base, dst in ((a, base_a, ca), (b, base_b, cb)):
        y0 = up - round(base)
        dst[y0 : y0 + src.shape[0], : src.shape[1]] = src[: dst.shape[0] - y0]
    return float(np.abs(ca - cb).sum() / max(ca.sum() + cb.sum(), 1e-6))


SCRIPT_WORDS = frozenset(
    {
        "Arabic",
        "Hebrew",
        "Thai",
        "Devanagari",
        "Bengali",
        "Gujarati",
        "Gurmukhi",
        "Kannada",
        "Khmer",
        "Lao",
        "Malayalam",
        "Myanmar",
        "Oriya",
        "Sinhala",
        "Tamil",
        "Telugu",
        "Tibetan",
        "Armenian",
        "Georgian",
        "Ethiopic",
        "Duployan",
        "Buhid",
        "Kayah",
        "Li",
        "Music",
        "Ahom",
        "Khojki",
        "Rashi",
        "Canadian",
        "Aboriginal",
        "Nokora",
        "Javanese",
        "Balinese",
        "Mongolian",
        "Syriac",
        "Thaana",
    }
)


def display_choice(options: list[tuple[str, float, str]]) -> int:
    """Index of the design to show first inside a near-duplicate set (M7.3 tie-break).

    ``options`` are ``(family name, D, slug)`` of the best design and its near-duplicates. Rule:
    the family whose name has no script word (``IBM Plex Sans`` over ``IBM Plex Sans Arabic``),
    else the lowest D, else the slug.
    """
    scored = [
        (any(w in SCRIPT_WORDS for w in name.split()), d, slug, i)
        for i, (name, d, slug) in enumerate(options)
    ]
    return min(scored)[3]
