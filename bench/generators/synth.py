"""TypeTrace-Synth: Chromium-rendered UI-text images with exact labels.

Ground truth always comes from Chromium (never from our renderer). The Chromium
``--font-render-hinting`` flag is explicit per sample and recorded in the labels:
``synth-tune`` uses 70% ``none`` / 30% ``slight``; ``synth-hinted`` uses ``full`` (reporting only).
Labels are written to Parquet next to the images.
"""

from __future__ import annotations

import colorsys
import hashlib
import logging
import random
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
from fontTools.pens.boundsPen import BoundsPen
from fontTools.ttLib import TTFont

from bench.generators.chromium_render import ChromiumRenderer
from bench.generators.vocab import Split, make_short_text, make_text
from typetrace.fonts.loader import FontInfo, load_font_info

log = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = REPO_ROOT / "data" / "datasets"


@dataclass(frozen=True)
class SuiteSpec:
    """A Synth suite definition."""

    name: str
    n: int
    seed: int
    hinting: tuple[tuple[str, float], ...]  # (Chromium flag, probability)
    split: Split = "tune"
    holdout: bool = False  # draw fonts from the held-out families instead of the indexed ones
    short_only: bool = False  # 1-3 character strings only (synth-short2)
    # suites whose strings (and the LoRA training pool) are never drawn
    exclude: tuple[str, ...] = ()


SUITES: dict[str, SuiteSpec] = {
    "synth-tune": SuiteSpec("synth-tune", 1000, 1001, (("none", 0.7), ("slight", 0.3))),
    # Reporting only: never tuned or gated on.
    "synth-hinted": SuiteSpec("synth-hinted", 200, 3001, (("full", 1.0),)),
    # Research iteration set: same distribution and string pool as synth-tune, fresh seed, so
    # experiments can be compared on lines that tuning never saw. Not gated.
    "synth-val": SuiteSpec("synth-val", 1000, 4001, (("none", 0.7), ("slight", 0.3))),
    # Locked: held-out vocabulary, full corpus. Readable only through ``frozen_test_access``
    # (``bench run --suite synth-test --frozen``); every access is logged. Generated in M5.
    # TypeTrace-Unknown: the same line distribution rendered in the 30 held-out families (not in the
    # index), so the correct verdict is ``unknown``. Used only to calibrate verdict thresholds.
    "synth-unknown": SuiteSpec(
        "synth-unknown", 300, 5001, (("none", 0.7), ("slight", 0.3)), holdout=True
    ),
    # GATE-ONLY sets (M7 onwards): the same generator and distributions as synth-val / synth-unknown
    # with new seeds and strings that appear in no other suite nor in the LoRA training pool. Read
    # once per milestone at the gate through ``gate_read`` (logged in docs/reports/gate-reads.md).
    "synth-val2": SuiteSpec(
        "synth-val2",
        1000,
        6001,
        (("none", 0.7), ("slight", 0.3)),
        split="gate",
        exclude=("synth-tune", "synth-val", "synth-unknown", "train-pool"),
    ),
    "synth-unknown2": SuiteSpec(
        "synth-unknown2",
        300,
        6002,
        (("none", 0.7), ("slight", 0.3)),
        split="gate",
        holdout=True,
        exclude=("synth-tune", "synth-val", "synth-unknown", "train-pool"),
    ),
    # Added before any M7.1 code was evaluated: the power set for the 1-3 character gate (~400 lines).
    "synth-short2": SuiteSpec(
        "synth-short2",
        400,
        6003,
        (("none", 0.7), ("slight", 0.3)),
        split="gate",
        short_only=True,
        exclude=("synth-tune", "synth-val", "synth-unknown", "synth-val2", "synth-unknown2"),
    ),
    "synth-test": SuiteSpec("synth-test", 4000, 2001, (("none", 0.7), ("slight", 0.3)), "test"),
}

LOCKED_SUITES = frozenset({"synth-test"})
GATE_SUITES = frozenset({"synth-val2", "synth-unknown2", "synth-short2"})
TEST_RUNS_LOG = REPO_ROOT / "docs" / "reports" / "test_runs.md"
GATE_READS_LOG = REPO_ROOT / "docs" / "reports" / "gate-reads.md"
TRAIN_POOL = DATA_DIR / "_exclusions" / "train_pool.txt"
_frozen_depth = 0
_gate_depth = 0


class SuiteLockedError(PermissionError):
    """A locked suite (``synth-test``) or gate-only suite was read outside its logged access."""


