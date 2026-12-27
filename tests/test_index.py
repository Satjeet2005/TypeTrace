"""Corpus config, line normalisation, embedding, index build/query round trip."""

from __future__ import annotations

import re
import shutil
from pathlib import Path

import cv2
import numpy as np
import pytest

from bench.generators.vocab import vocab_split
from typetrace.config import default_config
from typetrace.errors import IndexError_
from typetrace.fonts import load_font_info
from typetrace.index.corpus import (
    FamilyEntry,
    enumerate_instances,
    load_corpus_config,
    weight_values,
)
from typetrace.index.samples import INDEX_STRINGS, normalise_line
from typetrace.models import RenderParams
from typetrace.render import render

FONTS = Path(__file__).parent / "fonts"
MODEL = Path(__file__).resolve().parents[1] / default_config().index.model_dir


def test_corpus_config_counts_and_must_include() -> None:
    indexed, holdout = load_corpus_config()
    names = {f.name for f in indexed}
    assert len(indexed) == 300 and len(holdout) == 30
    assert not names & {f.name for f in holdout}
    for must in ("Inter", "Roboto", "Lora", "JetBrains Mono", "Fira Code", "Source Sans 3"):
        assert must in names
    assert {f.license for f in indexed + holdout} <= set(default_config().licenses.accepted) | {
        "OFL",
        "APACHE2",
        "UFL",
    }


def test_index_strings_disjoint_from_synth_vocabulary() -> None:
    pool = {s.lower() for v in vocab_split("tune").values() for s in v}
    assert not {s.lower() for s in INDEX_STRINGS} & pool


def test_weight_values_variable_and_static() -> None:
    inter = load_font_info(FONTS / "Inter-Variable.ttf")
    assert weight_values(inter, 100) == [float(w) for w in range(100, 1000, 100)]
    assert weight_values(inter, 300)[0] == 300.0


def test_normalise_line_geometry_and_determinism() -> None:
    f = load_font_info(FONTS / "Inter-Variable.ttf")
    cov = render("Hamburg", f, RenderParams(size_px=40, weight=400)).coverage
    a, b = normalise_line(cov), normalise_line(cov.copy())
    ic = default_config().index
    assert a.image.shape == (ic.line_height_px + 2 * ic.pad_rows_px, ic.max_width_px)
    assert a.image.dtype == np.float32 and a.image.min() >= 0 and a.image.max() <= 1
    assert np.array_equal(a.image, b.image) and a.valid_cols == b.valid_cols
    assert 1 <= a.valid_cols <= ic.max_width_px // 14
    # scale invariance: the same text at 2x size normalises to nearly the same picture
    big = render("Hamburg", f, RenderParams(size_px=80, weight=400)).coverage
    c = normalise_line(big)
    assert c.valid_cols == a.valid_cols
    ba, bc = cv2.GaussianBlur(a.image, (0, 0), 2), cv2.GaussianBlur(c.image, (0, 0), 2)
    assert float(np.corrcoef(ba.ravel(), bc.ravel())[0, 1]) > 0.8


def test_normalise_line_rejects_blank() -> None:
    with pytest.raises(IndexError_):
        normalise_line(np.zeros((20, 50), np.float32))


def test_package_has_no_network_imports() -> None:
    bad = re.compile(
        r"^\s*(import|from)\s+(requests|urllib|http|socket|httpx|huggingface_hub)\b", re.M
    )
    for p in (Path(__file__).resolve().parents[1] / "typetrace").rglob("*.py"):
        assert not bad.search(p.read_text()), p


@pytest.fixture(scope="module")
def fixture_corpus(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, list[FamilyEntry]]:
    root = tmp_path_factory.mktemp("corpus")
    fams = []
    for ttf in sorted(FONTS.glob("*.ttf")):
        stem = ttf.stem.split("-")[0]
        d = root / stem.lower()
        d.mkdir()
        shutil.copy(ttf, d / ttf.name)
        lic = FONTS / f"OFL-{stem}.txt"
        shutil.copy(lic, d / "OFL.txt")
        fams.append(FamilyEntry(stem, stem.lower(), "OFL", "FIXTURE"))
    return root, fams


