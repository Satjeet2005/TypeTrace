# ruff: noqa: RUF001, B023  (non-Latin sample strings are the point; closures run immediately)
"""Measure Tesseract-OSD script detection on Chromium renders (Latin false positives, non-Latin recall).

Renders lines in several Noto/system fonts, sizes and DPRs, runs ``osd_script`` on each ink crop and
prints per-script recall and the Latin false-positive rate. Usage:
``uv run --no-sync python scripts/experiments/osd_script.py``.
"""

from __future__ import annotations

import cv2
import numpy as np
from playwright.sync_api import sync_playwright

from typetrace.config import default_config
from typetrace.text.osd import osd_script

LATIN = [
    "Ideas into reality.",
    "Team",
    "$29",
    "Messages",
    "Inbox",
    "Welcome back, Sam",
    "Archive",
    "Now with team workspaces",
    "Quarterly report",
    "Sign in",
    "Pricing",
    "Get started free",
    "Unlimited projects",
    "Sent",
    "Settings",
    "Dashboard",
    "Priority support",
    "OK",
    "Cancel order",
]
OTHER = {
    "Cyrillic": (
        "Noto Sans",
        ["Идеи становятся реальностью", "Привет", "Настройки", "Войти в аккаунт", "Цены"],
    ),
    "Greek": (
        "Noto Sans",
        ["Οι ιδέες γίνονται πραγματικότητα", "Ρυθμίσεις", "Καλώς ήρθατε", "Τιμές"],
    ),
    "Arabic": ("Noto Sans Arabic", ["الأفكار تصبح حقيقة", "الإعدادات", "مرحبا بك", "تسجيل الدخول"]),
    "Japanese": ("Noto Sans CJK JP", ["アイデアを現実に変える", "設定", "ログイン", "料金プラン"]),
}
FONTS = ["Noto Sans", "Noto Serif", "Noto Sans Mono"]


def crop(png: bytes) -> np.ndarray:
    im = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_GRAYSCALE)
    ys, xs = np.where(im < 200)
    return np.asarray(im[max(0, ys.min() - 3) : ys.max() + 4, max(0, xs.min() - 3) : xs.max() + 4])


def main() -> None:
    cfg = default_config()
    fp = tot = 0
    hits: dict[str, list[int]] = {k: [0, 0] for k in OTHER}
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--font-render-hinting=none"])
        for dpr in (1, 2):
            pg = b.new_page(viewport={"width": 900, "height": 100}, device_scale_factor=dpr)
            for size in (16, 24, 40):

                def shot(font: str, text: str, weight: int) -> np.ndarray:
                    pg.set_content(
                        f'<body style="margin:0;background:#fff"><div style="font:{weight} {size}px \'{font}\';padding:20px;color:#111">{text}</div>'
                    )
                    return crop(pg.screenshot())

                for font in FONTS:
                    for t in LATIN:
                        got = osd_script(shot(font, t, 400), cfg)
                        tot += 1
                        fp += got is not None
                        if got:
                            print("FALSE POSITIVE", font, size, dpr, repr(t), got)
                for name, (font, texts) in OTHER.items():
                    for t in texts:
                        got = osd_script(shot(font, t, 400), cfg)
                        hits[name][1] += 1
                        hits[name][0] += got == name
    print(f"Latin false positives: {fp}/{tot}")
    for k, (h, n) in hits.items():
        print(f"{k}: {h}/{n}")


if __name__ == "__main__":
    main()
