"""Stage 1: image -> coverage map. No upscaling, sharpening or denoising.

Images are ``(H, W, 3) uint8`` RGB. Coverage maps are ``(H, W) float32`` in [0, 1] where 1 is
the foreground colour. Coordinates are image pixels, origin top-left.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from numpy.typing import NDArray

from typetrace.config import IngestConfig, default_config
from typetrace.errors import ColorEstimationError, ImageLoadError
from typetrace.models import BBox

RGB = NDArray[np.uint8]
Cov = NDArray[np.float32]

_KMEANS_SEED = 12345


@dataclass(frozen=True)
class Preprocessed:
    """Result of :func:`preprocess`. Colours are float RGB triples in [0, 255]."""

    coverage: Cov
    bg: tuple[float, float, float]
    fg: tuple[float, float, float]
    skew_deg: float
    deskewed: bool
    bbox_px: BBox
    skew_gain: float = 0.0


def load_image(path: str | Path) -> RGB:
    """Load PNG/JPEG/WebP as ``(H, W, 3) uint8`` RGB; alpha is composited over white."""
    p = Path(path)
    try:
        raw = np.fromfile(p, dtype=np.uint8)
    except OSError as exc:
        raise ImageLoadError(f"cannot read {p}: {exc}") from exc
    img = cv2.imdecode(raw, cv2.IMREAD_UNCHANGED)
    if img is None:
        raise ImageLoadError(f"cannot decode {p} (PNG/JPEG/WebP expected)")
    if img.dtype != np.uint8:
        img = (img.astype(np.float32) / (256.0 if img.dtype == np.uint16 else 1.0)).astype(np.uint8)
    if img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2RGB)
    elif img.shape[2] == 4:
        a = img[..., 3:4].astype(np.float32) / 255.0
        rgb = img[..., :3][..., ::-1].astype(np.float32)
        img = np.round(rgb * a + 255.0 * (1 - a)).astype(np.uint8)
    else:
        img = np.ascontiguousarray(img[..., ::-1])
    return np.ascontiguousarray(img)


def crop_bbox(img: RGB, bbox: BBox | None) -> tuple[RGB, BBox]:
    """Crop to ``bbox`` (clipped to the image). ``None`` keeps the full image."""
    h, w = img.shape[:2]
    if bbox is None:
        return img, BBox(x0=0, y0=0, x1=w, y1=h)
    x0, y0 = max(bbox.x0, 0), max(bbox.y0, 0)
    x1, y1 = min(bbox.x1, w), min(bbox.y1, h)
    if x1 <= x0 or y1 <= y0:
        raise ImageLoadError(f"bbox {bbox} is empty after clipping to {w}x{h}")
    return np.ascontiguousarray(img[y0:y1, x0:x1]), BBox(x0=x0, y0=y0, x1=x1, y1=y1)


def estimate_colors(
    img: RGB,
) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
    """2-cluster k-means (seeded) -> ``(bg, fg)``.

    Background is the cluster that owns most border pixels (text boxes are mostly padded);
    ties fall back to the larger cluster. Raises :class:`ColorEstimationError` when the two
    centres are closer than 8 grey levels (flat image, no text).
    """
    pix = img.reshape(-1, 3).astype(np.float32)
    if pix.shape[0] < 4:
        raise ColorEstimationError("image too small for colour clustering")
    cv2.setRNGSeed(_KMEANS_SEED)
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 50, 0.1)
    _, labels, centers = cv2.kmeans(pix, 2, None, crit, 5, cv2.KMEANS_PP_CENTERS)
    if float(np.linalg.norm(centers[0] - centers[1])) < 8.0:
        raise ColorEstimationError("foreground and background are indistinguishable")
    lab = labels.reshape(img.shape[:2]).astype(np.int64)
    border = np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])
    counts = np.bincount(border, minlength=2)
    bg_idx = int(counts.argmax())
    if counts[0] == counts[1]:
        bg_idx = int(np.bincount(lab.ravel(), minlength=2).argmax())
    bg, fg = centers[bg_idx], centers[1 - bg_idx]
    return (float(bg[0]), float(bg[1]), float(bg[2])), (float(fg[0]), float(fg[1]), float(fg[2]))


def extend_fg(
    img: RGB,
    bg: tuple[float, float, float],
    fg: tuple[float, float, float],
    q: float,
    cap: float,
) -> tuple[float, float, float]:
    """W2: move the foreground endpoint to the extreme ink of the crop (never towards the bg).

    Pixels are projected on the bg->fg axis (t = 0 at bg, 1 at ``fg``). The endpoint becomes
    ``bg + (fg - bg) * min(t_q, cap)`` where ``t_q`` is the ``1 - q`` quantile of t among pixels
    with t > 0.5; unchanged when ``t_q <= 1``. The k-means centre of the ink cluster is pulled
    towards the background by anti-aliased edge pixels, which inflates coverage (and weight).
    """
    b = np.asarray(bg, np.float32)
    axis = np.asarray(fg, np.float32) - b
    t = ((img.reshape(-1, 3).astype(np.float32) - b) @ axis) / float(axis @ axis)
    ink = t[t > 0.5]
    if ink.size == 0:
        return fg
    tq = float(np.quantile(ink, 1.0 - q))
    if tq <= 1.0:
        return fg
    k = min(tq, cap)
    e = b + axis * k
    return (float(e[0]), float(e[1]), float(e[2]))


def coverage_map(img: RGB, bg: tuple[float, float, float], fg: tuple[float, float, float]) -> Cov:
    """``(pixel - bg) / (fg - bg)`` projected on the fg-bg axis, clipped to [0, 1] (float32)."""
    b = np.asarray(bg, np.float32)
    axis = np.asarray(fg, np.float32) - b
    t = ((img.astype(np.float32) - b) @ axis) / float(axis @ axis)
    return np.asarray(np.clip(t, 0.0, 1.0), dtype=np.float32)


def estimate_skew(cov: Cov, max_deg: float = 5.0, step: float = 0.1) -> tuple[float, float]:
    """Skew angle and its confidence ``(angle_deg, gain)``.

    The angle (positive = text rises to the right) maximises row-profile sharpness (sum of squared
    row ink counts) over shears in ``[-max_deg, max_deg]``. ``gain = best / level - 1`` is the
    relative sharpness gained over the unrotated image: 0 means the best angle is no sharper than
    level text (so the estimate is noise), large values mean the whole line tilts. Ink-free input
    returns ``(0.0, 0.0)``.
    """
    if cov.max() <= 0 or cov.shape[1] < 16:
        return 0.0, 0.0
    _h, w = cov.shape
    pad = int(np.ceil(w * np.tan(np.radians(max_deg)))) + 2
    padded = np.pad(cov, ((pad, pad), (0, 0)))
    ys, xs = np.nonzero(padded > 0.2)
    if ys.size == 0:
        return 0.0, 0.0
    cx = w / 2.0
    best, best_a, level = -1.0, 0.0, 0.0
    for a in np.arange(-max_deg, max_deg + step / 2, step):
        # Rotating the ink by +a about the centre; text rising to the right (a>0 skew) is
        # levelled by shearing y' = y + (x - cx) * tan(a).
        yy = np.round(ys + (xs - cx) * np.tan(np.radians(a))).astype(int)
        prof = np.bincount(yy - yy.min())
        score = float((prof.astype(np.float64) ** 2).sum())
        if abs(a) < step / 2:
            level = score
        if score > best + 1e-9:
            best, best_a = score, float(a)
    return best_a, (best / level - 1.0) if level > 0 else 0.0


def estimate_skew_deg(cov: Cov, max_deg: float = 5.0, step: float = 0.1) -> float:
    """Skew angle in degrees (see :func:`estimate_skew`)."""
    return estimate_skew(cov, max_deg, step)[0]


def deskew(cov: Cov, angle_deg: float) -> Cov:
    """Rotate by ``angle_deg`` about the centre (pure rotation, linear interpolation)."""
    h, w = cov.shape
    m = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), -angle_deg, 1.0)
    out = cv2.warpAffine(cov, m, (w, h), flags=cv2.INTER_LINEAR, borderValue=0.0)
    return np.asarray(out, dtype=np.float32)


def preprocess(
    img: RGB,
    bbox: BBox | None = None,
    ingest: IngestConfig | None = None,
) -> Preprocessed:
    """Crop -> colours -> coverage -> optional deskew, per ``ingest.deskew_mode``.

    * ``off``: never rotate (UI screenshots are axis-aligned).
    * ``confident`` (default): rotate only if ``|angle| > deskew_threshold_deg`` AND the sharpness
      gain of that angle over level text reaches ``deskew_min_gain``.
    * ``legacy``: v0.1 behaviour, rotate whenever ``|angle| > deskew_threshold_deg``.
    """
    cfg = ingest or default_config().ingest
    crop, box = crop_bbox(img, bbox)
    bg, fg = estimate_colors(crop)
    if cfg.fg_mode == "extreme":
        fg = extend_fg(crop, bg, fg, cfg.fg_extreme_q, cfg.fg_extreme_max)
    cov = coverage_map(crop, bg, fg)
    if cfg.deskew_mode == "off":
        return Preprocessed(cov, bg, fg, 0.0, False, box)
    angle, gain = estimate_skew(cov, cfg.skew_max_deg, cfg.skew_step_deg)
    do = abs(angle) > cfg.deskew_threshold_deg
    if cfg.deskew_mode == "confident":
        do = do and gain >= cfg.deskew_min_gain
    if do:
        cov = deskew(cov, angle)
    return Preprocessed(cov, bg, fg, angle, do, box, gain)
