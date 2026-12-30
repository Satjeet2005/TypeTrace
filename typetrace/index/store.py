"""Read-only access to a built index: FAISS HNSW + SQLite metadata + family aggregation."""

from __future__ import annotations

import json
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
NEAR_DUPS_FILE = "near_dups.json"  # optional: design sets with near-identical outlines (M7.3)
EMB_FILE = "embeddings.npy"


@dataclass(frozen=True)
class FamilyHit:
    """A retrieved design: best cosine score over its vectors, with all instances.

    Families whose Latin outlines are identical (``FontInstance.group``) are one design: ``slug``
    is the group id (a member family slug), ``members`` lists every member family slug.
    """

    slug: str
    family: str
    category: str
    score: float
    instances: tuple[FontInstance, ...]
    members: tuple[str, ...] = ()


def _load_near_dups(path: Path) -> dict[str, frozenset[str]]:
    """``design -> its near-duplicate set`` (empty when the optional file is absent)."""
    if not path.exists():
        return {}
    sets = json.loads(path.read_text()).get("sets", [])
    return {g: frozenset(s) for s in sets for g in s}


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
                "SELECT id, family, slug, category, style, weight, path, license, latin_group "
                "FROM instances ORDER BY id"
            ).fetchall()
            vec = con.execute("SELECT instance_id FROM vectors ORDER BY vec_id").fetchall()
            self.meta = dict(con.execute("SELECT key, value FROM meta").fetchall())
        finally:
            con.close()
        self.instances = [
            FontInstance(r[1], r[2], r[3], r[4], r[5], Path(r[6]), r[7], r[8]) for r in rows
        ]
        self.near_dups: dict[str, frozenset[str]] = _load_near_dups(directory / NEAR_DUPS_FILE)
        self._vec_instance = np.array([v[0] for v in vec], np.int32)
        self._by_group: dict[str, list[int]] = {}
        self.group_of: dict[str, str] = {}
        for i, inst in enumerate(self.instances):
            self._by_group.setdefault(inst.group, []).append(i)
            self.group_of[inst.slug] = inst.group

    def hit_for_group(self, group: str, score: float) -> FamilyHit:
        """A :class:`FamilyHit` for a design with a given score (used for injected designs)."""
        insts = tuple(self.instances[i] for i in self._by_group[group])
        rep = next((x for x in insts if x.slug == group), insts[0])
        return FamilyHit(
            group, rep.family, rep.category, score, insts, tuple(sorted({x.slug for x in insts}))
        )

    @property
    def groups(self) -> list[str]:
        """Sorted design (equivalence group) ids."""
        return sorted(self._by_group)

    def instances_of(self, slug: str) -> list[FontInstance]:
        """All instances of one family (empty for unknown slugs)."""
        g = self.group_of.get(slug)
        if g is None:
            return []
        return [self.instances[i] for i in self._by_group[g] if self.instances[i].slug == slug]

    def group_members(
        self, group: str, members: list[str], style: str, ext: str | None = None
    ) -> tuple[list[str], list[str | None]]:
        """``(font ids, licences)`` for ``members`` (family names): per family the instance whose
        file stem matches ``style``'s file (same variable/static flavour) else the first by path."""
        out_ids: list[str] = []
        out_lic: list[str | None] = []
        idx = self._by_group.get(group, [])
        for fam in members:
            insts = sorted(
                (self.instances[i] for i in idx if self.instances[i].family == fam),
                key=lambda x: str(x.path),
            )
            if not insts:
                out_ids.append("")
                out_lic.append(None)
                continue
            pick = next((x for x in insts if x.style == style), insts[0])
            out_ids.append(pick.path.name)
            out_lic.append(pick.license)
        return out_ids, out_lic

    def group_info(self, group: str) -> tuple[str, list[str]]:
        """``(canonical family, member families)`` of an equivalence group (identical outlines).

        The canonical name is a real member (its CSS family name works): the member whose name
        mentions ``Latin``, else the one named like the common word prefix, else the member whose
        slug is the group id. Members are sorted with the canonical one first.
        """
        idx = self._by_group.get(group, [])
        fams = sorted({self.instances[i].family for i in idx})
        if not fams:
            return group, []
        prefix: list[str] = []
        for words in zip(*(f.split() for f in fams), strict=False):
            if len(set(words)) != 1:
                break
            prefix.append(words[0])
        by_slug = next(
            (self.instances[i].family for i in idx if self.instances[i].slug == group), ""
        )
        canonical = (
            next((f for f in fams if "Latin" in f.split()), "")
            or next((f for f in fams if f == " ".join(prefix)), "")
            or by_slug
            or fams[0]
        )
        return canonical, [canonical, *[f for f in fams if f != canonical]]

    def check_embedder(self, adapter_sha256: str) -> None:
        """Raise unless the index was built with the embedder that now queries it."""
        if self.meta.get("adapter_sha256", "") != adapter_sha256:
            raise IndexError_("index was built with a different retrieval adapter; rebuild it")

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
            slug = self.instances[int(self._vec_instance[v])].group
            if slug not in best:  # results arrive sorted, first hit is the max
                best[slug] = float(s)
        ranked = sorted(best.items(), key=lambda kv: (-kv[1], kv[0]))[: k or ic.top_families]
        hits = []
        for slug, score in ranked:
            insts = tuple(self.instances[i] for i in self._by_group[slug])
            rep = next((x for x in insts if x.slug == slug), insts[0])
            members = tuple(sorted({x.slug for x in insts}))
            hits.append(FamilyHit(slug, rep.family, rep.category, score, insts, members))
        return hits
