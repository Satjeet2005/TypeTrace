"""Script check for detected text: the engine supports Latin only."""

from __future__ import annotations


def is_latin_text(text: str) -> bool:
    """True if every letter of ``text`` is Latin (digits, punctuation and symbols are neutral)."""
    return all(
        not (ch.isalpha() and ord(ch) > 0x024F and not 0x1E00 <= ord(ch) <= 0x1EFF) for ch in text
    )
