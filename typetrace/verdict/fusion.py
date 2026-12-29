"""Fusion of the refined fit objective with the retrieval similarity for the family ranking."""

from __future__ import annotations

from dataclasses import dataclass

from typetrace.config import Config


@dataclass(frozen=True)
class FusionInput:
    """One refined candidate design: its best fit D and its retrieval similarity (or ``None``)."""

    group: str
    d: float
    sim: float | None
    glyph_pen: float = 0.0  # best glyph log-prob minus this design's (>= 0)


def bucket(n_chars: int, config: Config) -> int:
    """Index of the character-count bucket of ``n_chars`` (edges are inclusive upper bounds)."""
    for i, edge in enumerate(config.fusion.len_edges):
        if n_chars <= edge:
            return i
    return len(config.fusion.len_edges)


def fused_scores(
    items: list[FusionInput], top_sim: float, floor_sim: float, n_chars: int, config: Config
) -> list[float]:
    """``D + alpha * (top_sim - sim)`` per item; lower is better.

    ``floor_sim`` replaces the similarity of designs that were not retrieved (it bounds it from
    above: they scored no more than the last retrieved design). With ``fusion.enabled = false``
    the score is the plain fit D.
    """
    fc = config.fusion
    if not fc.enabled:
        return [it.d for it in items]
    alpha = fc.alpha[bucket(n_chars, config)]
    lam = config.glyph.lam if config.glyph.enabled else 0.0
    return [
        it.d + alpha * (top_sim - (floor_sim if it.sim is None else it.sim)) + lam * it.glyph_pen
        for it in items
    ]
