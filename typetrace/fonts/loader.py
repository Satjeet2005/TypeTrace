"""Load a font file with fontTools and expose the metadata the engine needs."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fontTools.ttLib import TTFont, TTLibError

from typetrace.config import Config, default_config
from typetrace.errors import FontLoadError
from typetrace.fonts.licenses import detect_license, require_accepted_license


@dataclass(frozen=True)
class Axis:
    """A variable axis: ``tag`` with ``min <= default <= max`` (design-space units)."""

    tag: str
    min: float
    default: float
    max: float


@dataclass(frozen=True)
class FontInfo:
    """Immutable font metadata. All metrics are in font units unless suffixed otherwise."""

    path: Path
    family: str
    style: str
    units_per_em: int
    sx_height: int
    s_cap_height: int
    os2_ascender: int  # sTypoAscender
    os2_descender: int  # sTypoDescender (negative)
    hhea_ascender: int
    hhea_descender: int  # negative
    os2_weight_class: int
    axes: tuple[Axis, ...]
    codepoints: frozenset[int]
    license: str | None

    @property
    def is_variable(self) -> bool:
        return bool(self.axes)

    def axis(self, tag: str) -> Axis | None:
        """The axis with ``tag``, or ``None``."""
        for a in self.axes:
            if a.tag == tag:
                return a
        return None

    @property
    def font_id(self) -> str:
        return self.path.name

    def covers(self, text: str) -> bool:
        """True when every character of ``text`` has a cmap entry."""
        return all(ord(c) in self.codepoints for c in text)


def _name(font: TTFont, ids: tuple[int, ...], default: str) -> str:
    table = font["name"]
    for i in ids:
        rec = table.getName(i, 3, 1, 0x409) or table.getName(i, 1, 0, 0)
        if rec is not None:
            return str(rec.toUnicode())
    return default


def load_font_info(
    path: str | Path, *, check_license: bool = True, config: Config | None = None
) -> FontInfo:
    """Parse ``path`` and return its metadata.

    Raises :class:`FontLoadError` if the file cannot be parsed and
    :class:`LicenseError` if ``check_license`` and the licence is missing or not accepted.
    """
    p = Path(path)
    cfg = config or default_config()
    try:
        font = TTFont(p, lazy=True)
        head: Any = font["head"]
        os2: Any = font["OS/2"]
        hhea: Any = font["hhea"]
        names = font["name"]
        cmap = font.getBestCmap() or {}
    except (OSError, TTLibError, KeyError) as exc:
        raise FontLoadError(f"cannot read font {p}: {exc}") from exc

    family = _name(font, (16, 1), p.stem)
    style = _name(font, (17, 2), "Regular")
    upem = int(head.unitsPerEm)

    axes: tuple[Axis, ...] = ()
    if "fvar" in font:
        axes = tuple(
            Axis(a.axisTag, float(a.minValue), float(a.defaultValue), float(a.maxValue))
            for a in font["fvar"].axes
        )

    sx = int(getattr(os2, "sxHeight", 0) or 0)
    cap = int(getattr(os2, "sCapHeight", 0) or 0)

    spdx = detect_license(p, [rec.toUnicode() for rec in names.names if rec.nameID in (13, 14)])
    if check_license:
        require_accepted_license(spdx, cfg.licenses.accepted, p.name)

    return FontInfo(
        path=p,
        family=family,
        style=style,
        units_per_em=upem,
        sx_height=sx,
        s_cap_height=cap,
        os2_ascender=int(os2.sTypoAscender),
        os2_descender=int(os2.sTypoDescender),
        hhea_ascender=int(hhea.ascent),
        hhea_descender=int(hhea.descent),
        os2_weight_class=int(os2.usWeightClass),
        axes=axes,
        codepoints=frozenset(cmap),
        license=spdx,
    )
