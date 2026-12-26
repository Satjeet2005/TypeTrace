"""Size-bounded LRU cache of rasterised glyph bitmaps."""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray


@dataclass(frozen=True)
class GlyphBitmap:
    """A rasterised glyph. ``coverage`` is ``(h, w) float32`` in [0, 1].

    ``left``/``top`` are pixel offsets of the bitmap's top-left corner relative to the glyph
    origin (``top`` is positive upwards, as in FreeType).
    """

    coverage: NDArray[np.float32]
    left: int
    top: int


GlyphKey = tuple[str, float, tuple[tuple[str, float], ...], str, int, int, int]
"""(font path, size_px, axis coords, hinting, glyph id, sub-pixel x bucket, sub-pixel y bucket)."""


class GlyphCache:
    """LRU cache with a hard ``max_size`` (entries)."""

    def __init__(self, max_size: int) -> None:
        self._max = max_size
        self._items: OrderedDict[GlyphKey, GlyphBitmap] = OrderedDict()
        self.hits = 0
        self.misses = 0

    def get(self, key: GlyphKey) -> GlyphBitmap | None:
        item = self._items.get(key)
        if item is None:
            self.misses += 1
            return None
        self.hits += 1
        self._items.move_to_end(key)
        return item

    def put(self, key: GlyphKey, value: GlyphBitmap) -> None:
        self._items[key] = value
        self._items.move_to_end(key)
        while len(self._items) > self._max:
            self._items.popitem(last=False)

    def __len__(self) -> int:
        return len(self._items)

    def clear(self) -> None:
        self._items.clear()
        self.hits = self.misses = 0
