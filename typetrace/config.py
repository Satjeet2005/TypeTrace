"""Configuration loaded from ``configs/default.toml`` (bounds, budgets, thresholds)."""

from __future__ import annotations

import tomllib
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from typetrace.errors import ConfigError

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent.parent / "configs" / "default.toml"


class _Section(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class RenderConfig(_Section):
    """Rasteriser settings."""

    hinting: Literal["none", "light"] = "none"
    gamma: float = 1.0
    subpixel_buckets: int = 4
    glyph_cache_size: int = 4096
    padding_px: int = 4
    use_kerning: bool = True
    use_ligatures: bool = True


class FitConfig(_Section):
    """Optimiser bounds and budgets (relative values are fractions; ``*_em`` are em)."""

    size_bound_rel: float
    size_grid_rel: float
    size_grid_step_rel: float
    tracking_min_em: float
    tracking_max_em: float
    weight_grid_step: int
    max_renders_per_candidate: int
    powell_top_k: int
    lambda_l1: float
    lambda_chamfer: float
    lambda_ssim: float


class VerdictConfig(_Section):
    """Verdict thresholds."""

    match_max_d: float
    equivalent_delta: float
    unknown_sim_weight: float
    unknown_max_score: float
    n_disambiguating_chars: int
    glyph_error_ok: float  # per-glyph L1 at or below: glyph reproduced well (UI keycap tone)
    glyph_error_warn: float  # above: glyph clearly off
    low_ocr_conf: float  # characters below this confidence are flagged as possibly misread
    thin_weight_max: float  # weights up to this are "thin" ...
    thin_ink_px: float  # ... and flagged when the ink height (device px) is below this


class LicenseConfig(_Section):
    """Accepted SPDX identifiers."""

    accepted: tuple[str, ...]


class ParityConfig(_Section):
    """Chromium parity harness settings."""

    gate_mean_iou: float
    n_samples: int
    seed: int


class IngestConfig(_Section):
    """Preprocessing thresholds."""

    deskew_mode: Literal["off", "confident", "legacy"]
    deskew_threshold_deg: float
    deskew_min_gain: float
    skew_max_deg: float
    skew_step_deg: float
    min_color_distance: float
    fg_mode: Literal["kmeans", "extreme"] = "kmeans"  # W2: extend the fg endpoint to extreme ink
    fg_extreme_q: float = 0.02  # quantile of ink pixels (t > 0.5) that sets the extreme endpoint
    fg_extreme_max: float = 1.5  # cap on the endpoint extension (x the k-means fg-bg distance)


class OcrConfig(_Section):
    """OCR input preparation and hypotheses (OCR-only copy may be rescaled; measurement never)."""

    target_line_height_px: float
    max_upscale: float
    pad_px: int
    psm_line: int
    psm_page: int
    max_hypothesis_chars: int
    n_hypotheses: int
    osd_line_height_px: int  # the line crop is rescaled to this height for OSD only
    osd_tiles: int  # line crop repeated this many times so Tesseract OSD has enough text
    osd_min_conf_confusable: float  # Cyrillic/Greek OSD labels below this are Latin look-alikes
    osd_min_conf: float  # minimum OSD script confidence for the other accepted scripts


class MetricsConfig(_Section):
    """Line-metric estimator settings."""

    component_thresholds: tuple[float, ...]
    flat_x_letters: str
    flat_both_letters: str
    round_x_letters: str
    cap_letters: str
    ascender_letters: str
    descender_letters: str
    flat_bottom_letters: str
    round_overshoot_rel: float


class IndexConfig(_Section):
    """Retrieval settings: line normalisation, DINOv2 input geometry, FAISS HNSW parameters."""

    model_dir: str
    adapter: str
    line_height_px: int
    pad_rows_px: int
    max_width_px: int
    margin_rel: float
    index_font_size_px: float
    n_strings: int
    weight_step: int
    hnsw_m: int
    hnsw_ef_construction: int
    hnsw_ef_search: int
    search_k: int
    top_families: int
    batch_size: int


class ObjectiveConfig(_Section):
    """Objective D terms."""

    chamfer_clip_px: float
    edge_threshold: float
    ssim_sigma: float
    glyph_mode: bool
    glyph_shift_px: int
    glyph_median_weight: float
    glyph_line_weight: float


class SearchConfig(_Section):
    """Search strategy and budgets."""

    screen_top_n: int
    size_line_steps: tuple[float, ...]
    refine_top_k: int
    weight_search_margin: float = 0.0  # W1 trigger theta (0 = off): refine every static weight
    weight_search_max_files: int = 12
    refine_extra: str = "none"  # SL-01: also refine "second" best / weight "neighbours" of a family
    powell_maxfev: int
    weight_coarse_step: int
    weight_fine_step: int
    workers: int
    seed_warn_rel: float
    ref_size_px: float
    glyph_tracking: bool
    glyph_tracking_min_pairs: int
    staged: bool
    stroke_filter: bool
    stroke_min_ink_px: float
    stroke_tol_ln: float
    stroke_tol_static_ln: float
    stroke_never_prune_class: int
    stroke_keep: int
    size_tol_confident: float
    seed_conf_spread: float
    seed_conf_min_glyphs: int
    seed_fallback: bool
    seed_spread_max: float
    seed_line_disagree: float
    slant_filter: bool
    slant_tol_deg: float
    slant_min_ink_px: float
    slant_min_chars: int
    halving: bool
    halving_min_ink_px: int
    piecewise: bool
    pieces: int
    window_min_chars: int
    window_chars: int
    window_gap_rel: float
    window_sep_ratio: float


class ShortlistConfig(_Section):
    """Adaptive shortlist and hypotheses."""

    k_default: int
    k_wide: int
    small_size_css: float
    ui_prior: tuple[str, ...]
    variants_max_chars: int
    variants_max: int


class FusionConfig(_Section):
    """Fusion of the fit objective with the retrieval similarity (family ranking)."""

    enabled: bool
    len_edges: tuple[int, ...]  # character-count bucket edges, e.g. (3, 6, 15)
    alpha: tuple[float, ...]  # one weight per bucket (len(len_edges) + 1 values)
    refine_retrieval_top: int  # retrieval designs that are always refined, whatever their D


class IdentifiabilityConfig(_Section):
    """Resolution limits: parameters whose step moves the image by less are unidentifiable."""

    tol_px: float
    size_range_px: float  # half-width of the reported size interval (device px of ink height)
    tracking_range_px: float  # half-width of the tracking interval (device px of line width)
    plausible_dprs: tuple[float, ...]  # size interval covers all of these when DPR is unknown
    reliable_max_d: float  # intervals are reported only when the best D is at most this


class GlyphConfig(_Section):
    """Glyph channel (M7.1): per-character evidence from a frozen glyph network.

    ``lam`` weighs the glyph log-probability gap in the fused family score; the top ``inject_m``
    designs by glyph score join the shortlist after retrieval's first hit.
    """

    enabled: bool = False
    model: str = "data/models/glyph-v1.pt"
    protos: str = "data/index/glyph_protos.npz"
    proto_tau: float = 0.02  # softmax temperature of the max-cosine prototype similarity
    head_weight: float = 0.5  # weight of the group-head log-probability next to the prototypes
    lam: float = 0.0  # fused score += lam * (best glyph log-prob - design's glyph log-prob)
    inject_m: int = 0  # designs added to the shortlist from the glyph ranking


class ResearchConfig(_Section):
    """Pluggable scorer / renderer for research experiments (defaults reproduce the baseline)."""

    scorer: str = "default"
    renderer: str = "default"
    plugins: tuple[str, ...] = ()  # modules imported before lookup; they register implementations


class ApiConfig(_Section):
    """REST / MCP surface settings (M6); the engine itself never reads these."""

    data_dir: str = "out/api"
    max_upload_mb: int = 10
    min_text_px: float = 8.0  # detected line ink height below this: results are ranges only
    many_lines: int = 40  # more detected lines than this: the UI warns before analysing all
    max_compare_pairs: int = 12
    region_pad_px: int = 6  # box padding added around a requested region before analysis
    cors_origins: tuple[str, ...] = ("http://localhost:5173", "http://127.0.0.1:5173")


class Config(_Section):
    """Full engine configuration."""

    render: RenderConfig
    fit: FitConfig
    verdict: VerdictConfig
    licenses: LicenseConfig
    parity: ParityConfig
    ingest: IngestConfig
    ocr: OcrConfig
    metrics: MetricsConfig
    index: IndexConfig
    objective: ObjectiveConfig
    search: SearchConfig
    shortlist: ShortlistConfig
    fusion: FusionConfig
    identifiability: IdentifiabilityConfig
    glyph: GlyphConfig = GlyphConfig()
    research: ResearchConfig = ResearchConfig()
    api: ApiConfig = ApiConfig()


def load_config(path: Path | None = None) -> Config:
    """Load and validate a TOML config file (defaults to ``configs/default.toml``)."""
    p = path or DEFAULT_CONFIG_PATH
    try:
        with open(p, "rb") as fh:
            data = tomllib.load(fh)
        return Config.model_validate(data)
    except (OSError, tomllib.TOMLDecodeError, ValidationError) as exc:
        raise ConfigError(f"cannot load config {p}: {exc}") from exc


@lru_cache(maxsize=1)
def default_config() -> Config:
    """Cached default configuration."""
    return load_config()
