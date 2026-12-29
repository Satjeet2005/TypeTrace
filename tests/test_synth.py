"""Synth generator: vocabulary split, colours, deterministic sampling, labels."""

from __future__ import annotations

import random
from pathlib import Path

import numpy as np
import pytest

from bench.generators.synth import (
    SUITES,
    contrast,
    generate,
    glyph_extents_em,
    probe_height_px,
    random_color_pair,
    sample_params,
)
from bench.generators.vocab import make_text, vocab_split
from typetrace.fonts import load_font_info


def test_vocab_split_is_disjoint_and_about_20_percent() -> None:
    tune, test = vocab_split("tune"), vocab_split("test")
    for cat in tune:
        assert not set(tune[cat]) & set(test[cat])
    n_test = sum(len(v) for v in test.values())
    n_all = n_test + sum(len(v) for v in tune.values())
    assert 0.1 < n_test / n_all < 0.3


def test_tune_strings_never_use_test_vocabulary() -> None:
    test_items = {i for v in vocab_split("test").values() for i in v}
    rng = random.Random(0)
    for _ in range(600):
        text, cat = make_text(rng, "tune")
        assert 1 <= len(text) <= 40
        if cat in ("button", "heading", "nav", "short"):
            assert text not in test_items
        if cat == "body":
            assert not set(text.lower().split()) & {
                w.lower() for w in vocab_split("test")["word"]
            } - {w.lower() for w in vocab_split("tune")["word"]}


def test_color_pairs_meet_contrast() -> None:
    rng = random.Random(3)
    for _ in range(100):
        fg, bg = random_color_pair(rng)
        assert contrast(fg, bg) >= 3.0
    assert contrast((0, 0, 0), (255, 255, 255)) == pytest.approx(21.0)


def test_suite_definitions() -> None:
    assert SUITES["synth-tune"].n == 1000 and SUITES["synth-tune"].seed == 1001
    assert SUITES["synth-hinted"].n == 200 and SUITES["synth-hinted"].seed == 3001
    assert dict(SUITES["synth-hinted"].hinting) == {"full": 1.0}
    # synth-test is defined (research prep) but locked and not generated until M5
    assert SUITES["synth-test"].split == "test" and "synth-val" in SUITES


def test_sampling_is_deterministic_and_matches_spec(font_dir: Path) -> None:
    fonts = [load_font_info(p) for p in sorted(font_dir.glob("*.ttf"))]
    a = sample_params(SUITES["synth-tune"], fonts)
    b = sample_params(SUITES["synth-tune"], fonts)
    assert a == b and len(a) == 1000
    assert {s.hinting for s in a} == {"none", "slight"}
    assert 0.62 < np.mean([s.hinting == "none" for s in a]) < 0.78
    assert {s.dpr for s in a} == {1, 2, 3}
    assert all(11 <= s.size_css <= 72 and -0.05 <= s.tracking_em <= 0.10 for s in a)
    assert all(1 <= len(s.text) <= 40 for s in a)
    assert 0.2 < np.mean([s.degradation != "none" for s in a]) < 0.4
    assert 0.12 < np.mean([s.fg != (0, 0, 0) for s in a]) < 0.28
    assert all(contrast(s.fg, s.bg) >= 3.0 for s in a)
    assert all(60 <= s.jpeg_quality <= 95 for s in a if s.degradation == "jpeg")
    assert all(0.5 <= s.down_factor <= 0.9 for s in a if s.degradation == "downscale")
    hinted = sample_params(SUITES["synth-hinted"], fonts)
    assert {s.hinting for s in hinted} == {"full"}


def test_glyph_extents_use_real_outlines_not_os2(font_dir: Path) -> None:
    inter = load_font_info(font_dir / "Inter-Variable.ttf")
    ext = glyph_extents_em(inter, 400, 32.0)
    # Inter's flat x is ~5% below OS/2 sxHeight at opsz 32 (the reason OS/2 is not used).
    assert ext["x"] < inter.sx_height / inter.units_per_em * 0.97
    assert ext["H"] > ext["x"] > 0 > ext["p"] and ext["l"] > ext["H"] * 0.95
    lora = load_font_info(font_dir / "Lora-Variable.ttf")
    assert glyph_extents_em(lora, 500, 20.0)["x"] == pytest.approx(
        lora.sx_height / lora.units_per_em, rel=0.01
    )


@pytest.mark.slow
def test_generate_small_suite_with_chromium(font_dir: Path, tmp_path: Path) -> None:
    from playwright.sync_api import Error as PlaywrightError

    try:
        df = generate("synth-tune", font_dir, tmp_path, n=12)
    except PlaywrightError as exc:
        pytest.skip(f"Chromium unavailable: {exc}")
    assert len(df) == 12 and set(df.hinting) <= {"none", "slight"}
    for col in (
        "text",
        "font_file",
        "family",
        "weight",
        "size_px",
        "tracking_em",
        "dpr",
        "hinting",
        "degradation",
        "bbox_x0",
        "baseline_px",
        "xheight_px_gt",
        "xheight_design_px",
    ):
        assert col in df.columns
    row = df.iloc[0]
    assert (tmp_path / "synth-tune" / row["image"]).exists()
    assert (tmp_path / "synth-tune" / "labels.parquet").exists()
    assert (df.bbox_x1 > df.bbox_x0).all() and (df.baseline_px > df.bbox_y0).all()
    again = generate("synth-tune", font_dir, tmp_path / "again", n=12)
    assert again.drop(columns=["image"]).equals(df.drop(columns=["image"]))  # deterministic


@pytest.mark.parametrize(("top", "bottom"), [(10.0, 30.0), (10.25, 29.6), (7.8, 41.35)])
def test_probe_height_recovers_fractional_flat_edges(top: float, bottom: float) -> None:
    cov = np.zeros((60, 40), np.float32)
    for r in range(60):  # exact area coverage of rows by [top, bottom)
        cov[r, 10:30] = max(0.0, min(r + 1, bottom) - max(r, top))
    assert probe_height_px(cov) == pytest.approx(bottom - top, abs=0.02)


def test_gate_vocabulary_is_disjoint_from_the_original_vocabulary() -> None:
    from bench.generators import vocab, vocab_gate

    old = {
        s.lower() for s in vocab.BUTTONS + vocab.HEADINGS + vocab.NAV + vocab.WORDS + vocab.SHORT
    }
    new = (
        vocab_gate.GATE_BUTTONS
        + vocab_gate.GATE_HEADINGS
        + vocab_gate.GATE_NAV
        + vocab_gate.GATE_SHORT
        + vocab_gate.GATE_SHORT2
    )
    assert all(len(x.replace(" ", "")) <= 3 for x in vocab_gate.GATE_SHORT2)
    assert len(new) == len(set(new))
    assert not [s for s in new if s.lower() in old]
