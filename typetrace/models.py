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
    model_config = ConfigDict(
        frozen=True, extra="forbid", json_schema_serialization_defaults_required=True
    )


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
    hinting_prior: Literal["auto", "mac_win", "linux"] = Field(
        default="auto",
        description="Where the screenshot was rendered. 'mac_win' (unhinted or slight) skips the "
        "integer-advance alternative; 'auto' and 'linux' let the fit decide.",
    )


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
    """One font candidate with its best-fit parameters (``params``: size, weight, tracking, ...)."""

    font_id: str
    family: str
    style: str
    license: str | None = None
    params: RenderParams
    d_score: float = Field(description="Objective D at the best θ; lower is better.")
    rank: int = Field(default=0, description="0 = best (final order, after retrieval fusion).")
    margin_to_next: float | None = Field(
        default=None,
        description="D of the next candidate of a different design minus this D; None if last.",
    )
    in_equivalent_set: bool = Field(
        default=False,
        description="True for candidates of the best design when the verdict is equivalent_set.",
    )
    group: str = Field(default="", description="Equivalence group id (identical Latin outlines).")
    canonical_family: str = Field(
        default="", description="One display name per equivalence group (a real member family)."
    )
    members: list[str] = Field(
        default_factory=list,
        description="Every family of the group, canonical first (more than one only for "
        "identical-outline groups).",
    )
    member_font_ids: list[str] = Field(
        default_factory=list,
        description="Font file id (``/v1/fonts/{id}/file``) of each ``members`` entry, same order; "
        "the instance matching this candidate's style where the family has one.",
    )
    member_licenses: list[str | None] = Field(
        default_factory=list, description="Licence of each ``members`` entry, same order."
    )


class Evidence(_Model):
    """Paths to evidence artefacts, glyph boxes and per-glyph error.

    ``original_png`` / ``reconstruction_png`` are 1x device-pixel ink masks (RGBA, black ink,
    alpha = coverage) of the same crop with the reconstruction aligned onto the original.
    ``glyph_boxes`` and the image pixels share one coordinate system (the evidence crop);
    ``crop_origin_px`` is where that crop starts inside ``RegionResult.region`` (add it to a
    crop coordinate to get a region coordinate, e.g. to place ``metrics`` guides).
    """

    overlay_png: str | None = None
    heatmap_png: str | None = None
    original_png: str | None = None
    reconstruction_png: str | None = None
    trace_jsonl: str | None = None
    per_glyph_error: list[GlyphError] = Field(default_factory=list)
    glyph_boxes: list[GlyphBox] = Field(default_factory=list)
    crop_origin_px: tuple[int, int] | None = None
    crop_size_px: tuple[int, int] | None = Field(default=None, description="(width, height).")
    glyph_error_ok: float | None = Field(default=None, description="Per-glyph L1 at or below: ok.")
    glyph_error_warn: float | None = Field(default=None, description="Above this: clearly off.")


class CssResult(_Model):
    """CSS reproducing the best candidate (values for the stated DPR)."""

    font_family: str
    font_size_px: float
    font_weight: float
    letter_spacing_em: float
    line_height_px: float | None = None
    css: str


WarningCode = Literal[
    "dpr_assumed",
    "dpr_guessed",
    "hinted_input",
    "size_unresolvable",
    "tracking_unresolvable",
    "low_ocr_confidence",
    "degraded_image",  # reserved: the engine has no compression detector yet
    "thin_weight",
    "seed_disagreement",
    "ocr_failed",
    "verdict_note",
    "measurement_unreliable",
]


class DprGuess(_Model):
    """A likely DPR with the evidence it rests on."""

    dpr: float = Field(gt=0, description="Guessed device pixel ratio (1, 2 or 3).")
    reason: str = Field(description="Human-readable evidence, e.g. '2880 px wide = 2x 1440'.")
    width_px: int = Field(description="Screenshot width in device px.")


class WarningItem(_Model):
    """A structured warning: a stable ``code`` the UI keys its copy on, plus the engine's text."""

    code: WarningCode
    severity: Literal["info", "warn"] = "warn"
    text: str


