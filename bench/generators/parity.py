"""Renderer-vs-Chromium parity harness (M1 gate).

Metric: *soft coverage IoU* = sum(min(A, B)) / sum(max(A, B)) on two ``(H, W) float32`` coverage
maps after alignment. Alignment = phase correlation on tight crops -> re-render our text with
the sub-pixel offset (θ offsets, exactly what the fitter will do) -> best integer shift in
±2 px. Chromium is always the ground truth (invariant 6).
"""

from __future__ import annotations

import hashlib
import json
import logging
import random
from dataclasses import asdict, dataclass
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
from numpy.typing import NDArray
from skimage.registration import phase_cross_correlation

from bench.generators.chromium_render import ChromiumCrop, ChromiumRenderer
from typetrace.config import Config, default_config
from typetrace.fonts.loader import FontInfo, load_font_info
from typetrace.models import RenderParams
from typetrace.render import GlyphCache, render

log = logging.getLogger(__name__)

Array = NDArray[np.float32]
SIZE_BUCKETS = ((11, 16), (17, 24), (25, 40), (41, 72))
_WORDS = [
    "Home",
    "Settings",
    "Dashboard",
    "Sign",
    "in",
    "Sign",
    "up",
    "Get",
    "started",
    "Learn",
    "more",
    "Pricing",
    "Features",
    "Account",
    "Profile",
    "Notifications",
    "Search",
    "Messages",
    "Download",
    "Upload",
    "Continue",
    "Cancel",
    "Save",
    "changes",
    "Delete",
    "Ideas",
    "into",
    "reality.",
    "Typography",
    "matters",
    "2024",
    "$49.99",
    "100%",
    "(beta)",
    "office",
    "waffle",
    "fluffy",
    "fjord",
    "Quick",
    "brown",
    "fox",
    "jumps",
    "over",
    "the",
    "lazy",
    "dog",
    "Welcome",
    "back,",
    "Alex!",
    "Order",
    "#10482",
    "Total:",
    "$1,250.00",
    "user@example.com",
    "Hamburgefonstiv",
    "Illegal",
    "1l0O",
    "Wwmn",
    "Jumpy",
    "quartz",
    "Xylophone",
]


@dataclass(frozen=True)
class Sample:
    """One parity sample. Sizes are CSS px; device size = ``size_css * dpr``."""

    idx: int
    font: str
    text: str
    size_css: int
    weight: int | None
    tracking_em: float
    dpr: int

    def key(self, chromium_tag: str) -> str:
        return hashlib.sha1(
            (json.dumps(asdict(self), sort_keys=True) + chromium_tag).encode()
        ).hexdigest()[:16]


def size_bucket(size_css: int) -> str:
    for lo, hi in SIZE_BUCKETS:
        if lo <= size_css <= hi:
            return f"{lo}-{hi}"
    return "other"


def weight_bucket(weight: int | None) -> str:
    if weight is None:
        return "n/a"
    return "<300" if weight < 300 else "300-600" if weight <= 600 else ">600"


def _random_text(rng: random.Random) -> str:
    target = rng.randint(1, 40)
    s = ""
    while len(s) < target:
        s += rng.choice(_WORDS) + " "
    return s[:target].strip() or "a"


def make_samples(fonts: list[FontInfo], n: int, seed: int) -> list[Sample]:
    """Deterministic samples, round-robin over ``fonts`` (sorted by file name)."""
    rng = random.Random(seed)
    out: list[Sample] = []
    for i in range(n):
        f = fonts[i % len(fonts)]
        wa = f.axis("wght")
        weight = rng.randint(int(wa.min), int(wa.max)) if wa else None
        out.append(
            Sample(
                idx=i,
                font=f.font_id,
                text=_random_text(rng),
                size_css=rng.randint(11, 72),
                weight=weight,
                tracking_em=round(rng.uniform(-0.05, 0.10), 3),
                dpr=rng.choice([1, 2]),
            )
        )
    return out


def chromium_crop(r: ChromiumRenderer, s: Sample, font: FontInfo, cache_dir: Path) -> ChromiumCrop:
    """Chromium ground truth for ``s`` with an on-disk cache keyed by sample + browser flags."""
    f = cache_dir / f"{s.key('hint-' + r.hinting)}.npz"
    if f.exists():
        z = np.load(f)
        return ChromiumCrop(z["cov"], (int(z["ox"]), int(z["oy"])), r.hinting)
    crop = r.render(font, s.text, s.size_css, s.weight, s.tracking_em * s.size_css, s.dpr)
    cache_dir.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(f, cov=crop.coverage, ox=crop.origin_px[0], oy=crop.origin_px[1])
    return crop


