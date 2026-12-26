"""Licence detection (name IDs 13/14 or an accompanying licence file) and acceptance checks."""

from __future__ import annotations

import re
from pathlib import Path

from typetrace.errors import LicenseError

_LICENSE_FILE_PREFIXES = ("OFL", "LICENSE", "LICENCE", "UFL", "COPYING")

# (SPDX id, regex over normalised lowercase text). Order matters.
_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "OFL-1.1",
        re.compile(r"sil open font license,? version 1\.1|scripts\.sil\.org/ofl|openfontlicense"),
    ),
    ("Apache-2.0", re.compile(r"apache license,? version 2\.0|apache\.org/licenses/license-2\.0")),
    (
        "UFL-1.0",
        re.compile(
            r"ubuntu font licen[cs]e,? version 1\.0|ubuntu font licen[cs]e 1\.0"
            r"|ubuntu\.com/legal/terms-and-policies/font-licence"
        ),
    ),
)


def classify_license_text(text: str) -> str | None:
    """Map free licence text to an SPDX identifier, or ``None`` if unrecognised."""
    norm = re.sub(r"\s+", " ", text.lower())
    for spdx, pat in _PATTERNS:
        if pat.search(norm):
            return spdx
    return None


def find_license_files(font_path: Path) -> list[Path]:
    """Licence files next to the font, those naming the font's family token first."""
    files = sorted(
        p
        for p in font_path.parent.iterdir()
        if p.is_file() and p.name.upper().startswith(_LICENSE_FILE_PREFIXES)
    )
    token = re.split(r"[-_\[ .]", font_path.stem)[0].lower()
    return sorted(files, key=lambda p: (token not in p.name.lower(), p.name))


def detect_license(font_path: Path, name_texts: list[str]) -> str | None:
    """Detect the SPDX licence id for a font.

    ``name_texts`` are the font's name-table strings for IDs 13 (licence description) and
    14 (licence URL). The name table wins; a sibling licence file is the fallback.
    """
    for text in name_texts:
        spdx = classify_license_text(text)
        if spdx:
            return spdx
    for lic in find_license_files(font_path):
        try:
            spdx = classify_license_text(lic.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            continue
        if spdx:
            return spdx
    return None


def require_accepted_license(spdx: str | None, accepted: tuple[str, ...], font: str) -> str:
    """Return ``spdx`` if accepted, else raise :class:`LicenseError`."""
    if spdx is None:
        raise LicenseError(f"{font}: no recognisable licence (name IDs 13/14 or licence file)")
    if spdx not in accepted:
        raise LicenseError(
            f"{font}: licence {spdx} is not accepted (allowed: {', '.join(accepted)})"
        )
    return spdx
