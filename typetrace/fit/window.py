"""Fit window for long lines: the first words of the line, cut at a verified word gap.

Rendering and scoring a 40-character line costs several times more than a 10-character one and
adds no information about the font. The search therefore runs on a window (prefix words and the
matching observation columns); a final pass re-solves tracking on the whole line.
"""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray

from typetrace.config import Config

Cov = NDArray[np.float32]
INK = 0.08


def _gaps(cov: Cov) -> list[tuple[int, int]]:
    """Runs ``(start, end)`` of empty columns strictly inside the ink extent of ``cov``."""
    cols = (cov > INK).any(axis=0)
    xs = np.nonzero(cols)[0]
    if xs.size == 0:
        return []
    out: list[tuple[int, int]] = []
    start: int | None = None
    for x in range(int(xs[0]), int(xs[-1]) + 1):
        if not cols[x]:
            start = x if start is None else start
        elif start is not None:
            out.append((start, x))
            start = None
    return out


def _word_cuts(cov: Cov, text: str, config: Config) -> tuple[list[str], list[int]] | None:
    """``(words, cuts)`` with one verified cut column per word space, or ``None``."""
    sc = config.search
    if len(text) < sc.window_min_chars or "  " in text or text != text.strip():
        return None
    words = text.split(" ")
    if len(words) < 3:
        return None
    rows = np.nonzero((cov > INK).any(axis=1))[0]
    if rows.size == 0:
        return None
    ink_h = float(rows[-1] - rows[0] + 1)
    gaps = sorted(_gaps(cov), key=lambda g: g[0] - g[1])  # widest first
    need = len(words) - 1
    if len(gaps) < need:
        return None
    chosen, rest = gaps[:need], gaps[need:]
    narrowest = chosen[-1][1] - chosen[-1][0]
    if narrowest < sc.window_gap_rel * ink_h:
        return None
    if rest and narrowest < sc.window_sep_ratio * max(g[1] - g[0] for g in rest):
        return None  # word gaps not clearly wider than letter gaps: the cut would be a guess
    return words, [(g0 + g1) // 2 for g0, g1 in sorted(chosen)]


def choose_window(cov: Cov, text: str, config: Config) -> tuple[str, Cov] | None:
    """``(window_text, window_coverage)`` or ``None`` when the whole line should be fitted.

    ``cov`` is ``(H, W) float32`` in [0, 1]. The window ends at the gap after the first words
    holding at least ``search.window_chars`` characters. It is used only when the widest
    ``len(words) - 1`` gaps of ``cov`` are clearly wider than all other gaps.
    """
    wc = _word_cuts(cov, text, config)
    if wc is None:
        return None
    words, cuts = wc
    m, chars = 0, 0
    while m < len(words) - 1:
        chars += len(words[m]) + (1 if m else 0)
        m += 1
        if chars >= config.search.window_chars:
            break
    if m >= len(words) - 1 and chars < config.search.window_chars:
        return None
    return " ".join(words[:m]), np.ascontiguousarray(cov[:, : cuts[m - 1]])


def choose_windows(cov: Cov, text: str, config: Config, n: int = 3) -> list[tuple[str, Cov]] | None:
    """Up to ``n`` windows spread over the line (start, middle, end); ``None`` if not possible.

    Each window holds whole words with at least ``search.window_chars`` characters and the
    windows do not overlap. At least two windows are needed, otherwise ``None``.
    """
    wc = _word_cuts(cov, text, config)
    if wc is None:
        return None
    words, cuts = wc
    need = config.search.window_chars
    # greedy segmentation of the words into runs of >= need characters
    segs: list[tuple[int, int]] = []  # [first_word, last_word] inclusive
    i = 0
    while i < len(words):
        j, chars = i, len(words[i])
        while chars < need and j + 1 < len(words):
            j += 1
            chars += 1 + len(words[j])
        if chars >= need:
            segs.append((i, j))
        i = j + 1
    if len(segs) < 2:
        return None
    pick = sorted({0, len(segs) // 2, len(segs) - 1}) if n >= 3 else [0, len(segs) - 1]
    width = cov.shape[1]
    out: list[tuple[str, Cov]] = []
    for k in pick:
        f, last = segs[k]
        x0 = 0 if f == 0 else cuts[f - 1]
        x1 = width if last == len(words) - 1 else cuts[last]
        out.append((" ".join(words[f : last + 1]), np.ascontiguousarray(cov[:, x0:x1])))
    return out