@contextmanager
def gate_read(milestone: str, command: str) -> Iterator[None]:
    """Allow ``load_labels`` on the gate-only suites inside the block and log the read.

    One line per read in ``docs/reports/gate-reads.md``: UTC time, milestone, git commit, command.
    Calibration, tuning and research code must never call this (tests/test_split_guard.py).
    """
    global _gate_depth
    commit = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], cwd=REPO_ROOT, capture_output=True, text=True
    ).stdout.strip()
    if not GATE_READS_LOG.exists():
        GATE_READS_LOG.parent.mkdir(parents=True, exist_ok=True)
        GATE_READS_LOG.write_text(
            "# Gate-set reads (synth-val2, synth-unknown2)\n\n"
            "Each row is one read of a gate-only suite. Rule: once per milestone, at the gate.\n\n"
            "| UTC time | milestone | commit | command |\n|---|---|---|---|\n"
        )
    stamp = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S")
    with GATE_READS_LOG.open("a") as fh:
        fh.write(f"| {stamp} | {milestone} | {commit} | {command} |\n")
    _gate_depth += 1
    try:
        yield
    finally:
        _gate_depth -= 1


POOL_MIN_CHARS = 4  # shorter strings cannot avoid the random-text training pool (every 2-3 letter combination is in it)


def excluded_strings(spec: SuiteSpec) -> tuple[set[str], set[str]]:
    """``(banned, banned_long)``: other suites' texts (any length) and the LoRA training pool.

    The training pool is enforced only for strings of ``POOL_MIN_CHARS`` or more characters
    (non-space); short strings overlap the pseudo-text pool by construction, and that overlap is
    reported in the data manifest instead.
    """
    out: set[str] = set()
    pool: set[str] = set()
    for name in spec.exclude:
        if name == "train-pool":
            if TRAIN_POOL.exists():
                pool |= {ln for ln in TRAIN_POOL.read_text().split("\n") if ln}
            else:
                raise FileNotFoundError(
                    f"{TRAIN_POOL} missing: run scripts/leakage_check.py --seed 7004 --dump-pool {TRAIN_POOL}"
                )
        else:  # generation reads texts only, never metrics
            out |= set(pd.read_parquet(DATA_DIR / name / "labels.parquet", columns=["text"]).text)
    return out, pool


@contextmanager
def frozen_test_access(command: str, config_hash: str = "") -> Iterator[None]:
    """Allow ``load_labels`` on locked suites inside the block and log the access.

    Only the frozen benchmark run may use this (invariant 6). Each use appends a line to
    ``docs/reports/test_runs.md`` with the UTC time, the git commit, the command and a config hash.
    """
    global _frozen_depth
    commit = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], cwd=REPO_ROOT, capture_output=True, text=True
    ).stdout.strip()
    TEST_RUNS_LOG.parent.mkdir(parents=True, exist_ok=True)
    if not TEST_RUNS_LOG.exists():
        TEST_RUNS_LOG.write_text(
            "# synth-test access log\n\n"
            "| UTC time | commit | command | config hash |\n|---|---|---|---|\n"
        )
    stamp = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S")
    with TEST_RUNS_LOG.open("a") as fh:
        fh.write(f"| {stamp} | {commit} | {command} | {config_hash} |\n")
    _frozen_depth += 1
    try:
        yield
    finally:
        _frozen_depth -= 1


def _lin(c: float) -> float:
    c /= 255.0
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def luminance(rgb: tuple[int, int, int]) -> float:
    return 0.2126 * _lin(rgb[0]) + 0.7152 * _lin(rgb[1]) + 0.0722 * _lin(rgb[2])


def contrast(a: tuple[int, int, int], b: tuple[int, int, int]) -> float:
    """WCAG contrast ratio in [1, 21]."""
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def _random_color(rng: random.Random) -> tuple[int, int, int]:
    h, s, v = rng.random(), rng.uniform(0.0, 0.9), rng.uniform(0.05, 1.0)
    r, g, b = colorsys.hsv_to_rgb(h, s, v)
    return int(r * 255), int(g * 255), int(b * 255)


def random_color_pair(rng: random.Random) -> tuple[tuple[int, int, int], tuple[int, int, int]]:
    """Random UI ``(fg, bg)`` with WCAG contrast >= 3:1."""
    for _ in range(500):
        fg, bg = _random_color(rng), _random_color(rng)
        if contrast(fg, bg) >= 3.0:
            return fg, bg
    return (0, 0, 0), (255, 255, 255)