def soft_iou(a: Array, b: Array) -> float:
    """Soft IoU of two same-shape coverage maps."""
    den = float(np.maximum(a, b).sum())
    return float(np.minimum(a, b).sum() / den) if den > 0 else 1.0


def _tight(cov: Array, thr: float = 0.04) -> Array:
    ys, xs = np.nonzero(cov > thr)
    if ys.size == 0:
        return cov
    return np.ascontiguousarray(cov[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1])


def _paste(shape: tuple[int, int], img: Array, dy: int, dx: int) -> Array:
    """Place ``img`` on a zero canvas of ``shape`` at integer offset (dy, dx); clipped."""
    out = np.zeros(shape, np.float32)
    y0, x0 = max(dy, 0), max(dx, 0)
    y1, x1 = min(dy + img.shape[0], shape[0]), min(dx + img.shape[1], shape[1])
    if y1 > y0 and x1 > x0:
        out[y0:y1, x0:x1] = img[y0 - dy : y1 - dy, x0 - dx : x1 - dx]
    return out


def _best_integer_iou(ref: Array, ours: Array, search: int = 2) -> tuple[float, Array, Array]:
    """Best soft IoU over integer shifts of ``ours`` (both top-left aligned + margin)."""
    m = search + 2
    h = max(ref.shape[0], ours.shape[0]) + 2 * m
    w = max(ref.shape[1], ours.shape[1]) + 2 * m
    r = _paste((h, w), ref, m, m)
    best = (-1.0, r, r)
    for dy in range(-search, search + 1):
        for dx in range(-search, search + 1):
            o = _paste((h, w), ours, m + dy, m + dx)
            v = soft_iou(r, o)
            if v > best[0]:
                best = (v, r, o)
    return best


def compare(
    sample: Sample,
    font: FontInfo,
    crop: ChromiumCrop,
    cfg: Config,
    hinting: str,
    cache: GlyphCache,
    advance_mode: str = "linear",
) -> tuple[float, Array, Array]:
    """Aligned soft IoU between Chromium and our renderer. Returns ``(iou, ref, ours)``."""
    size_dev = float(sample.size_css * sample.dpr)

    def ours(ox: float, oy: float) -> Array:
        p = RenderParams(
            size_px=size_dev,
            weight=float(sample.weight) if sample.weight is not None else None,
            tracking_px=sample.tracking_em * size_dev,
            offset_x_px=ox,
            offset_y_px=oy,
            hinting="light" if hinting == "light" else "none",
            dpr=float(sample.dpr),  # opsz = size_px / dpr is derived by the renderer
            advance_mode="integer" if advance_mode == "integer" else "linear",
        )
        return _tight(render(sample.text, font, p, cfg, cache).coverage)

    ref = _tight(crop.coverage)
    o0 = ours(0.0, 0.0)
    m = 4
    h, w = max(ref.shape[0], o0.shape[0]) + 2 * m, max(ref.shape[1], o0.shape[1]) + 2 * m
    r_c, o_c = _paste((h, w), ref, m, m), _paste((h, w), o0, m, m)
    shift, _, _ = phase_cross_correlation(r_c, o_c, upsample_factor=20, normalization=None)
    # Positive shift means: move ours by +shift. Our offsets are bucket-quantised, so a ±1 px
    # guard keeps absurd estimates out.
    dy, dx = (float(np.clip(v, -2, 2)) for v in shift)
    o1 = ours(dx, dy)
    iou, r_f, o_f = _best_integer_iou(ref, o1)
    iou0, r0, o0f = _best_integer_iou(ref, o0)
    return (iou, r_f, o_f) if iou >= iou0 else (iou0, r0, o0f)


def with_render(cfg: Config, **kw: object) -> Config:
    """Copy of ``cfg`` with render-section overrides."""
    return cfg.model_copy(update={"render": cfg.render.model_copy(update=kw)})