class RegionResult(_Model):
    """Result for one text region."""

    region: BBox = Field(description="The analysed box in image pixels (origin top-left).")
    verdict: VerdictLabel = Field(
        description="match, equivalent_set, approximate or unknown (see the verdict thresholds)."
    )
    assumed_dpr: list[float] | None = Field(
        default=None, description="DPRs the CSS was written for when the caller gave none."
    )
    best: Candidate | None = Field(
        default=None, description="Top candidate with its fitted parameters; null when unknown."
    )
    candidates: list[Candidate] = Field(
        default_factory=list, description="Ranked candidates, best (lowest residual D) first."
    )
    disambiguating_chars: list[str] = Field(
        default_factory=list,
        description="Characters that would best separate the top two candidates.",
    )
    css: list[CssResult] = Field(
        default_factory=list, description="CSS declarations per DPR hypothesis."
    )
    evidence: Evidence = Field(
        default_factory=Evidence,
        description="Original, reconstruction, overlay and heatmap images.",
    )
    timing_ms: dict[str, float] = Field(
        default_factory=dict, description="Wall time per pipeline stage in milliseconds."
    )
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
    warnings: list[str] = Field(default_factory=list, description="Human-readable warnings.")
    warning_items: list[WarningItem] = Field(
        default_factory=list, description="Structured form of ``warnings`` (same order)."
    )
    text: str = Field(default="", description="The text that was fitted (OCR or user-supplied).")
    ocr: OcrLine | None = Field(default=None, description="Per-character OCR confidence.")
    metrics: LineMetrics | None = Field(
        default=None, description="Line metrics in region coordinates (device px)."
    )
    size_px: float | None = Field(default=None, description="Fitted font size in device px.")
    dpr: float | None = Field(
        default=None, description="DPR used for CSS (given or first assumed)."
    )
    index_families: int | None = Field(default=None, description="Families in the font index.")
    dpr_guess: DprGuess | None = Field(
        default=None, description="DPR inferred from the image width when the caller gave none."
    )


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


RegionResult.model_rebuild()


# ----------------------------------------------------------------------------- API surface
class DetectedLine(_Model):
    """One text line found by detection (image pixels, origin top-left)."""

    id: int
    bbox_px: BBox
    ocr: OcrLine
    too_small: bool = Field(description="Ink height below ``min_text_px`` (results are ranges).")
    script: Literal["latin", "other"] = "latin"
    script_name: str = Field(
        default="Latin",
        description="Unicode script of the OCR text (first non-Latin letter), e.g. Cyrillic.",
    )


class DetectResponse(_Model):
    """``POST /v1/detect``: what the engine can see in an uploaded screenshot."""

    upload_id: str
    width_px: int
    height_px: int
    lines: list[DetectedLine]
    min_text_px: float
    low_ocr_conf: float = Field(
        default=0.6, description="Characters below this OCR confidence are flagged as uncertain."
    )
    dpr_guess: DprGuess | None = Field(
        default=None, description="DPR inferred from the image width and line heights."
    )


class RegionSpec(_Model):
    """A region to analyse: a box (image px) and optional known text."""

    bbox_px: BBox
    text: str | None = None


class ErrorBody(_Model):
    """Every API error: a stable ``code``, a message and an id to quote in bug reports."""

    error_id: str
    code: str
    message: str


class AnalyzeBody(_Model):
    """``POST /v1/analyze`` body (the image is referenced by ``upload_id``)."""

    upload_id: str
    regions: list[RegionSpec] = Field(min_length=1)
    dpr: float | None = Field(default=None, gt=0)
    hinting_prior: Literal["auto", "mac_win", "linux"] = "auto"


class AnalyzeResponse(_Model):
    """``POST /v1/analyze``: one ``RegionResult`` per requested region (same order)."""

    id: str
    upload_id: str
    regions: list[RegionResult]


Stage = Literal[
    "preprocess",
    "ocr",
    "metrics",
    "retrieval",
    "screen",
    "variants",
    "refine",
    "full_line",
    "verdict_css",
]


class TraceEvent(_Model):
    """One server-sent event of ``GET /v1/analyze/{id}/trace``.

    ``stage``: a pipeline stage finished (``stage``, ``ms``); ``candidate``: the best D seen so
    far for a font (``font_id``, ``d``, ``step`` = evaluation counter); ``region``: region
    ``index`` finished; ``done`` / ``error`` / ``cancelled`` end the stream.
    """

    type: Literal["stage", "candidate", "region", "done", "error", "cancelled"]
    region: int = 0
    stage: Stage | None = None
    ms: float | None = None
    font_id: str | None = None
    d: float | None = None
    step: int | None = None
    message: str | None = None
    error_id: str | None = None


class AmbiguityExplanation(_Model):
    """``explain_ambiguity``: which fonts tie, and which characters would separate them."""

    verdict: VerdictLabel
    tied: list[Candidate]
    disambiguating_chars: list[str]
    explanation: str


CompareStatus = Literal["mismatch", "match", "content_diff", "unpaired"]


class Fix(_Model):
    """One property to change in the build so it matches the design (ranked by ``impact``)."""

    region_index: int
    prop: Literal["font-family", "font-weight", "font-size", "letter-spacing"]
    design: str
    build: str
    impact: float = Field(ge=0, description="Normalised size of the difference (0-1).")
    css: str


class ComparePair(_Model):
    """A design region paired with a build region (either may be missing when unpaired)."""

    index: int
    status: CompareStatus
    design: RegionResult | None = None
    build: RegionResult | None = None
    design_text: str = ""
    build_text: str = ""
    fixes: list[Fix] = Field(default_factory=list)


class CompareResponse(_Model):
    """``POST /v1/compare``."""

    id: str
    pairs: list[ComparePair]
    fixes: list[Fix]
    summary: dict[str, int]
