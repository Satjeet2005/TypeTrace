"""Device-pixel-ratio guess from the screenshot's pixel width and the line heights.

Pure function (no I/O). A screenshot taken at DPR ``d`` of a page laid out for a common viewport
width ``W`` css px is ``d * W`` device px wide, so a width that is 2x or 3x a common viewport is
evidence for that ratio. Text plausibility (the line height in css px must be a sane UI size)
rules hypotheses out and breaks ties. No guess is returned when nothing matches: the caller then
keeps the DPR unknown (never silently assumed).
"""

from __future__ import annotations

from collections.abc import Sequence

from typetrace.models import DprGuess

DESKTOP_VIEWPORTS: tuple[int, ...] = (1024, 1280, 1366, 1440, 1536, 1600, 1920)
MOBILE_VIEWPORTS: tuple[int, ...] = (320, 360, 375, 390, 393, 412, 414, 430)
LINE_CSS_PX_RANGE: tuple[float, float] = (8.0, 160.0)  # plausible ink-box height of a UI text line
WIDTH_TOL_PX: float = 2.0  # device px


def _viewport_match(width_px: int, dpr: int) -> int | None:
    for vw in (*MOBILE_VIEWPORTS, *DESKTOP_VIEWPORTS):
        if abs(width_px - vw * dpr) <= WIDTH_TOL_PX:
            return vw
    return None


def guess_dpr(width_px: int, line_heights_px: Sequence[float] = ()) -> DprGuess | None:
    """Guess the DPR of a screenshot ``width_px`` device px wide.

    ``line_heights_px`` are the detected text-line box heights in device px. Candidates (2x, 3x,
    then 1x) must match a common viewport width within ``WIDTH_TOL_PX`` and keep the median line
    height inside ``LINE_CSS_PX_RANGE`` css px. A 1x guess needs a viewport match too: an arbitrary
    crop gives no guess.
    """
    med = sorted(line_heights_px)[len(line_heights_px) // 2] if line_heights_px else None
    for dpr in (2, 3, 1):
        vw = _viewport_match(width_px, dpr)
        if vw is None:
            continue
        if med is not None and not LINE_CSS_PX_RANGE[0] <= med / dpr <= LINE_CSS_PX_RANGE[1]:
            continue
        return DprGuess(
            dpr=float(dpr), reason=f"{width_px} px wide = {dpr}x {vw} css px", width_px=width_px
        )
    return None
