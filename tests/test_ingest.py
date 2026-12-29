from pathlib import Path

import cv2
import numpy as np
import pytest

from typetrace.config import default_config
from typetrace.errors import ColorEstimationError, ImageLoadError
from typetrace.ingest import (
    coverage_map,
    crop_bbox,
    deskew,
    estimate_colors,
    estimate_skew_deg,
    load_image,
    preprocess,
)
from typetrace.models import BBox


def _synthetic(bg: tuple[int, int, int], fg: tuple[int, int, int], h: int = 40, w: int = 120):
    """Coloured image with a hard bar, an anti-aliased ramp bar, and known coverage."""
    cov = np.zeros((h, w), np.float32)
    cov[10:30, 20:40] = 1.0
    cov[10:30, 60:80] = 0.5
    img = np.asarray(bg, np.float32) + cov[..., None] * (
        np.asarray(fg, np.float32) - np.asarray(bg, np.float32)
    )
    return np.round(img).astype(np.uint8), cov


@pytest.mark.parametrize(
    ("bg", "fg"),
    [
        ((255, 255, 255), (0, 0, 0)),
        ((20, 30, 40), (240, 220, 60)),
        ((200, 40, 40), (250, 250, 250)),
    ],
)
def test_colours_and_coverage_on_coloured_backgrounds(bg, fg) -> None:  # type: ignore[no-untyped-def]
    img, cov = _synthetic(bg, fg)
    # The half-coverage bar is a third cluster; use only the hard-edged part for k-means.
    est_bg, est_fg = estimate_colors(img[:, :50])
    assert np.allclose(est_bg, bg, atol=2) and np.allclose(est_fg, fg, atol=2)
    got = coverage_map(img, est_bg, est_fg)
    assert got.dtype == np.float32 and got.shape == cov.shape
    assert got.min() >= 0.0 and got.max() <= 1.0
    assert np.abs(got - cov).max() < 0.02


def test_light_text_on_dark_gives_ink_as_one() -> None:
    img, _ = _synthetic((10, 10, 10), (245, 245, 245))
    bg, fg = estimate_colors(img[:, :50])
    assert bg[0] < fg[0]
    assert coverage_map(img, bg, fg)[20, 30] > 0.98


def test_flat_image_raises() -> None:
    with pytest.raises(ColorEstimationError):
        estimate_colors(np.full((20, 20, 3), 128, np.uint8))


def test_estimate_colors_is_deterministic() -> None:
    img, _ = _synthetic((255, 255, 255), (30, 60, 90))
    assert estimate_colors(img) == estimate_colors(img)


@pytest.mark.parametrize("ext", ["png", "jpg", "webp"])
def test_load_formats(tmp_path: Path, ext: str) -> None:
    img, _ = _synthetic((255, 255, 255), (0, 0, 0))
    p = tmp_path / f"a.{ext}"
    assert cv2.imwrite(str(p), img[..., ::-1])
    out = load_image(p)
    assert out.shape == img.shape and out.dtype == np.uint8
    assert np.abs(out.astype(int) - img.astype(int)).mean() < 6  # lossy formats


def test_load_alpha_composites_on_white(tmp_path: Path) -> None:
    rgba = np.zeros((4, 4, 4), np.uint8)  # fully transparent black
    p = tmp_path / "t.png"
    cv2.imwrite(str(p), rgba)
    assert (load_image(p) == 255).all()


def test_load_errors(tmp_path: Path) -> None:
    with pytest.raises(ImageLoadError):
        load_image(tmp_path / "missing.png")
    bad = tmp_path / "bad.png"
    bad.write_bytes(b"not an image")
    with pytest.raises(ImageLoadError):
        load_image(bad)


def test_crop_bbox() -> None:
    img = np.zeros((50, 80, 3), np.uint8)
    crop, box = crop_bbox(img, BBox(x0=-5, y0=10, x1=200, y1=30))
    assert crop.shape == (20, 80, 3) and (box.x0, box.x1) == (0, 80)
    with pytest.raises(ImageLoadError):
        crop_bbox(img, BBox(x0=60, y0=0, x1=60, y1=10))
    assert crop_bbox(img, None)[1] == BBox(x0=0, y0=0, x1=80, y1=50)


def _lines(angle: float) -> np.ndarray:
    """Three horizontal text-like bars of ink, rotated by ``angle`` degrees."""
    cov = np.zeros((90, 300), np.float32)
    for y in (20, 45, 70):
        cov[y : y + 6, 10:290] = 1.0
    m = cv2.getRotationMatrix2D(
        (150, 45), angle, 1.0
    )  # +angle: counter-clockwise, text rises to the right
    return cv2.warpAffine(cov, m, (300, 90), flags=cv2.INTER_LINEAR)


