"""M7.2b knobs: W2 colour endpoint extension and W1 defaults."""

from __future__ import annotations

import numpy as np

from typetrace.config import default_config
from typetrace.ingest.preprocess import estimate_colors, extend_fg


def _thin_text(ink: float = 20.0) -> np.ndarray:  # type: ignore[type-arg]
    img = np.full((24, 60, 3), 255, np.uint8)
    img[6:18, 10:12] = ink  # a thin dark stem: few pure-ink pixels
    img[6:18, 12] = 140  # antialiased edge column
    img[6:18, 9] = 200
    return img


def test_w2_extends_never_shrinks_and_is_capped() -> None:
    img = _thin_text()
    bg, fg = estimate_colors(img)
    e = extend_fg(img, bg, fg, 0.02, 1.5)
    # the extended endpoint is at least as dark as the k-means centre and within the cap
    assert e[0] <= fg[0] + 1e-6
    assert np.linalg.norm(np.subtract(e, bg)) <= 1.5 * np.linalg.norm(np.subtract(fg, bg)) + 1e-6
    # a crop whose ink is already at the centre is unchanged
    flat = np.full((10, 10, 3), 255, np.uint8)
    flat[:, :5] = 0
    b2, f2 = estimate_colors(flat)
    assert extend_fg(flat, b2, f2, 0.02, 1.5) == f2


def test_w2_and_w1_are_off_by_default() -> None:
    cfg = default_config()
    assert cfg.ingest.fg_mode == "kmeans"
    assert cfg.search.weight_search_margin == 0.0
    assert cfg.search.refine_extra == "none"


def test_static_file_weight_comes_from_the_file() -> None:
    """Regression: a static answer reported no weight and CSS `font-weight: 400` for every file."""
    from types import SimpleNamespace

    from typetrace.pipeline import _file_weight

    static = SimpleNamespace(is_variable=False, os2_weight_class=700)
    variable = SimpleNamespace(is_variable=True, os2_weight_class=400)
    assert _file_weight(None, static) == 700.0  # type: ignore[arg-type]
    assert _file_weight(None, variable) is None  # type: ignore[arg-type]
    assert _file_weight(512.0, variable) == 512.0  # type: ignore[arg-type]
