from pathlib import Path

import numpy as np
import pytest
from fontTools.pens.boundsPen import BoundsPen
from fontTools.ttLib import TTFont

from typetrace.errors import MetricsError
from typetrace.fonts import FontInfo, load_font_info
from typetrace.models import RenderParams
from typetrace.render import render
from typetrace.text.metrics import (
    components,
    expected_parts,
    map_components,
    measure_line,
    stroke_width,
)


@pytest.fixture(scope="module")
def inter(font_dir: Path) -> FontInfo:
    return load_font_info(font_dir / "Inter-Variable.ttf")


def _truth(font: FontInfo, size: float, weight: int, glyph: str, idx: int) -> float:
    """Outline extent (px) of ``glyph`` read with fontTools at the instance (independent of
    our renderer). idx 3 = yMax, 1 = yMin."""
    tt = TTFont(font.path)
    gs = tt.getGlyphSet(location={"wght": float(weight), "opsz": min(max(size, 14.0), 32.0)})
    pen = BoundsPen(gs)
    gs[tt.getBestCmap()[ord(glyph)]].draw(pen)
    return pen.bounds[idx] / font.units_per_em * size


@pytest.mark.parametrize(("size", "weight"), [(24, 400), (48, 700), (72, 300), (96, 500)])
def test_x_height_and_baseline_on_known_renders(inter: FontInfo, size: int, weight: int) -> None:
    r = render(
        "view the max way",
        inter,
        RenderParams(size_px=size, weight=weight, tracking_px=size * 0.02),
    )
    m = measure_line(r.coverage, "view the max way")
    assert m.x_height_status == "measured" and m.size_reference == "x_height"
    assert m.x_height_px == pytest.approx(_truth(inter, size, weight, "x", 3), abs=0.5)
    assert m.baseline_px == pytest.approx(r.baseline_px, abs=0.5)
    assert m.cap_height_px is None  # no capitals in the string


def test_cap_height_ascender_descender(inter: FontInfo) -> None:
    text = "Hilly pyx"
    r = render(text, inter, RenderParams(size_px=80, weight=400, tracking_px=2))
    m = measure_line(r.coverage, text)
    assert m.cap_height_px == pytest.approx(_truth(inter, 80, 400, "H", 3), abs=0.8)
    assert m.ascender_px == pytest.approx(_truth(inter, 80, 400, "l", 3), abs=0.8)
    assert m.descender_px == pytest.approx(-_truth(inter, 80, 400, "p", 1), abs=0.8)
    assert m.ink_width_px == pytest.approx(m.ink_x1_px - m.ink_x0_px)
    assert m.stroke_width_px > 1.0


def test_unmeasurable_falls_back_to_cap_height(inter: FontInfo) -> None:
    r = render("HELLO 2024", inter, RenderParams(size_px=60, weight=500, tracking_px=2))
    m = measure_line(r.coverage, "HELLO 2024")
    assert m.x_height_px is None and m.x_height_status == "unmeasurable"
    assert "no lowercase" in m.x_height_note
    assert m.size_reference == "cap_height"
    assert m.cap_height_px == pytest.approx(_truth(inter, 60, 500, "H", 3), abs=0.8)


def test_round_letters_only_is_unmeasurable_not_guessed(inter: FontInfo) -> None:
    r = render("ocean", inter, RenderParams(size_px=60, weight=400, tracking_px=2))
    m = measure_line(r.coverage, "ocean")
    assert m.x_height_px is None and "round" in m.x_height_note
    assert m.size_reference == "none"


def test_no_text_means_unmeasurable_but_ink_metrics_exist(inter: FontInfo) -> None:
    r = render("vex", inter, RenderParams(size_px=50))
    m = measure_line(r.coverage, None)
    assert m.x_height_status == "unmeasurable" and m.x_height_note == "no text"
    assert m.ink_width_px > 20 and m.stroke_width_px > 0


def test_no_ink_raises() -> None:
    with pytest.raises(MetricsError):
        measure_line(np.zeros((20, 40), np.float32), "x")


def test_expected_parts_and_mapping(inter: FontInfo) -> None:
    assert (expected_parts("i"), expected_parts("a"), expected_parts("%")) == (2, 1, 3)
    r = render("vix", inter, RenderParams(size_px=60, tracking_px=6))
    comps = components(r.coverage, 0.3)
    mp, cost = map_components("vix", comps)
    assert cost == 0 and [c for c, _ in mp] == list("vix")
    assert [len(cs) for _, cs in mp] == [1, 2, 1]
    # Dot is ordered before the stem.
    assert mp[1][1][0].y0 < mp[1][1][1].y0


def test_touching_letters_are_not_measured(inter: FontInfo) -> None:
    r = render("vx", inter, RenderParams(size_px=60, tracking_px=-18))  # glyphs overlap
    comps = components(r.coverage, 0.3)
    assert len(comps) == 1
    mp, cost = map_components("vx", comps)
    assert cost > 0 and all(cs == [] for _, cs in mp)
    m = measure_line(r.coverage, "vx")
    assert m.x_height_px is None and m.x_height_status == "unmeasurable"


def test_stroke_width_of_known_bar() -> None:
    cov = np.zeros((60, 80), np.float32)
    cov[10:50, 30:37] = 1.0  # 7 px wide stem
    assert stroke_width(cov) == pytest.approx(7.0, abs=1.0)
    assert stroke_width(np.zeros((5, 5), np.float32)) == 0.0


def test_metrics_are_deterministic(inter: FontInfo) -> None:
    r = render("view max", inter, RenderParams(size_px=40))
    assert measure_line(r.coverage, "view max") == measure_line(r.coverage, "view max")