@pytest.mark.parametrize("angle", [-2.0, 1.0, 2.5])
def test_skew_estimate_and_deskew_roundtrip(angle: float) -> None:
    cov = _lines(angle)
    est = estimate_skew_deg(cov)
    assert est == pytest.approx(angle, abs=0.35)
    assert abs(estimate_skew_deg(deskew(cov, est))) <= 0.35


def test_preprocess_deskews_only_above_threshold() -> None:
    def to_img(cov: np.ndarray) -> np.ndarray:
        return np.repeat(np.round(255 * (1 - cov))[..., None], 3, axis=2).astype(np.uint8)

    big = preprocess(to_img(_lines(2.0)))
    assert big.deskewed and abs(big.skew_deg - 2.0) < 0.4
    small = preprocess(to_img(_lines(0.2)))
    assert not small.deskewed
    assert small.coverage.dtype == np.float32
    assert small.bg[0] > small.fg[0]  # dark ink on light paper


def test_no_resampling_without_skew() -> None:
    cov = _lines(0.0)
    img = np.repeat(np.round(255 * (1 - cov))[..., None], 3, axis=2).astype(np.uint8)
    pre = preprocess(img)
    assert not pre.deskewed and pre.coverage.shape == cov.shape
    assert np.abs(pre.coverage - cov).max() < 0.02


def _text_image(font_dir: Path, text: str, size: float, font: str = "Inter-Variable.ttf"):  # type: ignore[no-untyped-def]
    from typetrace.fonts import load_font_info
    from typetrace.models import RenderParams
    from typetrace.render import render

    cov = render(text, load_font_info(font_dir / font), RenderParams(size_px=size)).coverage
    cov = np.pad(cov, 24)
    return cov, np.repeat(np.round(255 * (1 - cov))[..., None], 3, axis=2).astype(np.uint8)


_LEVEL_LINES = [
    ("Sign in", 20, "Inter-Variable.ttf"),
    ("Subscribe", 16, "Roboto-Variable.ttf"),
    ("Pricing and plans", 28, "Lora-Variable.ttf"),
    ("Get started today", 14, "Manrope-Variable.ttf"),
    ("zzxvw", 40, "Inter-Variable.ttf"),
    ("Ideas into products", 18, "JetBrainsMono-Variable.ttf"),
    ("12:45", 24, "Inter-Variable.ttf"),
    ("Ok", 12, "Roboto-Variable.ttf"),
]


@pytest.mark.parametrize(("text", "size", "font"), _LEVEL_LINES)
def test_level_lines_are_never_rotated(font_dir: Path, text: str, size: float, font: str) -> None:
    """Regression (M7.0): the legacy estimator rotated ~25% of level lines; confident/off never."""
    cov, img = _text_image(font_dir, text, size, font)
    for mode in ("confident", "off"):
        cfg = default_config().ingest.model_copy(update={"deskew_mode": mode})
        pre = preprocess(img, None, cfg)
        assert not pre.deskewed, (mode, text, pre.skew_deg, pre.skew_gain)
        assert pre.coverage.shape == cov.shape


@pytest.mark.parametrize("angle", [-4.0, -2.0, 2.0, 3.0, 5.0])
def test_genuinely_tilted_line_is_still_deskewed(font_dir: Path, angle: float) -> None:
    """A confidently tilted line (2-5 deg, three stacked lines of real text) is levelled."""
    _, one = _text_image(font_dir, "Pricing and plans for teams", 26)
    img = np.concatenate([one, one, one], axis=0)
    h, w = img.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    tilted = cv2.warpAffine(img, m, (w, h), flags=cv2.INTER_LINEAR, borderValue=(255, 255, 255))
    pre = preprocess(tilted)  # default config: confident
    assert pre.deskewed and pre.skew_deg == pytest.approx(angle, abs=0.5)
    assert pre.skew_gain >= default_config().ingest.deskew_min_gain
    off = preprocess(
        tilted, None, default_config().ingest.model_copy(update={"deskew_mode": "off"})
    )
    assert not off.deskewed


def test_deskew_threshold_and_gain_are_honoured(font_dir: Path) -> None:
    _, one = _text_image(font_dir, "Pricing and plans for teams", 26)
    img = np.concatenate([one, one, one], axis=0)
    h, w = img.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), 2.0, 1.0)
    tilted = cv2.warpAffine(img, m, (w, h), flags=cv2.INTER_LINEAR, borderValue=(255, 255, 255))
    base = default_config().ingest
    assert preprocess(tilted, None, base).deskewed
    assert not preprocess(
        tilted, None, base.model_copy(update={"deskew_threshold_deg": 3.0})
    ).deskewed
    assert not preprocess(tilted, None, base.model_copy(update={"deskew_min_gain": 50.0})).deskewed
    assert preprocess(tilted, None, base.model_copy(update={"deskew_mode": "legacy"})).deskewed
