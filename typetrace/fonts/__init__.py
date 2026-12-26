"""Font corpus loading, fontTools metadata and licence checks."""

from typetrace.fonts.licenses import detect_license, require_accepted_license
from typetrace.fonts.loader import Axis, FontInfo, load_font_info

__all__ = ["Axis", "FontInfo", "detect_license", "load_font_info", "require_accepted_license"]
