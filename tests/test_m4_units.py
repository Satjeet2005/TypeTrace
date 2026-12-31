"""Unit tests of the M4 modules: objective, seeds, search, window, fusion, verdict, CSS."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from typetrace.config import default_config
from typetrace.fit.objective import evaluate, make_observation
from typetrace.fit.search import Evaluator, Point, get_font, screen_font
from typetrace.fit.seed import (
    observed_facts,
    render_centroids,
    size_seed,
    slant_deg,
    tracking_correction,
)
from typetrace.fit.shortlist import adaptive_k
from typetrace.fit.variants import text_variants
from typetrace.fit.window import choose_window, choose_windows
from typetrace.models import RenderParams
from typetrace.output.css import css_for, snap_weight
from typetrace.render import render
from typetrace.text import measure_line
from typetrace.verdict import FusionInput, Ranked, bucket, decide, fused_scores

CFG = default_config()


def _obs(font_path: Path, text: str, params: RenderParams):  # type: ignore[no-untyped-def]
    font = get_font(str(font_path))
    cov = np.zeros((90, 700), np.float32)
    r = render(text, font, params, CFG)
    h, w = r.coverage.shape
    cov[10 : 10 + h, 10 : 10 + w] = r.coverage[:80, :680]
    m = measure_line(cov, text, CFG)
    return (
        font,
        cov,
        m,
        observed_facts(cov, text, m, CFG),
        make_observation(cov, m.baseline_px, CFG),
    )


def test_objective_prefers_true_parameters(font_dir: Path) -> None:
    true = RenderParams(size_px=32.0, weight=500, tracking_px=1.0)
    font, _, _, _, obs = _obs(font_dir / "Inter-Variable.ttf", "Hamburg", true)
    d_true = evaluate(obs, font, "Hamburg", true, CFG).terms.d
    wrong = true.model_copy(update={"size_px": 36.0})
    d_wrong = evaluate(obs, font, "Hamburg", wrong, CFG).terms.d
    assert d_true < 0.1 < d_wrong


def test_glyph_mode_scores_true_parameters_lower(font_dir: Path) -> None:
    cfg = CFG.model_copy(
        update={"objective": CFG.objective.model_copy(update={"glyph_mode": True})}
    )
    true = RenderParams(size_px=30.0, weight=400, tracking_px=0.5)
    font, _, _, _, obs = _obs(font_dir / "Inter-Variable.ttf", "Reports", true)
    d_true = evaluate(obs, font, "Reports", true, cfg).terms.d
    d_bad = evaluate(obs, font, "Reports", true.model_copy(update={"weight": 800}), cfg).terms.d
    assert d_true < d_bad


def test_size_seed_close_to_truth(font_dir: Path) -> None:
    true = RenderParams(size_px=40.0, weight=400)
    font, _, _, facts, _ = _obs(font_dir / "Roboto-Variable.ttf", "Notifications", true)
    seed, _ = size_seed(font, "Notifications", facts, 400, 1.0, CFG)
    assert abs(seed.size_px - 40.0) / 40.0 < 0.04
    assert seed.stroke_ratio is None or seed.stroke_ratio > 0


def test_size_seed_falls_back_to_line_when_glyph_matches_are_wrong(font_dir: Path) -> None:
    import dataclasses

    true = RenderParams(size_px=40.0, weight=400)
    font, _, _, facts, _ = _obs(font_dir / "Roboto-Variable.ttf", "Notifications", true)
    # Corrupt the per-glyph heights (as a wrong component match would): scattered and too small.
    bad = tuple((i, ch, h * (0.2 + 0.15 * (k % 5))) for k, (i, ch, h) in enumerate(facts.glyphs))
    seed, _ = size_seed(
        font, "Notifications", dataclasses.replace(facts, glyphs=bad), 400, 1.0, CFG
    )
    assert seed.method == "line_fallback"
    assert abs(seed.size_px - 40.0) / 40.0 < 0.06


def test_screen_finds_true_size(font_dir: Path) -> None:
    true = RenderParams(size_px=34.0, weight=400, tracking_px=0.8)
    path = font_dir / "Manrope-Variable.ttf"
    _font, _, _, facts, obs = _obs(path, "Settings", true)
    ff = screen_font(str(path), "Settings", obs, facts, 1.0, CFG)
    assert ff.points and abs(ff.points[0].size_px - 34.0) / 34.0 < 0.04


def test_centroid_tracking_correction_recovers_tracking(font_dir: Path) -> None:
    path = font_dir / "Inter-Variable.ttf"
    true = RenderParams(size_px=36.0, weight=400, tracking_px=3.0)
    font, _, _, facts, _ = _obs(path, "Hamburg", true)
    r0 = render("Hamburg", font, true.model_copy(update={"tracking_px": 0.0}), CFG)
    corr, n = tracking_correction(facts.centroids, render_centroids(r0))
    assert n >= 3 and abs(corr - 3.0) < 0.35


def test_evaluator_extra_windows_average(font_dir: Path) -> None:
    path = font_dir / "Inter-Variable.ttf"
    true = RenderParams(size_px=30.0, weight=400)
    font, _, _, facts, obs = _obs(path, "Hello", true)
    from typetrace.fit.search import Window

    ev = Evaluator(font, "Hello", obs, CFG, facts=facts, extra=[Window("Hello", obs, facts)])
    p = Point(str(path), 30.0, 0.0, 400.0, "none", "linear", 1.0, 3.0)
    one = Evaluator(font, "Hello", obs, CFG, facts=facts)(p, "t")
    two = ev(p, "t")
    assert abs(one.d - two.d) < 1e-9


def _line(words: list[str], gap: int = 14, wlen: int = 30) -> np.ndarray:  # type: ignore[type-arg]
    """Synthetic coverage with blocks as words and narrow letter gaps inside them."""
    cols: list[np.ndarray] = []  # type: ignore[type-arg]
    for wi, w in enumerate(words):
        for _ in w:
            cols.append(np.ones((20, 8), np.float32))
            cols.append(np.zeros((20, 3), np.float32))
        if wi < len(words) - 1:
            cols.append(np.zeros((20, gap), np.float32))
        _ = wlen
    return np.concatenate(cols, axis=1)


def test_choose_window_cuts_at_word_gap() -> None:
    words = ["Month", "invite", "email", "fjord", "ship", "secure"]
    cov = _line(words)
    win = choose_window(cov, " ".join(words), CFG)
    assert win is not None
    text, wcov = win
    assert text == "Month invite" and 0 < wcov.shape[1] < cov.shape[1]
    wins = choose_windows(cov, " ".join(words), CFG, 3)
    assert wins is not None and len(wins) >= 2 and wins[0][0].startswith("Month")


def test_choose_window_refuses_when_gaps_are_ambiguous() -> None:
    words = ["aa", "bb", "cc", "dd", "ee", "ff", "gg", "hh"]
    cov = _line(words, gap=0)  # word gaps no wider than letter gaps
    assert choose_window(cov, " ".join(words), CFG) is None


def test_slant_deg_sign_and_magnitude() -> None:
    up = np.zeros((60, 60), np.float32)
    up[8:52, 28:32] = 1.0
    assert abs(slant_deg(up) or 0.0) < 1.5
    import cv2

    shear = np.array([[1.0, 0.2, -0.2 * 30], [0.0, 1.0, 0.0]], np.float32)
    lean = cv2.warpAffine(up, shear, (60, 60), flags=cv2.INTER_LINEAR)
    sl = slant_deg(lean)
    assert sl is not None and abs(abs(sl) - 11.3) < 2.5
    sr = slant_deg(cv2.warpAffine(up, np.array([[1, -0.2, 6], [0, 1, 0]], np.float32), (60, 60)))
    assert sr is not None and sl * sr < 0  # opposite lean, opposite sign


def test_adaptive_k_rules() -> None:
    assert adaptive_k(2, 40.0, 2.0, CFG) == CFG.shortlist.k_wide
    assert adaptive_k(10, 12.0, 2.0, CFG) == CFG.shortlist.k_wide
    assert adaptive_k(10, 30.0, 1.0, CFG) == CFG.shortlist.k_wide
    assert adaptive_k(10, 30.0, 2.0, CFG) == CFG.shortlist.k_default


def test_text_variants_zz() -> None:
    v = text_variants("zz", None, CFG)
    assert v[0] == "zz" and "ZZ" in v


def test_fusion_never_changes_order_for_huge_alpha() -> None:
    cfg = CFG.model_copy(
        update={"fusion": CFG.fusion.model_copy(update={"alpha": (100.0, 100.0, 100.0, 100.0)})}
    )
    items = [FusionInput("a", 0.9, 0.80), FusionInput("b", 0.1, 0.60), FusionInput("c", 0.0, None)]
    s = fused_scores(items, 0.80, 0.5, 5, cfg)
    assert int(np.argmin(s)) == 0
    assert bucket(2, CFG) == 0 and bucket(5, CFG) == 1 and bucket(10, CFG) == 2
    assert bucket(40, CFG) == 3


def test_verdict_labels() -> None:
    vc = CFG.verdict
    best = Ranked("p", "a", "a", vc.match_max_d / 2)
    assert decide([best], False, CFG).label == "match"
    # a different design within the epsilon: the data cannot choose, so approximate (not a set)
    rival = Ranked("q", "b", "b", best.d + vc.equivalent_delta / 2)
    assert decide([best, rival], False, CFG).label == "approximate"
    # equivalent_set only for identical-outline groups (several member families)
    group = Ranked("p", "a", "a", best.d, members=3)
    assert decide([group], False, CFG).label == "equivalent_set"
    assert decide([group, rival], False, CFG).label == "approximate"
    assert decide([Ranked("p", "a", "a", vc.match_max_d + 0.01)], False, CFG).label == "approximate"
    # unknown needs a low retrieval similarity (or an absurd D): a large D alone is a failed fit
    far = Ranked("p", "a", "a", 1.5)
    assert decide([far], False, CFG, top_sim=0.9).label == "approximate"
    assert decide([far], False, CFG, top_sim=0.45).label == "unknown"
    assert (
        decide([Ranked("p", "a", "a", vc.unknown_max_score + 0.1)], False, CFG).label == "unknown"
    )
    assert decide([best], True, CFG).label == "approximate"
    assert decide([group], True, CFG).label == "approximate"


@given(
    size=st.floats(6, 400),
    tr_em=st.floats(-0.08, 0.2),
    dpr=st.sampled_from([1.0, 1.5, 2.0, 3.0]),
)
def test_css_units_round_trip(size: float, tr_em: float, dpr: float) -> None:
    css = css_for("Inter", size, tr_em * size, 400.0, True, dpr)
    assert css.font_size_px == pytest.approx(size / dpr, abs=0.006)
    assert css.letter_spacing_em == pytest.approx(tr_em, abs=0.0006)


@given(w=st.floats(1, 1000))
def test_snap_weight_is_a_multiple_of_100(w: float) -> None:
    assert snap_weight(w, False) % 100 == 0 and 100 <= snap_weight(w, False) <= 900


def test_engine_map_stops_between_candidates_when_cancelled() -> None:
    from typetrace.errors import CancelledError
    from typetrace.pipeline import Engine

    eng = Engine.__new__(Engine)
    eng._pool = None
    seen: list[int] = []
    eng._cancel = lambda: len(seen) >= 2
    with pytest.raises(CancelledError):
        eng._map(lambda j: seen.append(j[0]), [(i,) for i in range(10)])  # type: ignore[arg-type]
    assert seen == [0, 1]


def test_decide_near_duplicate_rivals_make_an_equivalent_set() -> None:
    """M7.3: a rival that is a near-duplicate of the best design is not a rival design."""
    best = Ranked("a.ttf", "a", "a", 0.05)
    twin = Ranked("b.ttf", "b", "b", 0.06)
    other = Ranked("c.ttf", "c", "c", 0.07)
    nd = {"a": frozenset({"a", "b"}), "b": frozenset({"a", "b"})}
    d = decide([best, twin], False, CFG, None, nd)
    assert d.label == "equivalent_set" and [r.group for r in d.equivalents] == ["b"]
    assert decide([best, twin], False, CFG, None).label == "approximate"  # no near-duplicate sets
    d2 = decide([best, twin, other], False, CFG, None, nd)
    assert d2.label == "approximate" and [r.group for r in d2.rivals] == ["c"]


def test_display_choice_prefers_the_latin_primary_family() -> None:
    from typetrace.verdict import display_choice

    opts = [
        ("IBM Plex Sans Arabic", 0.05, "ibmplexsansarabic"),
        ("IBM Plex Sans", 0.06, "ibmplexsans"),
    ]
    assert display_choice(opts) == 1  # no script word beats a lower D
    assert display_choice([("Foo", 0.2, "foo"), ("Bar", 0.1, "bar")]) == 1  # else lowest D
    assert display_choice([("A", 0.1, "b"), ("A", 0.1, "a")]) == 1  # else slug