def run_config(
    samples: list[Sample],
    fonts: dict[str, FontInfo],
    crops: list[ChromiumCrop],
    cfg: Config,
    hinting: str,
    advance_mode: str = "linear",
) -> pd.DataFrame:
    """IoU for every sample under one renderer configuration."""
    cache = GlyphCache(cfg.render.glyph_cache_size)
    rows = []
    for s, crop in zip(samples, crops, strict=True):
        iou, _, _ = compare(s, fonts[s.font], crop, cfg, hinting, cache, advance_mode)
        rows.append(
            {
                "idx": s.idx,
                "font": fonts[s.font].family,
                "size_bucket": size_bucket(s.size_css),
                "weight_bucket": weight_bucket(s.weight),
                "dpr": s.dpr,
                "hinting": hinting,
                "chromium": crop.hinting,
                "iou": iou,
            }
        )
    return pd.DataFrame(rows)


def summarise(df: pd.DataFrame) -> dict[str, float]:
    return {
        "mean": float(df.iou.mean()),
        "p5": float(df.iou.quantile(0.05)),
        "min": float(df.iou.min()),
    }


def md_table(df: pd.DataFrame, by: str) -> str:
    g = df.groupby(by).iou.agg(["count", "mean", lambda x: x.quantile(0.05), "min"])
    g.columns = ["n", "mean", "p5", "min"]
    return g.round(4).to_markdown()


def save_worst(
    df: pd.DataFrame,
    samples: list[Sample],
    fonts: dict[str, FontInfo],
    crops: list[ChromiumCrop],
    cfg: Config,
    hinting: str,
    out_dir: Path,
    k: int = 5,
) -> list[Path]:
    """Save side-by-side (Chromium | ours | |diff|) images for the ``k`` worst samples."""
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    cache = GlyphCache(cfg.render.glyph_cache_size)
    for rank, (_, row) in enumerate(df.nsmallest(k, "iou").iterrows(), 1):
        s = samples[int(row.idx)]
        iou, r, o = compare(s, fonts[s.font], crops[s.idx], cfg, hinting, cache)
        diff = np.abs(r - o)
        strip = np.concatenate(
            [
                r,
                np.full((r.shape[0], 3), 0.5, np.float32),
                o,
                np.full((r.shape[0], 3), 0.5, np.float32),
                diff,
            ],
            axis=1,
        )
        img = (255 - np.clip(strip, 0, 1) * 255).astype(np.uint8)
        img = cv2.resize(img, None, fx=4, fy=4, interpolation=cv2.INTER_NEAREST)
        p = out_dir / f"worst_{rank}_{fonts[s.font].family.replace(' ', '')}_idx{s.idx}.png"
        cv2.imwrite(str(p), img)
        (out_dir / f"{p.stem}.json").write_text(json.dumps({**asdict(s), "iou": iou}, indent=1))
        paths.append(p)
    return paths


def load_fonts(fonts_dir: Path) -> dict[str, FontInfo]:
    return {p.name: load_font_info(p) for p in sorted(fonts_dir.glob("*.ttf"))}


# Chromium --font-render-hinting values used as ground truth. Playwright's implicit default
# ("full") is never a valid reference: the flag is always passed explicitly.
CHROMIUM_HINTINGS = ("none", "slight", "medium", "full")
# Our hinting mode that pairs with each Chromium profile (the rest are for cross-checks).
# Gate reference: Chromium none <-> ours none. Secondary: Chromium slight <-> ours light.
PAIRED_HINTING = {"none": "none", "slight": "light"}


def chromium_crops(
    samples: list[Sample], fonts: dict[str, FontInfo], profile: str, cache_dir: Path
) -> list[ChromiumCrop]:
    with ChromiumRenderer(profile) as chrome:  # type: ignore[arg-type]
        return [chromium_crop(chrome, s, fonts[s.font], cache_dir) for s in samples]