def probe_height_px(cov: np.ndarray) -> float:  # type: ignore[type-arg]
    """Vertical ink extent (device px, sub-pixel) of an isolated flat-topped, flat-bottomed
    glyph such as ``x``, from its row-maximum coverage profile ``(H, W) float32``.

    Each edge is the first/last row above 2% coverage, refined by that row's partial coverage
    relative to the adjacent plateau (an edge cutting a row at fraction c has coverage c).
    Independent of the line-metric code: it only ever sees a single isolated glyph.
    """
    rm = cov.max(axis=1)
    idx = np.nonzero(rm > 0.02)[0]
    i0, i1 = int(idx[0]), int(idx[-1])
    top_plateau = max(float(rm[i0 : i0 + 3].max()), 1e-6)
    bot_plateau = max(float(rm[max(i1 - 2, 0) : i1 + 1].max()), 1e-6)
    top = i0 + 1.0 - min(float(rm[i0]) / top_plateau, 1.0)
    bottom = i1 + min(float(rm[i1]) / bot_plateau, 1.0)
    return bottom - top


_GLYPH_CACHE: dict[tuple[str, int, float], dict[str, float]] = {}


def glyph_extents_em(font: FontInfo, weight: int | None, opsz: float) -> dict[str, float]:
    """True outline extents (em fractions) of reference glyphs at the instance: ``x`` top
    (flat x-height), ``H`` top (cap height), ``l`` top (ascender), ``p`` bottom (descender, <0).

    Read with fontTools at the sample's wght/opsz location, independent of our renderer.
    OS/2 ``sxHeight`` can differ from the real flat-glyph height by several percent (Inter:
    about -5%), so it is NOT used as the x-height ground truth.
    """
    key = (str(font.path), weight or 0, round(opsz, 2))
    if key in _GLYPH_CACHE:
        return _GLYPH_CACHE[key]
    loc: dict[str, float] = {}
    wa, oa = font.axis("wght"), font.axis("opsz")
    if wa and weight is not None:
        loc["wght"] = float(min(max(weight, wa.min), wa.max))
    if oa:
        loc["opsz"] = float(min(max(opsz, oa.min), oa.max))
    tt = TTFont(font.path)
    gs = tt.getGlyphSet(location=loc or None)
    cmap = tt.getBestCmap()
    out: dict[str, float] = {}
    for name, ch, idx in (("x", "x", 3), ("H", "H", 3), ("l", "l", 3), ("p", "p", 1)):
        pen = BoundsPen(gs)
        gs[cmap[ord(ch)]].draw(pen)
        out[name] = pen.bounds[idx] / font.units_per_em
    _GLYPH_CACHE[key] = out
    return out


def _hex(c: tuple[int, int, int]) -> str:
    return "#{:02x}{:02x}{:02x}".format(*c)


@dataclass(frozen=True)
class SynthSample:
    """Sampled generation parameters (before rendering)."""

    idx: int
    text: str
    category: str
    font: str
    weight: int | None
    size_css: int
    tracking_em: float
    dpr: int
    hinting: str
    fg: tuple[int, int, int]
    bg: tuple[int, int, int]
    degradation: str  # none | jpeg | downscale
    jpeg_quality: int
    down_factor: float


def _draw_font(rng: random.Random, fonts: list[FontInfo]) -> tuple[FontInfo, int | None]:
    f = fonts[rng.randrange(len(fonts))]
    wa = f.axis("wght")
    weight = rng.randint(int(max(wa.min, 100)), int(min(wa.max, 900))) if wa else None
    return f, weight


