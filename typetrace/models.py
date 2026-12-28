"""Pydantic v2 request/result models shared by every surface (CLI now, API/MCP later).

Units are in field names: ``*_px`` are image pixels (origin top-left), ``*_em`` are em.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Hinting = Literal["none", "light"]
AdvanceMode = Literal["linear", "integer"]
VerdictLabel = Literal["match", "equivalent_set", "approximate", "unknown"]


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class BBox(_Model):
    """Axis-aligned box in image pixels, origin top-left; x1/y1 exclusive."""

    x0: int
    y0: int
    x1: int
    y1: int


class AnalyzeRequest(_Model):
    """Input to ``analyze()``."""

    image_path: str
    bbox_px: BBox | None = None
    text: str | None = Field(default=None, description="Known text; overrides OCR.")
    dpr: float | None = Field(default=None, gt=0, description="Device pixel ratio, if known.")
    out_dir: str | None = None


class RenderParams(_Model):
    """θ in ``R(font, text, θ)``."""

    size_px: float = Field(gt=0)
    weight: float | None = Field(
        default=None, description="Variable-axis wght value or static instance weight."
    )
    tracking_px: float = 0.0
    offset_x_px: float = 0.0
    offset_y_px: float = 0.0
    hinting: Hinting = "none"
    dpr: float = Field(
        default=1.0,
        gt=0,
        description="Device pixel ratio; opsz = size_px / dpr, integer-advance unit.",
    )
    advance_mode: AdvanceMode = Field(
        default="linear",
        description="linear: unrounded advances; integer: advances rounded to whole CSS px "
        "(hinted Linux layout, low-confidence profile).",
    )
    axes: dict[str, float] = Field(
        default_factory=dict,
        description="Explicit variable-axis overrides (e.g. opsz); beats weight/auto values.",
    )


class GlyphBox(_Model):
    """Rendered glyph placement in the output coverage map (pixels)."""

    char: str
    cluster: int
    x0: float
    y0: float
    x1: float
    y1: float


class GlyphError(_Model):
    """Per-glyph residual."""

    char: str
    cluster: int
    l1: float


class Candidate(_Model):
    """One font candidate with its best-fit parameters."""

    font_id: str
    family: str
    style: str
    license: str | None = None
    params: RenderParams
    d_score: float = Field(description="Objective D at the best θ; lower is better.")


class Evidence(_Model):
    """Paths to evidence artefacts and per-glyph error."""

    overlay_png: str | None = None
    heatmap_png: str | None = None
    trace_jsonl: str | None = None
    per_glyph_error: list[GlyphError] = Field(default_factory=list)


class CssResult(_Model):
    """CSS reproducing the best candidate (values for the stated DPR)."""

    font_family: str
    font_size_px: float
    font_weight: float
    letter_spacing_em: float
    line_height_px: float | None = None
    css: str


class RegionResult(_Model):
    """Result for one text region."""

    region: BBox
    verdict: VerdictLabel
    assumed_dpr: list[float] | None = None
    best: Candidate | None = None
    candidates: list[Candidate] = Field(default_factory=list)
    disambiguating_chars: list[str] = Field(default_factory=list)
    css: list[CssResult] = Field(default_factory=list)
    evidence: Evidence = Field(default_factory=Evidence)
    timing_ms: dict[str, float] = Field(default_factory=dict)
    size_css_range: tuple[float, float] | None = Field(
        default=None,
        description="Resolution interval of font-size in CSS px (+-0.5 device px of ink height).",
    )
    tracking_em_range: tuple[float, float] | None = Field(
        default=None,
        description="Resolution interval of letter-spacing in em (+-0.5 device px of line width).",
    )
    rendering_profile: str = Field(
        default="unhinted_linear_advances",
        description="'unhinted_linear_advances' or 'hinted_integer_advances' "
        "(the latter caps the verdict at approximate).",
    )
    warnings: list[str] = Field(default_factory=list)


class OcrChar(_Model):
    """One recognised character with confidence in [0, 1] and its box (line-crop pixels)."""

    char: str
    conf: float = Field(ge=0.0, le=1.0)
    x0: float = 0.0
    y0: float = 0.0
    x1: float = 0.0
    y1: float = 0.0
    alternatives: list[tuple[str, float]] = Field(default_factory=list)


class OcrLine(_Model):
    """A recognised (or user-supplied) text line.

    ``hypotheses`` holds up to 3 ``(text, score)`` for strings of <= 3 characters (best
    first); otherwise just the best. ``source`` is ``user`` when the text overrode OCR.
    """

    text: str
    conf: float = Field(ge=0.0, le=1.0)
    chars: list[OcrChar] = Field(default_factory=list)
    bbox_px: BBox | None = None
    hypotheses: list[tuple[str, float]] = Field(default_factory=list)
    source: Literal["ocr", "user"] = "ocr"


class LineMetrics(_Model):
    """Line metrics in image pixels (device px, origin top-left, rows grow downward).

    ``x_height_px`` is ``None`` with ``x_height_status="unmeasurable"`` when the text has no
    lowercase x-height letters (or they could not be located); ``size_reference`` then falls
    back to the cap height. Heights are measured upward from ``baseline_px``.
    """

    baseline_px: float
    x_height_px: float | None
    x_height_status: Literal["measured", "unmeasurable"]
    x_height_note: str = ""
    cap_height_px: float | None = None
    ascender_px: float | None = None
    descender_px: float | None = None
    stroke_width_px: float
    ink_width_px: float
    ink_x0_px: float
    ink_x1_px: float
    ink_y0_px: float
    ink_y1_px: float
    size_reference: Literal["x_height", "cap_height", "none"]
