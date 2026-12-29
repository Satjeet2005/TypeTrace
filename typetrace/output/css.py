"""CSS writer: device-pixel fit -> CSS values for one or two DPR assumptions."""

from __future__ import annotations

from typetrace.models import CssResult


def snap_weight(weight: float | None, variable: bool) -> float:
    """Variable fonts keep the exact (rounded) weight; static families snap to a multiple of 100."""
    w = 400.0 if weight is None else weight
    return float(round(w)) if variable else float(min(max(round(w / 100.0) * 100, 100), 900))


def css_for(
    family: str,
    size_px: float,
    tracking_px: float,
    weight: float | None,
    variable: bool,
    dpr: float,
    line_height_px: float | None = None,
    stack: list[str] | None = None,
) -> CssResult:
    """CSS reproducing a fit made in device px at ``dpr``.

    ``font-size = size_px / dpr``, ``letter-spacing = tracking_px / size_px`` in em (3 decimals),
    ``line-height = baseline-to-baseline / dpr`` (multi-line only; ``None`` otherwise).
    ``stack`` lists the identical-outline member families of an equivalent set (the first is
    ``family``); they are written as one ``font-family`` stack.
    """
    names = stack if stack and len(stack) > 1 else [family]
    family_css = ", ".join(f'"{n}"' for n in names)
    size_css = size_px / dpr
    ls_em = round(tracking_px / size_px, 3)
    w = snap_weight(weight, variable)
    lines = [
        f"font-family: {family_css};",
        f"font-size: {size_css:.2f}px;",
        f"font-weight: {w:g};",
        f"letter-spacing: {ls_em:.3f}em;",
    ]
    lh = None
    if line_height_px is not None:
        lh = line_height_px / dpr
        lines.append(f"line-height: {lh:.2f}px;")
    return CssResult(
        font_family=", ".join(names),
        font_size_px=round(size_css, 2),
        font_weight=w,
        letter_spacing_em=ls_em,
        line_height_px=None if lh is None else round(lh, 2),
        css="\n".join(lines),
    )