@pytest.mark.slow
@pytest.mark.skipif(not (MODEL / "config.json").exists(), reason="DINOv2 weights not fetched")
def test_embed_build_query_round_trip(
    fixture_corpus: tuple[Path, list[FamilyEntry]], tmp_path: Path
) -> None:
    from typetrace.index.build import build_index_data
    from typetrace.index.embed import DinoEmbedder
    from typetrace.index.query import retrieve
    from typetrace.index.store import FontIndex
    from typetrace.output.index_store import write_index

    root, fams = fixture_corpus
    emb = DinoEmbedder(use_adapter=False)
    items = enumerate_instances(root, fams)
    data = build_index_data(items, emb)
    assert data.embeddings.shape[0] == len(data.vec_instance) > 0
    assert np.allclose(np.linalg.norm(data.embeddings, axis=1), 1.0, atol=1e-4)
    write_index(data, tmp_path / "idx")
    index = FontIndex(tmp_path / "idx")
    assert index.n_vectors == len(data.embeddings)
    for ttf in sorted(FONTS.glob("*.ttf")):
        slug = ttf.stem.split("-")[0].lower()
        font = load_font_info(ttf)
        # an exact index render (string, size, grid weight) must return its own family first
        exact = render(
            INDEX_STRINGS[5],
            font,
            RenderParams(size_px=default_config().index.index_font_size_px, weight=400),
        ).coverage
        hit = retrieve(exact, index, emb, k=3)[0]
        assert hit.slug == slug and hit.score > 0.999 and len(hit.instances) >= 1
        # an unseen string at an off-grid weight: only mechanics are asserted (the frozen
        # encoder is not accurate enough for more; see docs/reports/M3.md)
        cov = render("Notable pixels", font, RenderParams(size_px=33, weight=450)).coverage
        assert len(retrieve(cov, index, emb, k=5)) == 5
    # determinism of the embedding
    ln = normalise_line(cov)
    assert np.array_equal(emb.embed([ln]), emb.embed([ln]))


def test_identical_latin_outlines_share_a_group(tmp_path: Path) -> None:
    """Two families with the same glyphs form one equivalence group; different fonts do not."""
    fams = []
    for slug, src in (
        ("alpha", "Inter-Variable"),
        ("beta", "Inter-Variable"),
        ("gamma", "Lora-Variable"),
    ):
        d = tmp_path / slug
        d.mkdir()
        shutil.copy(FONTS / f"{src}.ttf", d / f"{slug}.ttf")
        shutil.copy(FONTS / f"OFL-{src.split('-')[0]}.txt", d / "OFL.txt")
        fams.append(FamilyEntry(slug.title(), slug, "OFL", "SANS_SERIF"))
    groups = {inst.slug: inst.group for inst, _ in enumerate_instances(tmp_path, fams)}
    assert groups == {"alpha": "alpha", "beta": "alpha", "gamma": "gamma"}


ADAPTER = Path(__file__).resolve().parents[1] / default_config().index.adapter


@pytest.mark.slow
@pytest.mark.skipif(
    not (MODEL / "config.json").exists() or not ADAPTER.is_file(),
    reason="DINOv2 weights or retrieval adapter not present",
)
def test_adapter_embeds_unit_vectors_of_head_dimension() -> None:
    from typetrace.index.embed import DinoEmbedder

    emb = DinoEmbedder()  # adapter from config
    f = load_font_info(FONTS / "Inter-Variable.ttf")
    ln = normalise_line(render("Sample", f, RenderParams(size_px=40, weight=400)).coverage)
    v = emb.embed([ln])
    assert v.shape == (1, emb.dim) and emb.dim == 256
    assert abs(float(np.linalg.norm(v[0])) - 1.0) < 1e-4
    assert np.array_equal(v, emb.embed([ln]))


@pytest.mark.skipif(not (Path("data/index/meta.sqlite")).exists(), reason="index not built")
def test_built_index_never_contains_holdout_families() -> None:
    import sqlite3

    _, holdout = load_corpus_config()
    con = sqlite3.connect("data/index/meta.sqlite")
    slugs = {s for (s,) in con.execute("SELECT DISTINCT slug FROM instances")}
    assert not slugs & {h.slug for h in holdout}
    assert {lic for (lic,) in con.execute("SELECT DISTINCT license FROM instances")} <= {
        "OFL-1.1",
        "Apache-2.0",
        "UFL-1.0",
    }


def test_adapter_provenance_is_enforced(tmp_path: Path) -> None:
    import json

    from typetrace.index.provenance import corpus_sha256, sha256_file, verify_adapter

    a = tmp_path / "ad.pt"
    a.write_bytes(b"weights")
    with pytest.raises(IndexError_, match="no provenance"):
        verify_adapter(a)
    meta = {"adapter_sha256": sha256_file(a), "corpus_sha256": corpus_sha256()}
    a.with_suffix(".json").write_text(json.dumps(meta))
    assert verify_adapter(a)["adapter_sha256"] == meta["adapter_sha256"]
    a.write_bytes(b"tampered")
    with pytest.raises(IndexError_, match="SHA-256"):
        verify_adapter(a)
    a.write_bytes(b"weights")
    a.with_suffix(".json").write_text(json.dumps({**meta, "corpus_sha256": "0" * 64}))
    with pytest.raises(IndexError_, match="another corpus"):
        verify_adapter(a)
