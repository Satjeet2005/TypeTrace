"""Custom exceptions. Every engine failure raises a subclass of ``TypeTraceError``."""


class TypeTraceError(Exception):
    """Base class for all TypeTrace errors."""


class FontLoadError(TypeTraceError):
    """A font file could not be read or parsed."""


class LicenseError(TypeTraceError):
    """A font's licence is missing or not one of the accepted licences."""


class RenderError(TypeTraceError):
    """Text could not be shaped or rasterised."""


class UnsupportedGlyphError(RenderError):
    """The font has no glyph for a requested character."""


class ConfigError(TypeTraceError):
    """Configuration is missing or invalid."""


class ParityError(TypeTraceError):
    """The Chromium ground-truth harness failed."""
