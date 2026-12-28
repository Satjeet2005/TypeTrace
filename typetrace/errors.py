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


class ImageLoadError(TypeTraceError):
    """An image could not be read, decoded or cropped."""


class ColorEstimationError(TypeTraceError):
    """Foreground/background colours could not be separated (e.g. a flat image)."""


class OcrError(TypeTraceError):
    """The OCR backend failed or is unavailable."""


class MetricsError(TypeTraceError):
    """Line metrics could not be measured (e.g. no ink)."""


class IndexError_(TypeTraceError):
    """The font index is missing, corrupt, or could not be built or queried."""


class ModelError(TypeTraceError):
    """The embedding model weights are missing or could not be loaded."""


class FitError(TypeTraceError):
    """The optimiser could not evaluate or fit a candidate (e.g. empty observation)."""


class CancelledError(TypeTraceError):
    """The caller cancelled the analysis (checked between candidates and between fit stages)."""


class UnsupportedScriptError(TypeTraceError):
    """The text is not in a script the engine supports (Latin only)."""
