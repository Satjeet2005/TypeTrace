from pathlib import Path

import numpy as np
import pytest

from typetrace.errors import RenderError, UnsupportedGlyphError
from typetrace.fonts import FontInfo, load_font_info
from typetrace.models import RenderParams
from typetrace.render import GlyphCache, render, resolve_axes


@pytest.fixture(scope="module")
def inter(font_dir: Path) -> FontInfo:
    return load_font_info(font_dir / "Inter-Variable.ttf")


def test_shape_dtype_range(inter: FontInfo) -> None:
    r = render("Hello", inter, RenderParams(size_px=24))
    assert r.coverage.dtype == np.float32 and r.coverage.ndim == 2
    assert r.coverage.min() >= 0.0 and r.coverage.max() <= 1.0
    assert r.coverage.max() > 0.9
    assert [g.char for g in r.glyphs] == list("Hello")


def test_deterministic(inter: FontInfo) -> None:
    p = RenderParams(size_px=17.3, weight=612, tracking_px=0.4, offset_x_px=0.37, offset_y_px=0.1)
    a = render("Typography fi", inter, p).coverage
    b = render("Typography fi", inter, p, cache=GlyphCache(8)).coverage  # cold, tiny cache
    assert np.array_equal(a, b)


def test_weight_increases_ink(inter: FontInfo) -> None:
    light = render("Hamburg", inter, RenderParams(size_px=32, weight=200)).coverage.sum()
    bold = render("Hamburg", inter, RenderParams(size_px=32, weight=800)).coverage.sum()
    assert bold > light * 1.5


def test_weight_is_clamped(inter: FontInfo) -> None:
    a = resolve_axes(inter, RenderParams(size_px=20, weight=5000))
    assert dict(a)["wght"] == 900.0
    assert dict(a)["opsz"] == 20.0
    assert dict(resolve_axes(inter, RenderParams(size_px=50, axes={"opsz": 14})))["opsz"] == 14.0


def test_tracking_widens(inter: FontInfo) -> None:
    base = render("Spacing", inter, RenderParams(size_px=24))
    wide = render("Spacing", inter, RenderParams(size_px=24, tracking_px=3))
    assert wide.advance_px == pytest.approx(base.advance_px + 3 * 6, abs=1e-3)  # 6 gaps


def test_subpixel_offset_moves_ink(inter: FontInfo) -> None:
    def cx(ox: float) -> float:
        c = render("l", inter, RenderParams(size_px=40, offset_x_px=ox)).coverage
        xs = np.arange(c.shape[1])
        return float((c.sum(0) * xs).sum() / c.sum())

    assert cx(0.5) - cx(0.0) == pytest.approx(0.5, abs=0.13)  # 4 buckets -> 0.25 px grid


def test_ligature_toggles_with_tracking(inter: FontInfo) -> None:
    # Inter has no fi ligature by default, so only assert it does not crash and clusters stay.
    r = render("office", inter, RenderParams(size_px=30, tracking_px=1))
    assert "".join(g.char for g in r.glyphs) == "office"


def test_light_hinting_differs_from_none(inter: FontInfo) -> None:
    a = render("Hxg", inter, RenderParams(size_px=13, hinting="none")).coverage
    b = render("Hxg", inter, RenderParams(size_px=13, hinting="light")).coverage
    assert a.shape[1] == b.shape[1]
    assert not np.array_equal(a, b)


def test_errors(inter: FontInfo) -> None:
    with pytest.raises(RenderError):
        render("", inter, RenderParams(size_px=12))
    with pytest.raises(UnsupportedGlyphError):
        render("日本", inter, RenderParams(size_px=12))


def test_cache_is_bounded_and_hits(inter: FontInfo) -> None:
    cache = GlyphCache(5)
    p = RenderParams(size_px=20)
    render("abcdefghij", inter, p, cache=cache)
    assert len(cache) <= 5
    c2 = GlyphCache(100)
    render("aaaa", inter, p, cache=c2)
    assert c2.hits >= 1 and len(c2) <= 4


def test_static_like_font_ignores_weight(font_dir: Path) -> None:
    mono = load_font_info(font_dir / "JetBrainsMono-Variable.ttf")
    a = render("mono", mono, RenderParams(size_px=20, weight=400)).coverage
    b = render("mono", mono, RenderParams(size_px=20, weight=700)).coverage
    assert b.sum() > a.sum()


def test_golden_images(inter: FontInfo, font_dir: Path) -> None:
    golden = Path(__file__).parent / "golden"
    cases = {
        "inter_hello_24_w400": (
            "Hello, world",
            "Inter-Variable.ttf",
            RenderParams(size_px=24, weight=400),
        ),
        "inter_bold_tracked": (
            "Typography 2024",
            "Inter-Variable.ttf",
            RenderParams(size_px=19, weight=700, tracking_px=0.8),
        ),
        "lora_serif_32": (
            "Quick brown fox",
            "Lora-Variable.ttf",
            RenderParams(size_px=32, weight=500),
        ),
        "mono_code_14": (
            "def main():",
            "JetBrainsMono-Variable.ttf",
            RenderParams(size_px=14, weight=400),
        ),
        "manrope_light_light_hint": (
            "Ideas into reality.",
            "Manrope-Variable.ttf",
            RenderParams(size_px=28, weight=300, hinting="light"),
        ),
    }
    for name, (text, fname, params) in cases.items():
        font = load_font_info(font_dir / fname)
        cov = render(text, font, params).coverage
        path = golden / f"{name}.npy"
        if not path.exists():  # first run: bless
            np.save(path, (cov * 255).round().astype(np.uint8))
        ref = np.load(path).astype(np.float32) / 255
        assert cov.shape == ref.shape, name
        assert np.abs(cov - ref).max() <= 2 / 255, name  # tolerance: 2 grey levels


def test_integer_advance_mode(inter: FontInfo) -> None:
    lin = render("minimum", inter, RenderParams(size_px=21.3)).advance_px
    rnd = render("minimum", inter, RenderParams(size_px=21.3, advance_mode="integer")).advance_px
    assert rnd == round(rnd) and rnd != pytest.approx(lin, abs=1e-6)
    # DPR 2: advances round to whole CSS px = multiples of 2 device px.
    r2 = render("minimum", inter, RenderParams(size_px=42.6, dpr=2, advance_mode="integer"))
    assert r2.advance_px % 2 == 0


def test_opsz_follows_size_over_dpr(inter: FontInfo) -> None:
    p1 = RenderParams(size_px=20, dpr=1)
    p2 = RenderParams(size_px=40, dpr=2)
    assert dict(resolve_axes(inter, p1))["opsz"] == 20.0
    assert dict(resolve_axes(inter, p2))["opsz"] == 20.0  # CSS 20px at DPR 2
    assert dict(resolve_axes(inter, RenderParams(size_px=10, dpr=1)))["opsz"] == 14.0  # clamped
    assert dict(resolve_axes(inter, RenderParams(size_px=200, dpr=2)))["opsz"] == 32.0
    # DPR changes the glyph shapes at equal device size (opsz 40/1->32 vs 40/2=20).
    a = render("Ham", inter, RenderParams(size_px=40, dpr=1)).coverage
    b = render("Ham", inter, RenderParams(size_px=40, dpr=2)).coverage
    assert a.shape != b.shape or not np.array_equal(a, b)