def sample_params(spec: SuiteSpec, fonts: list[FontInfo]) -> list[SynthSample]:
    """Deterministic parameter sampling: sample ``i`` depends only on (suite seed, i)."""
    out = []
    banned, banned_long = excluded_strings(spec) if spec.exclude else (set(), set())

    def is_banned(t: str) -> bool:
        return t in banned or (len(t.replace(" ", "")) >= POOL_MIN_CHARS and t in banned_long)

    for i in range(spec.n):
        rng = random.Random(f"{spec.seed}-{i}")
        f, weight = _draw_font(rng, fonts)
        text, cat = make_short_text(rng) if spec.short_only else make_text(rng, spec.split)
        for _ in range(200):  # redraw until the string is new (same RNG stream, deterministic)
            if not is_banned(text):
                break
            text, cat = make_short_text(rng) if spec.short_only else make_text(rng, spec.split)
        else:
            raise ValueError(f"{spec.name}: no unseen string after 200 draws (sample {i})")
        while not f.covers(text):  # skip fonts that lack a glyph (no Chromium fallback fonts)
            f, weight = _draw_font(rng, fonts)
        flags, probs = zip(*spec.hinting, strict=True)
        hinting = rng.choices(flags, probs)[0]
        if rng.random() < 0.2:
            fg, bg = random_color_pair(rng)
        else:
            fg, bg = (0, 0, 0), (255, 255, 255)
        degradation, q, df = "none", 0, 1.0
        if rng.random() < 0.3:
            degradation = rng.choice(["jpeg", "downscale"])
            q = rng.randint(60, 95)
            df = round(rng.uniform(0.5, 0.9), 2)
        out.append(
            SynthSample(
                idx=i,
                text=text,
                category=cat,
                font=f.font_id,
                weight=weight,
                size_css=rng.randint(11, 72),
                tracking_em=round(rng.uniform(-0.05, 0.10), 3),
                dpr=rng.choice([1, 2, 3]),
                hinting=hinting,
                fg=fg,
                bg=bg,
                degradation=degradation,
                jpeg_quality=q,
                down_factor=df,
            )
        )
    return out


def load_suite_fonts(
    fonts_dir: Path, holdout: bool = False
) -> tuple[dict[str, FontInfo], dict[str, str], dict[str, str]]:
    """Fonts for a suite: ``{font_id: info}``, ``{font_id: family slug}``, ``{font_id: category}``.

    A flat directory of TTFs (the M2 fixtures) or a corpus directory (``<slug>/*.ttf``), in
    which case only the indexed families of ``configs/corpus.toml`` are used (the holdout families
    only when ``holdout`` is set, for the Unknown suite).
    """
    flat = sorted(fonts_dir.glob("*.ttf"))
    fonts: dict[str, FontInfo] = {}
    slugs: dict[str, str] = {}
    cats: dict[str, str] = {}
    if flat:
        for p in flat:
            fonts[p.name] = load_font_info(p)
            slugs[p.name], cats[p.name] = p.stem, "fixture"
        return fonts, slugs, cats
    from typetrace.index.corpus import load_corpus_config

    indexed, held = load_corpus_config()
    for fam in sorted(held if holdout else indexed, key=lambda e: e.slug):
        for p in sorted((fonts_dir / fam.slug).glob("*.ttf")):
            try:
                info = load_font_info(p)
            except Exception:  # unlicensed/unreadable files are not in the index either
                continue
            if p.name in fonts:
                raise ValueError(f"duplicate font file name {p.name}")
            fonts[p.name], slugs[p.name], cats[p.name] = info, fam.slug, fam.category
    return fonts, slugs, cats


