"""Rendering profiles for capture: DPR x viewport x Chromium hinting flag."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Profile:
    name: str
    dpr: int
    width: int
    height: int
    mobile: bool
    hinting: str  # --font-render-hinting value, always explicit


PROFILES: tuple[Profile, ...] = (
    Profile("d1-none", 1, 1366, 900, False, "none"),
    Profile("d1-slight", 1, 1366, 900, False, "slight"),
    Profile("d2-none", 2, 1440, 900, False, "none"),
    Profile("d2-slight", 2, 1440, 900, False, "slight"),
    Profile("d3-none", 3, 1280, 800, False, "none"),
    Profile("d3-slight", 3, 1280, 800, False, "slight"),
    Profile("m2-none", 2, 390, 844, True, "none"),
    Profile("m2-slight", 2, 390, 844, True, "slight"),
    Profile("m3-none", 3, 390, 844, True, "none"),
    Profile("m3-slight", 3, 390, 844, True, "slight"),
)


def profiles_for(page_index: int, k: int = 2) -> list[Profile]:
    """``k`` profiles for the page with this index: a rotation, so every profile gets the same
    number of pages (+-1) and the choice is deterministic."""
    n = len(PROFILES)
    return [PROFILES[(page_index * k + j) % n] for j in range(k)]
