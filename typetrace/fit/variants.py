"""Text hypotheses for short strings: OCR alternatives, case twins and look-alike characters."""

from __future__ import annotations

from typetrace.config import Config, default_config

CASE_TWINS = set("cosvwxzCOSVWXZ")
CONFUSABLE: dict[str, str] = {"0": "O", "O": "0", "1": "lI", "l": "1I", "I": "l1"}


def text_variants(
    text: str, hypotheses: list[tuple[str, float]] | None = None, config: Config | None = None
) -> list[str]:
    """``text`` first, then OCR hypotheses, case-twin flips and look-alike substitutions.

    Only strings of at most ``variants_max_chars`` characters get variants, capped at
    ``variants_max``. Order: all-twins flipped, single-twin flips, look-alikes.
    """
    sc = (config or default_config()).shortlist
    out = [text]
    if not text or len(text) > sc.variants_max_chars:
        return out
    for h, _ in hypotheses or []:
        if h and h not in out:
            out.append(h)
    twins = [i for i, c in enumerate(text) if c in CASE_TWINS]
    if twins:
        flipped = list(text)
        for i in twins:
            flipped[i] = text[i].swapcase()
        out.append("".join(flipped))
        for i in twins:
            single = text[:i] + text[i].swapcase() + text[i + 1 :]
            out.append(single)
    for i, c in enumerate(text):
        for alt in CONFUSABLE.get(c, ""):
            out.append(text[:i] + alt + text[i + 1 :])
    seen: list[str] = []
    for v in out:
        if v not in seen:
            seen.append(v)
    return seen[: sc.variants_max]
