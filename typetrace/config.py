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
    approximate_max_d: float
    n_disambiguating_chars: int


class LicenseConfig(_Section):
    """Accepted SPDX identifiers."""

    accepted: tuple[str, ...]


class ParityConfig(_Section):
    """Chromium parity harness settings."""

    gate_mean_iou: float
    n_samples: int
    seed: int


class Config(_Section):
    """Full engine configuration."""

    render: RenderConfig
    fit: FitConfig
    verdict: VerdictConfig
    licenses: LicenseConfig
    parity: ParityConfig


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
