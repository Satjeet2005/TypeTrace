"""Script check for detected text: the engine supports Latin only."""

from __future__ import annotations


def is_latin_text(text: str) -> bool:
    """True if every letter of ``text`` is Latin (digits, punctuation and symbols are neutral)."""
    return all(
        not (ch.isalpha() and ord(ch) > 0x024F and not 0x1E00 <= ord(ch) <= 0x1EFF) for ch in text
    )


_NAMED = {
    "HIRAGANA": "Japanese",
    "KATAKANA": "Japanese",
    "HANGUL": "Korean",
    "CJK": "CJK ideographs",
}


def script_name(text: str) -> str:
    """Display name of the first non-Latin script in ``text``, else ``"Latin"``.

    Taken from the Unicode character name. Examples: Cyrillic text -> ``"Cyrillic"``, hiragana ->
    ``"Japanese"``, ``"abc"`` -> ``"Latin"``.
    """
    import unicodedata

    for ch in text:
        if ch.isalpha() and ord(ch) > 0x024F and not 0x1E00 <= ord(ch) <= 0x1EFF:
            word = unicodedata.name(ch, "UNKNOWN").split()[0]
            return _NAMED.get(word, word.title())
    return "Latin"
