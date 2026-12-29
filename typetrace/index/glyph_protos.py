"""Character prototypes for the glyph channel (built offline; ``typetrace index build-glyph``).

For every (index instance, character the font covers) the glyph is rasterised cleanly at three
sizes, embedded by the frozen glyph network, averaged and L2-normalised. The result is stored as
``glyph_protos.npz``: ``emb (P, 128) float16``, ``pairs (P, 3) int32`` (instance row, character
index, design index) and ``groups`` (the sorted design ids the network was trained for).
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from typetrace.index.glyph import EMB_DIM, build_glyph_net, embed_glyphs
from typetrace.index.glyph_render import (
    CHARSET,
    GlyphRaster,
    load_glyph_instances,
    normalize_glyph,
)
from typetrace.index.store import FontIndex

SIZES = ((16.0, 1.0), (28.0, 2.0), (48.0, 2.0))  # (device px, dpr); opsz = px / dpr


def build_protos(
    index: FontIndex,
    model_path: Path,
    device: str = "cpu",
    progress: Callable[[int, int], None] | None = None,
) -> dict[str, NDArray[Any]]:
    """Prototype arrays for ``index`` (see module docstring)."""
    import torch

    insts, groups = load_glyph_instances(index)
    ck = torch.load(model_path, map_location="cpu", weights_only=False)
    if list(ck["groups"]) != groups:
        raise ValueError("glyph model was trained for a different set of designs")
    model = build_glyph_net(ck["n_groups"], ck["n_inst"])
    model.load_state_dict(ck["state"])
    model.to(device).eval()
    gr = GlyphRaster()
    pairs: list[tuple[int, int, int]] = []
    embs: list[NDArray[np.float32]] = []
    batch: list[NDArray[np.uint8]] = []
    owner: list[tuple[int, int, int]] = []  # (pair row, instance, char)

    def flush() -> None:
        if not batch:
            return
        e, _ = embed_glyphs(model, np.stack(batch), torch.device(device))
        acc: dict[int, list[NDArray[np.float32]]] = {}
        for (row, _, _), v in zip(owner, e, strict=True):
            acc.setdefault(row, []).append(v)
        for row in sorted(acc):
            m = np.mean(acc[row], axis=0)
            embs[row] = (m / max(float(np.linalg.norm(m)), 1e-9)).astype(np.float32)
        batch.clear()
        owner.clear()

    for k, inst in enumerate(insts):
        for ci in inst.chars:
            glyphs = []
            for px, dpr in SIZES:
                try:
                    cov = gr.render(inst, CHARSET[ci], px, hinting="none", fx=0.25, fy=0.5, dpr=dpr)
                except Exception:  # freetype raises assorted types on odd glyphs
                    continue
                g = normalize_glyph(cov) if cov.size else None
                if g is not None:
                    glyphs.append(g)
            if not glyphs:
                continue
            row = len(pairs)
            pairs.append((inst.idx, ci, inst.gidx))
            embs.append(np.zeros(EMB_DIM, np.float32))
            for g in glyphs:
                batch.append(g)
                owner.append((row, inst.idx, ci))
        if len(batch) >= 4096:
            flush()
        if progress is not None:
            progress(k + 1, len(insts))
    flush()
    return {
        "emb": np.stack(embs).astype(np.float16),
        "pairs": np.array(pairs, np.int32),
        "groups": np.array(groups),
    }
