"""Query: normalise an observed line, embed, return the top families."""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray

from typetrace.index.embed import DinoEmbedder
from typetrace.index.samples import normalise_line
from typetrace.index.store import FamilyHit, FontIndex


def retrieve(
    cov: NDArray[np.float32], index: FontIndex, embedder: DinoEmbedder, k: int | None = None
) -> list[FamilyHit]:
    """Top-``k`` families (default ``index.top_families``) for a line coverage map.

    ``cov`` is ``(H, W) float32`` in [0, 1] (1 = ink), from :mod:`typetrace.ingest`.
    """
    vec = embedder.embed([normalise_line(cov)])[0]
    return index.search_families(vec, k)
