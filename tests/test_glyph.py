"""Glyph channel (M7.1): normalisation, cropping, network shapes, fusion penalty, defaults."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from typetrace.config import default_config
from typetrace.index.glyph import GlyphScores, build_glyph_net, embed_glyphs, log_softmax
from typetrace.index.glyph_render import (
    CHAR_IDX,
    SIDE,
    GlyphInstance,
    GlyphRaster,
    augment,
    normalize_glyph,
)
from typetrace.models import OcrChar, OcrLine
from typetrace.text.glyph_boxes import glyph_crops, ink_runs
from typetrace.verdict import FusionInput, fused_scores

FONTS = Path(__file__).parent / "fonts"


def _inst() -> GlyphInstance:
    return GlyphInstance(0, "inter", "inter", str(FONTS / "Inter-Variable.ttf"), 400.0,
                         (("wght", 100.0, 400.0, 900.0), ("opsz", 14.0, 14.0, 32.0)),
                         (CHAR_IDX["a"],), 0)  # fmt: skip


def test_normalize_glyph_shape_and_centering() -> None:
    cov = np.zeros((20, 10), np.float32)
    cov[5:15, 2:8] = 1.0
    g = normalize_glyph(cov)
    assert g is not None and g.shape == (SIDE, SIDE) and g.dtype == np.uint8
    ys, xs = np.nonzero(g > 127)
    assert abs((ys.min() + ys.max()) / 2 - (SIDE - 1) / 2) < 2
    assert abs((xs.min() + xs.max()) / 2 - (SIDE - 1) / 2) < 2
    assert normalize_glyph(np.zeros((8, 8), np.float32)) is None


def test_rasteriser_is_deterministic() -> None:
    gr = GlyphRaster()
    a = gr.render(_inst(), "a", 40.0, fx=0.25, fy=0.5)
    b = GlyphRaster().render(_inst(), "a", 40.0, fx=0.25, fy=0.5)
    assert a.size > 0 and np.array_equal(a, b)


def test_augment_is_seeded() -> None:
    cov = GlyphRaster().render(_inst(), "a", 40.0)
    x = augment(cov, np.random.default_rng(5))
    y = augment(cov, np.random.default_rng(5))
    assert np.array_equal(x, y) and x.dtype == np.float32 and x.min() >= 0.0 and x.max() <= 1.0


def _line_cov() -> np.ndarray:
    cov = np.zeros((20, 40), np.float32)
    cov[4:16, 3:8] = 1.0
    cov[4:16, 14:19] = 1.0
    cov[4:16, 26:33] = 1.0
    return cov


def test_ink_runs_split_on_blank_columns() -> None:
    runs = ink_runs(_line_cov())
    assert [(r[0], r[2]) for r in runs] == [(3, 8), (14, 19), (26, 33)]


def test_crops_use_runs_when_counts_match_and_ignore_user_text_boxes() -> None:
    cov = _line_cov()
    ocr = OcrLine(text="abc", conf=0.9, chars=[
        OcrChar(char=c, conf=0.9, x0=x, y0=2, x1=x + 6, y1=18) for c, x in zip("abc", (2, 13, 25), strict=True)
    ])  # fmt: skip
    g, ch = glyph_crops(cov, ocr)
    assert g.shape == (3, SIDE, SIDE) and ch == ["a", "b", "c"]
    user = OcrLine(text="abc", conf=1.0, chars=[OcrChar(char=c, conf=1.0) for c in "abc"],
                   source="user")  # fmt: skip
    g2, ch2 = glyph_crops(cov, user)
    assert ch2 == ["a", "b", "c"] and np.array_equal(g, g2)
    bad = OcrLine(text="ab", conf=1.0, chars=[OcrChar(char=c, conf=1.0) for c in "ab"],
                  source="user")  # fmt: skip
    assert glyph_crops(cov, bad)[1] == ["", "", ""]  # counts differ: unknown characters


def test_network_shapes_and_determinism() -> None:
    import torch

    torch.manual_seed(0)
    m = build_glyph_net(7, 11).eval()
    x = np.random.default_rng(0).integers(0, 255, (5, SIDE, SIDE)).astype(np.uint8)
    e, lp = embed_glyphs(m, x)
    e2, _ = embed_glyphs(m, x)
    assert e.shape == (5, 128) and lp.shape == (5, 7) and np.array_equal(e, e2)
    assert np.allclose(np.linalg.norm(e, axis=1), 1.0, atol=1e-4)
    assert np.allclose(np.exp(lp).sum(1), 1.0, atol=1e-4)


def test_log_softmax_and_penalty() -> None:
    assert np.allclose(np.exp(log_softmax(np.array([[1.0, 2.0, 3.0]]))).sum(), 1.0)
    s = GlyphScores(np.array([-3.0, -1.0, -2.0], np.float32), np.zeros((1, 3), np.float32), ("a",))
    assert np.allclose(s.penalty, [2.0, 0.0, 1.0])


def test_glyph_is_off_by_default_and_penalty_only_when_enabled() -> None:
    cfg = default_config()
    items = [FusionInput("a", 0.1, 0.9, 0.0), FusionInput("b", 0.1, 0.9, 10.0)]
    base = fused_scores(items, 0.9, 0.5, 8, cfg)
    if not cfg.glyph.enabled:
        assert base[0] == base[1]
    on = cfg.model_copy(
        update={"glyph": cfg.glyph.model_copy(update={"enabled": True, "lam": 0.02})}
    )
    s = fused_scores(items, 0.9, 0.5, 8, on)
    assert abs((s[1] - s[0]) - 0.2) < 1e-9
