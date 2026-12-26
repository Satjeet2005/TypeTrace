"""Ground-truth text renders from headless Chromium (Playwright).

One page per (font, DPR) loads the font via ``@font-face`` from a local file; samples are set
by mutating a single element and screenshotting it. Black on white; the returned crop is the
tight ink bounding box as ``(H, W) float32`` coverage in [0, 1] (``1 - gray/255``).
"""

from __future__ import annotations

import logging
import math
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from types import TracebackType
from typing import Literal

import cv2
import numpy as np
from numpy.typing import NDArray
from playwright.sync_api import Browser, Page, Playwright, sync_playwright

from typetrace.errors import ParityError
from typetrace.fonts.loader import FontInfo

FontRenderHinting = Literal["none", "slight", "medium", "full"]

log = logging.getLogger(__name__)

_HTML = """<!doctype html><html><head><meta charset="utf-8"><style>
@font-face {{ font-family: "TT"; src: url("{url}"); font-weight: {wrange}; }}
html, body {{ margin: 0; background: #fff; }}
#t {{ position: absolute; left: 24px; top: 24px; white-space: pre; color: #000;
      font-family: "TT"; line-height: normal; font-kerning: normal;
      font-variant-ligatures: common-ligatures; text-rendering: auto; }}
</style></head><body><div id="t">x</div></body></html>"""


@dataclass(frozen=True)
class ChromiumCrop:
    """A tight crop: ``coverage`` is ``(H, W) float32``; ``origin_px`` is the crop's top-left in
    device pixels relative to the text element's top-left (so it encodes ink offset). ``hinting`` records the Chromium flag."""

    coverage: NDArray[np.float32]
    origin_px: tuple[int, int]
    hinting: FontRenderHinting  # label: the Chromium flag this crop was rendered with


class ChromiumRenderer:
    """Context manager owning a Playwright Chromium instance."""

    def __init__(
        self,
        hinting: FontRenderHinting,
        executable_path: str | None = None,
    ) -> None:
        """``hinting`` is REQUIRED: the ``--font-render-hinting`` flag. Playwright's implicit
        default (``full``) is never a valid reference. ``executable_path`` (or env
        ``TT_CHROMIUM_PATH``) overrides Playwright's own build."""
        if hinting not in ("none", "slight", "medium", "full"):
            raise ParityError(f"invalid font-render-hinting {hinting!r}")
        self.hinting: FontRenderHinting = hinting
        self._args = ["--disable-lcd-text", f"--font-render-hinting={hinting}"]
        self._exe = executable_path or os.environ.get("TT_CHROMIUM_PATH")
        self._pw: Playwright | None = None
        self._browser: Browser | None = None
        self._pages: dict[tuple[str, float], Page] = {}
        self._contexts: dict[float, object] = {}
        self._tmp = tempfile.TemporaryDirectory(prefix="tt_chromium_")

    def __enter__(self) -> ChromiumRenderer:
        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch(args=self._args, executable_path=self._exe)
        return self

    def __exit__(
        self, et: type[BaseException] | None, ev: BaseException | None, tb: TracebackType | None
    ) -> None:
        if self._browser:
            self._browser.close()
        if self._pw:
            self._pw.stop()
        self._tmp.cleanup()

    def _page(self, font: FontInfo, dpr: float) -> Page:
        key = (str(font.path), dpr)
        page = self._pages.get(key)
        if page is not None:
            return page
        if self._browser is None:
            raise ParityError("ChromiumRenderer used outside its context manager")
        wght = font.axis("wght")
        wrange = f"{wght.min:g} {wght.max:g}" if wght else "normal"
        html_path = Path(self._tmp.name) / f"p{len(self._pages)}.html"
        html_path.write_text(
            _HTML.format(url=font.path.resolve().as_uri(), wrange=wrange), encoding="utf-8"
        )
        ctx = self._browser.new_context(
            device_scale_factor=dpr, viewport={"width": 3600, "height": 400}
        )
        page = ctx.new_page()
        page.goto(html_path.as_uri())
        page.evaluate("document.fonts.load('16px TT').then(() => document.fonts.ready)")
        self._pages[key] = page
        return page

    def render(
        self,
        font: FontInfo,
        text: str,
        size_css_px: float,
        weight: float | None,
        letter_spacing_css_px: float,
        dpr: float,
    ) -> ChromiumCrop:
        """Render ``text`` and return the tight ink crop in device pixels."""
        page = self._page(font, dpr)
        rect = page.evaluate(
            """([text, size, weight, ls]) => {
                const el = document.getElementById('t');
                el.textContent = text;
                el.style.fontSize = size + 'px';
                el.style.fontWeight = weight === null ? 'normal' : String(weight);
                el.style.letterSpacing = ls + 'px';
                const r = el.getBoundingClientRect();
                return [r.left, r.top, r.right, r.bottom];
            }""",
            [text, size_css_px, weight, letter_spacing_css_px],
        )
        clip = {
            "x": 0,
            "y": 0,
            "width": min(3600, math.ceil(rect[2]) + 24),
            "height": min(400, math.ceil(rect[3]) + 24),
        }
        png = page.screenshot(clip=clip, type="png")
        img = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_GRAYSCALE)
        cov = (1.0 - img.astype(np.float32) / 255.0).astype(np.float32)
        ys, xs = np.nonzero(cov > 0)
        if ys.size == 0:
            raise ParityError(f"Chromium rendered no ink for {text!r}")
        y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
        ox, oy = round(rect[0] * dpr), round(rect[1] * dpr)
        return ChromiumCrop(
            np.ascontiguousarray(cov[y0:y1, x0:x1]), (int(x0 - ox), int(y0 - oy)), self.hinting
        )
