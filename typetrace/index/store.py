"""Read-only access to a built index: FAISS HNSW + SQLite metadata + family aggregation."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from typetrace.config import Config, default_config
from typetrace.errors import IndexError_
from typetrace.index.corpus import FontInstance

FAISS_FILE = "hnsw.faiss"
SQLITE_FILE = "meta.sqlite"
EMB_FILE = "embeddings.npy"


@dataclass(frozen=True)
class FamilyHit:
    """A retrieved family: best cosine score over its vectors and all its instances."""

    slug: str
    family: str
    category: str
    score: float
    instances: tuple[FontInstance, ...]


class FontIndex:
    """A loaded index. Thread-unsafe, read-only."""

    def __init__(self, directory: Path, config: Config | None = None) -> None:
        import faiss

        self._cfg = config or default_config()
        faiss_path, db_path = directory / FAISS_FILE, directory / SQLITE_FILE
        if not faiss_path.exists() or not db_path.exists():
            raise IndexError_(f"no index in {directory}; run `typetrace index build`")
        self._faiss: Any = faiss.read_index(str(faiss_path))
        faiss.ParameterSpace().set_index_parameter(
            self._faiss, "efSearch", self._cfg.index.hnsw_ef_search
        )
        con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        try:
            rows = con.execute(
                "SELECT id, family, slug, category, style, weight, path, license "
                "FROM instances ORDER BY id"
            ).fetchall()
            vec = con.execute("SELECT instance_id FROM vectors ORDER BY vec_id").fetchall()
        finally:
            con.close()
        self.instances = [
            FontInstance(r[1], r[2], r[3], r[4], r[5], Path(r[6]), r[7]) for r in rows
        ]
        self._vec_instance = np.array([v[0] for v in vec], np.int32)
        self._by_slug: dict[str, list[int]] = {}
        for i, inst in enumerate(self.instances):
            self._by_slug.setdefault(inst.slug, []).append(i)

    @property
    def n_vectors(self) -> int:
        return int(self._faiss.ntotal)

    def search_families(self, query: NDArray[np.float32], k: int | None = None) -> list[FamilyHit]:
        """Top families for one unit vector ``(768,)``: max score per family, best first.

        Every instance of each returned family is attached to the hit.
        """
        ic = self._cfg.index
        scores, ids = self._faiss.search(query.reshape(1, -1).astype(np.float32), ic.search_k)
        best: dict[str, float] = {}
        for s, v in zip(scores[0], ids[0], strict=True):
            if v < 0:
                continue
            slug = self.instances[int(self._vec_instance[v])].slug
            if slug not in best:  # results arrive sorted, first hit is the max
                best[slug] = float(s)
        ranked = sorted(best.items(), key=lambda kv: (-kv[1], kv[0]))[: k or ic.top_families]
        hits = []
        for slug, score in ranked:
            insts = tuple(self.instances[i] for i in self._by_slug[slug])
            hits.append(FamilyHit(slug, insts[0].family, insts[0].category, score, insts))
        return hits
