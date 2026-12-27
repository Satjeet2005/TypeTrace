"""Build the index contents in memory (no file writes; see ``output/index_store.py``)."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np
from numpy.typing import NDArray

from typetrace.config import Config, default_config
from typetrace.fonts import FontInfo
from typetrace.index.corpus import FontInstance
from typetrace.index.embed import DinoEmbedder
from typetrace.index.samples import NormalisedLine, render_index_lines

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class IndexData:
    """Everything the store persists.

    ``embeddings`` ``(N, 768) float32`` unit vectors; ``vec_instance`` ``(N,) int32`` instance
    row of each vector; ``vec_string`` ``(N,) int16`` index-string number.
    """

    instances: list[FontInstance]
    embeddings: NDArray[np.float32]
    vec_instance: NDArray[np.int32]
    vec_string: NDArray[np.int16]
    meta: dict[str, str] = field(default_factory=dict)


def build_index_data(
    items: list[tuple[FontInstance, FontInfo]],
    embedder: DinoEmbedder,
    config: Config | None = None,
    progress: Callable[[int, int], None] | None = None,
) -> IndexData:
    """Render the index strings of every instance and embed them (deterministic order)."""
    cfg = config or default_config()
    instances: list[FontInstance] = []
    chunks: list[NDArray[np.float32]] = []
    vi: list[int] = []
    vs: list[int] = []
    pending: list[NormalisedLine] = []
    for n, (inst, info) in enumerate(items):
        lines = render_index_lines(inst, info, cfg)
        if not lines:
            log.warning("%s: no index strings renderable, instance skipped", inst.key)
            continue
        row = len(instances)
        instances.append(inst)
        for sidx, ln in lines:
            pending.append(ln)
            vi.append(row)
            vs.append(sidx)
        if len(pending) >= 256:
            chunks.append(embedder.embed(pending))
            pending = []
        if progress:
            progress(n + 1, len(items))
    if pending:
        chunks.append(embedder.embed(pending))
    emb = np.concatenate(chunks) if chunks else np.zeros((0, 768), np.float32)
    from typetrace.index.provenance import corpus_sha256

    meta = {
        "adapter_sha256": embedder.adapter_sha256,
        "corpus_sha256": corpus_sha256(),
        "n_strings": str(cfg.index.n_strings),
        "dim": str(emb.shape[1]),
    }
    return IndexData(instances, emb, np.array(vi, np.int32), np.array(vs, np.int16), meta)
