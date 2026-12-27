"""M3 gate evaluation: family Recall@1/5/10 of the retrieval index on a Synth suite."""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import pandas as pd
from tabulate import tabulate

from bench.generators.synth import load_labels
from typetrace.errors import TypeTraceError
from typetrace.index.embed import DinoEmbedder
from typetrace.index.samples import normalise_line
from typetrace.index.store import FontIndex
from typetrace.ingest import load_image, preprocess
from typetrace.models import BBox

log = logging.getLogger(__name__)

MARGIN_PX = 6
LEN_BUCKETS = [(1, 3), (4, 6), (7, 15), (16, 10_000)]
GATE_RECALL10 = 0.97


def _bucket(v: float, buckets: list[tuple[int, int]]) -> str:
    for lo, hi in buckets:
        if lo <= v <= hi:
            return f"{lo}-{hi}" if hi < 10_000 else f"{lo}+"
    return "other"


def query_rows(
    labels: pd.DataFrame,
    root: Path,
    index: FontIndex,
    embedder: DinoEmbedder,
    embeddings: list[np.ndarray] | None = None,  # type: ignore[type-arg]
) -> pd.DataFrame:
    """Retrieve for every row (crop = ground-truth ink box + margin) and record the true rank."""
    out = []
    for _, r in labels.iterrows():
        rec: dict[str, object] = {"id": int(r["id"]), "rank": 99, "strict_rank": 99, "top3": ""}
        try:
            pre = preprocess(
                load_image(root / r["image"]),
                BBox(
                    x0=int(r.bbox_x0) - MARGIN_PX,
                    y0=int(r.bbox_y0) - MARGIN_PX,
                    x1=int(r.bbox_x1) + MARGIN_PX,
                    y1=int(r.bbox_y1) + MARGIN_PX,
                ),
            )
            vec = embedder.embed([normalise_line(pre.coverage)])[0]
            if embeddings is not None:
                embeddings.append(vec)
            hits = index.search_families(vec, 10)
            slugs = [h.slug for h in hits]
            expanded = [m for h in hits for m in ([h.slug, *[x for x in h.members if x != h.slug]])]
            rec["strict_rank"] = (
                expanded.index(r.family_slug) + 1 if r.family_slug in expanded else 99
            )
            truth = index.group_of[r.family_slug]
            rec["rank"] = slugs.index(truth) + 1 if truth in slugs else 99
            rec["top3"] = ",".join(slugs[:3])
        except TypeTraceError as exc:
            rec["error"] = str(exc)
        out.append(rec)
    return pd.DataFrame(out)


def recall_table(df: pd.DataFrame, by: str) -> pd.DataFrame:
    g = df.groupby(by, observed=True)
    t = pd.DataFrame(
        {
            "n": g.size(),
            "R@1": g["rank"].apply(lambda s: (s <= 1).mean()),
            "R@5": g["rank"].apply(lambda s: (s <= 5).mean()),
            "R@10": g["rank"].apply(lambda s: (s <= 10).mean()),
        }
    )
    return t.reset_index()


def run_m3(
    suite: str,
    index_dir: Path,
    report_dir: Path,
    adapter: Path | None = None,
    device: str = "cpu",
) -> pd.DataFrame:
    labels, root = load_labels(suite)
    index = FontIndex(index_dir)
    emb = DinoEmbedder(adapter=adapter, use_adapter=adapter is not None or None, device=device)
    index.check_embedder(emb.adapter_sha256)
    qvecs: list[np.ndarray] = []  # type: ignore[type-arg]
    res = query_rows(labels, root, index, emb, qvecs)
    report_dir.mkdir(parents=True, exist_ok=True)
    np.save(report_dir / f"{suite}_queries.npy", np.stack(qvecs))
    df = labels.merge(res, on="id")
    df["len_bucket"] = df.text_len.map(lambda v: _bucket(v, LEN_BUCKETS))
    df["size_bucket"] = pd.cut(df.size_px, [0, 16, 24, 40, 80]).astype(str)
    report_dir.mkdir(parents=True, exist_ok=True)
    df.to_parquet(report_dir / f"{suite}_m3.parquet")
    overall = {
        c: float((df["rank"] <= k).mean()) for c, k in (("R@1", 1), ("R@5", 5), ("R@10", 10))
    }
    lines = [
        f"# M3 retrieval on {suite} (n={len(df)}, {len(index.instances)} instances, "
        f"{index.n_vectors} vectors)",
        "",
        f"Recall@1 {overall['R@1']:.4f}, Recall@5 {overall['R@5']:.4f}, "
        f"**Recall@10 {overall['R@10']:.4f}** (gate {GATE_RECALL10:.2f}: "
        f"{'met' if overall['R@10'] >= GATE_RECALL10 else 'NOT MET'})",
    ]
    strict = {
        c: float((df["strict_rank"] <= k).mean()) for c, k in (("R@1", 1), ("R@5", 5), ("R@10", 10))
    }
    lines += [
        "",
        "**Strict per-family recall** (each returned group is expanded into its member families, "
        "representative first, then alphabetical; the true family must appear in the first k "
        f"entries): R@1 {strict['R@1']:.4f}, R@5 {strict['R@5']:.4f}, R@10 {strict['R@10']:.4f}",
    ]
    for by in ("len_bucket", "font_category", "size_bucket", "degradation", "dpr", "hinting"):
        t = recall_table(df, by)
        lines += [
            "",
            f"## by {by}",
            tabulate(t, headers="keys", tablefmt="github", showindex=False, floatfmt=".4f"),
        ]
    df["true_group"] = df.family_slug.map(index.group_of)
    groups: dict[str, list[str]] = {}
    for slug, g in index.group_of.items():
        groups.setdefault(g, []).append(slug)
    multi = {g: sorted(m) for g, m in groups.items() if len(m) > 1}
    lines += [
        "",
        f"## equivalence groups ({len(multi)} groups, {sum(map(len, multi.values()))} families)",
    ]
    lines += [f"- `{g}`: {', '.join(m)}" for g, m in sorted(multi.items())]
    miss = df[df["rank"] > 10]
    lines += ["", f"## misses at 10: {len(miss)}"]
    worst = miss.groupby("family_slug").size().sort_values(ascending=False).head(15)
    lines.append(tabulate(worst.reset_index(), headers=["family", "misses"], tablefmt="github"))
    (report_dir / f"{suite}_m3.md").write_text("\n".join(lines) + "\n")
    log.info("R@10 %.4f", overall["R@10"])
    return df
