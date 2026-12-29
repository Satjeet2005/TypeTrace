"""Write a built index to disk (``output/`` owns writes, invariant 3)."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

import numpy as np

from typetrace.config import Config, default_config
from typetrace.index.build import IndexData
from typetrace.index.store import EMB_FILE, FAISS_FILE, SQLITE_FILE


def write_index(data: IndexData, directory: Path, config: Config | None = None) -> None:
    """Persist ``data``: HNSW (inner product, single-threaded build), SQLite metadata, npy."""
    import faiss

    ic = (config or default_config()).index
    directory.mkdir(parents=True, exist_ok=True)
    dim = int(data.embeddings.shape[1])
    index = faiss.IndexHNSWFlat(dim, ic.hnsw_m, faiss.METRIC_INNER_PRODUCT)
    index.hnsw.efConstruction = ic.hnsw_ef_construction
    faiss.omp_set_num_threads(1)
    index.add(data.embeddings)
    faiss.write_index(index, str(directory / FAISS_FILE))
    np.save(directory / EMB_FILE, data.embeddings)

    db = directory / SQLITE_FILE
    db.unlink(missing_ok=True)
    con = sqlite3.connect(db)
    try:
        con.execute(
            "CREATE TABLE instances (id INTEGER PRIMARY KEY, family TEXT, slug TEXT, category TEXT,"
            " style TEXT, weight REAL, path TEXT, license TEXT, latin_group TEXT)"
        )
        con.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT)")
        con.executemany("INSERT INTO meta VALUES (?,?)", sorted(data.meta.items()))
        con.execute(
            "CREATE TABLE vectors "
            "(vec_id INTEGER PRIMARY KEY, instance_id INTEGER, string_idx INTEGER)"
        )
        con.executemany(
            "INSERT INTO instances VALUES (?,?,?,?,?,?,?,?,?)",
            [
                (
                    i,
                    f.family,
                    f.slug,
                    f.category,
                    f.style,
                    f.weight,
                    str(f.path),
                    f.license,
                    f.group,
                )
                for i, f in enumerate(data.instances)
            ],
        )
        con.executemany(
            "INSERT INTO vectors VALUES (?,?,?)",
            [
                (v, int(a), int(b))
                for v, (a, b) in enumerate(zip(data.vec_instance, data.vec_string, strict=True))
            ],
        )
        con.commit()
    finally:
        con.close()


GLYPH_PROTOS_FILE = "glyph_protos.npz"


def write_glyph_protos(arrays: dict[str, np.ndarray[Any, Any]], directory: Path) -> Path:
    """Write the glyph prototype arrays next to the index; returns the file path."""
    path = directory / GLYPH_PROTOS_FILE
    np.savez_compressed(path, **arrays)  # type: ignore[arg-type]
    return path