def run_experiments(
    samples: list[Sample], fonts: dict[str, FontInfo], cfg: Config, cache_dir: Path
) -> str:
    """Sweeps behind the defaults. Returns a markdown report."""
    out: list[str] = []
    for prof in ("none", "slight"):
        crops = chromium_crops(samples, fonts, prof, cache_dir)
        h = PAIRED_HINTING[prof]
        out.append(f"\n### Chromium `--font-render-hinting={prof}`, ours hinting={h}\n")
        rows = []
        for g in (0.7, 0.8, 0.9, 1.0, 1.1, 1.2):
            m = summarise(run_config(samples, fonts, crops, with_render(cfg, gamma=g), h))["mean"]
            rows.append(("gamma", g, round(m, 4)))
        for b in (1, 2, 4, 8, 16):
            d = run_config(samples, fonts, crops, with_render(cfg, subpixel_buckets=b), h)
            rows.append(("subpixel_buckets", b, round(summarise(d)["mean"], 4)))
        other = "light" if h == "none" else "none"
        d = run_config(samples, fonts, crops, cfg, other)
        rows.append(("hinting (mismatched)", other, round(summarise(d)["mean"], 4)))
        out.append(
            pd.DataFrame(rows, columns=["knob", "value", "mean_iou"]).to_markdown(index=False)
        )
    out.append("\n### Hinted-layout Chromium profiles (advance_mode linear vs integer)\n")
    rows = []
    for prof in ("medium", "full"):
        crops = chromium_crops(samples, fonts, prof, cache_dir)
        for h in ("none", "light"):
            for mode in ("linear", "integer"):
                d = run_config(samples, fonts, crops, cfg, h, mode)
                rows.append((prof, h, mode, round(float(d.iou.mean()), 4)))
    out.append(
        pd.DataFrame(rows, columns=["chromium", "ours", "advances", "mean_iou"]).to_markdown(
            index=False
        )
    )
    return "\n".join(out)


def main(
    fonts_dir: Path,
    n: int | None,
    seed: int | None,
    out_dir: Path,
    experiments: bool,
    cfg: Config | None = None,
    worst_dir: Path | None = None,
    gate_profile: str = "none",
) -> pd.DataFrame:
    """Run parity for every Chromium profile; print gate tables for ``gate_profile``.

    ``gate_profile`` is the Chromium hinting profile treated as the M1 gate reference.
    """
    cfg = cfg or default_config()
    n = n or cfg.parity.n_samples
    seed = cfg.parity.seed if seed is None else seed
    fonts = load_fonts(fonts_dir)
    samples = make_samples(list(fonts.values()), n, seed)
    out_dir.mkdir(parents=True, exist_ok=True)
    frames = []
    all_crops: dict[str, list[ChromiumCrop]] = {}
    for prof in ("none", "slight", "medium", "full"):
        crops = all_crops[prof] = chromium_crops(samples, fonts, prof, out_dir / "chromium")
        for hinting in ("none", "light"):
            d = run_config(samples, fonts, crops, cfg, hinting)
            d["chromium"] = prof
            frames.append(d)
    df = pd.concat(frames, ignore_index=True)
    df.to_parquet(out_dir / "parity.parquet")

    lines = ["# Parity tables (soft coverage IoU after alignment)\n"]
    lines.append("## Mean IoU by Chromium profile x our hinting\n")
    lines.append(
        df.pivot_table(index="chromium", columns="hinting", values="iou", aggfunc="mean")
        .round(4)
        .to_markdown()
    )
    for prof in ("none", "slight"):
        hinting = PAIRED_HINTING[prof]
        d = df[(df.chromium == prof) & (df.hinting == hinting)]
        lines.append(
            f"\n## Gate view: Chromium hinting={prof}, ours hinting={hinting}: {summarise(d)}\n"
        )
        lines += [
            "### by font",
            md_table(d, "font"),
            "### by size bucket (CSS px)",
            md_table(d, "size_bucket"),
            "### by DPR",
            md_table(d, "dpr"),
        ]
        sub = df[df.chromium == prof]
        lines += [f"### by hinting (Chromium {prof})", md_table(sub, "hinting")]
        lines += ["### by weight bucket", md_table(d, "weight_bucket")]
        lines += [
            "### by weight bucket x size bucket (mean IoU)",
            d.pivot_table(
                index="weight_bucket", columns="size_bucket", values="iou", aggfunc="mean"
            )
            .round(4)
            .to_markdown(),
        ]
    if worst_dir is not None:
        d = df[(df.chromium == gate_profile) & (df.hinting == PAIRED_HINTING[gate_profile])]
        save_worst(
            d, samples, fonts, all_crops[gate_profile], cfg, PAIRED_HINTING[gate_profile], worst_dir
        )
    if experiments:
        lines.append(
            "\n## Experiments\n" + run_experiments(samples, fonts, cfg, out_dir / "chromium")
        )
    report = "\n".join(lines)
    (out_dir / "parity_tables.md").write_text(report)
    print(report)
    return df
