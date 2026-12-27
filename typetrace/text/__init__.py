"""Text detection, OCR adapters and line metrics."""

from typetrace.text.metrics import measure_line
from typetrace.text.ocr import OcrBackend, TesseractOcr, read_line

__all__ = ["OcrBackend", "TesseractOcr", "measure_line", "read_line"]