def generate(
    suite: str,
    fonts_dir: Path,
    out_dir: Path | None = None,
    n: int | None = None,
) -> pd.DataFrame:
    """Render a suite to ``out_dir/<suite>/{images,labels.parquet}`` and return the labels."""
    spec = SUITES[suite]
    if n is not None:
        spec = replace(spec, n=n)
    root = (out_dir or DATA_DIR) / suite
    (root / "images").mkdir(parents=True, exist_ok=True)
    fonts, slugs, cats = load_suite_fonts(fonts_dir, spec.holdout)
    samples = sample_params(spec, list(fonts.values()))
    rows: dict[int, dict[str, object]] = {}
    for flag in sorted({s.hinting for s in samples}):
        with ChromiumRenderer(flag) as chrome:  # type: ignore[arg-type]
            for s in sorted(
                (x for x in samples if x.hinting == flag), key=lambda x: (x.font, x.dpr, x.idx)
            ):
                f = fonts[s.font]
                shot = chrome.render_image(
                    f, s.text, s.size_css, s.weight, s.tracking_em * s.size_css, s.dpr, s.fg, s.bg
                )
                probe = chrome.render_image(f, "x", s.size_css, s.weight, 0.0, s.dpr)
                probe_cov = 1.0 - probe.image.astype(np.float32).mean(axis=2) / 255.0
                x_probe = probe_height_px(probe_cov)  # Chromium truth, same flags, device px
                img, base = shot.image, shot.baseline_px
                x0, y0, x1, y1 = shot.ink_bbox
                sx = sy = 1.0
                ext = "png"
                if s.degradation == "downscale":
                    h, w = img.shape[:2]
                    nw, nh = max(8, round(w * s.down_factor)), max(8, round(h * s.down_factor))
                    img = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_AREA)
                    sx, sy = nw / w, nh / h
                    x0, x1, y0, y1 = (
                        int(np.floor(x0 * sx)),
                        int(np.ceil(x1 * sx)),
                        int(np.floor(y0 * sy)),
                        int(np.ceil(y1 * sy)),
                    )
                    base *= sy
                path = root / "images" / f"{s.idx:05d}.{'jpg' if s.degradation == 'jpeg' else ext}"
                bgr = np.ascontiguousarray(img[..., ::-1])
                if s.degradation == "jpeg":
                    cv2.imwrite(str(path), bgr, [cv2.IMWRITE_JPEG_QUALITY, s.jpeg_quality])
                else:
                    cv2.imwrite(str(path), bgr)
                size_dev = s.size_css * s.dpr * sy
                ext_em = glyph_extents_em(f, s.weight, float(s.size_css))
                rows[s.idx] = {
                    "id": s.idx,
                    "suite": spec.name,
                    "seed": spec.seed,
                    "image": str(path.relative_to(root)),
                    "text": s.text,
                    "text_category": s.category,
                    "text_len": len(s.text),
                    "font_file": s.font,
                    "family": f.family,
                    "family_slug": slugs[s.font],
                    "font_category": cats[s.font],
                    "weight": s.weight,
                    "size_px": s.size_css,  # CSS px
                    "tracking_em": s.tracking_em,
                    "dpr": s.dpr,
                    "hinting": s.hinting,  # Chromium --font-render-hinting flag
                    "degradation": s.degradation,
                    "jpeg_quality": s.jpeg_quality if s.degradation == "jpeg" else 0,
                    "image_scale": sy if s.degradation == "downscale" else 1.0,
                    "fg": _hex(s.fg),
                    "bg": _hex(s.bg),
                    "bbox_x0": x0,
                    "bbox_y0": y0,
                    "bbox_x1": x1,
                    "bbox_y1": y1,
                    "baseline_px": base,
                    # x-height ground truth: height of an isolated "x" rendered by Chromium
                    # with identical font/size/weight/opsz/DPR/hinting flag (device px of the
                    # final image). Includes hinting effects.
                    "xheight_px_gt": x_probe * sy,
                    # Design metric from the real outline at this instance (diagnostics only):
                    "xheight_design_px": ext_em["x"] * size_dev,
                    # Outline extents at this instance, device px (cap/ascender/descender):
                    "capheight_px_gt": ext_em["H"] * size_dev,
                    "ascender_px_gt": ext_em["l"] * size_dev,
                    "descender_px_gt": -ext_em["p"] * size_dev,
                    # OS/2 values (default instance), kept for reference only:
                    "xheight_os2_px_gt": f.sx_height / f.units_per_em * size_dev,
                    "capheight_os2_px_gt": f.s_cap_height / f.units_per_em * size_dev,
                    "label_hash": hashlib.sha1(f"{s.text}{s.font}{s.weight}".encode()).hexdigest()[
                        :8
                    ],
                }
    df = pd.DataFrame([rows[i] for i in sorted(rows)])
    df.to_parquet(root / "labels.parquet")
    log.info("wrote %d samples to %s", len(df), root)
    return df


def load_labels(suite: str, data_dir: Path | None = None) -> tuple[pd.DataFrame, Path]:
    """Read ``labels.parquet`` of a generated suite; returns ``(labels, suite_dir)``.

    Locked suites raise ``SuiteLockedError`` unless called inside ``frozen_test_access``.
    """
    if suite in GATE_SUITES and _gate_depth == 0:
        raise SuiteLockedError(
            f"{suite} is gate-only: read it through `gate_read(milestone, command)` "
            "(`bench m4 --gate-milestone M7.x`), once per milestone; logged in "
            "docs/reports/gate-reads.md."
        )
    if suite in LOCKED_SUITES and _frozen_depth == 0:
        raise SuiteLockedError(
            f"{suite} is locked: it is read only by `bench run --suite {suite} --frozen` "
            "(logged in docs/reports/test_runs.md). Use synth-val for research."
        )
    root = (data_dir or DATA_DIR) / suite
    return pd.read_parquet(root / "labels.parquet"), root
