"""Record the README demo GIF: screenshot in, overlay fit animation, CSS out.

Needs the API (`typetrace serve`, port 8765) and the UI (`cd ui && npm run dev`, port 5173) running,
plus `ffmpeg`. Writes `docs/media/demo.gif` (about 800 px wide). Nothing is uploaded anywhere.

    uv run --no-sync python scripts/record_demo.py [--ui http://127.0.0.1:5173] [--sample ui/fixtures/hero/screenshot.png]
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ui", default="http://127.0.0.1:5173")
    ap.add_argument("--sample", type=Path, default=ROOT / "ui/fixtures/hero/screenshot.png")
    ap.add_argument("--out", type=Path, default=ROOT / "docs/media/demo.gif")
    ap.add_argument("--wait-s", type=float, default=25.0, help="time to let the analysis run")
    a = ap.parse_args()
    if shutil.which("ffmpeg") is None:
        raise SystemExit("ffmpeg not found")
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        browser = pw.chromium.launch()
        ctx = browser.new_context(
            viewport={"width": 1280, "height": 760}, record_video_dir=tmp,
            record_video_size={"width": 1280, "height": 760},
        )  # fmt: skip
        page = ctx.new_page()
        page.goto(f"{a.ui}/upload")
        page.wait_for_timeout(800)
        page.set_input_files("input[type=file]", str(a.sample))
        page.wait_for_timeout(2500)  # region select
        page.get_by_role("button", name="Analyse", exact=False).first.click()
        page.wait_for_timeout(int(a.wait_s * 1000))  # fit animation, then the result with CSS
        ctx.close()
        browser.close()
        video = next(Path(tmp).glob("*.webm"))
        pal = Path(tmp) / "pal.png"
        vf = "fps=12,scale=800:-1:flags=lanczos"
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(video), "-vf", f"{vf},palettegen", str(pal)],
            check=True, capture_output=True,
        )  # fmt: skip
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(video), "-i", str(pal), "-lavfi", f"{vf}[x];[x][1:v]paletteuse",
             str(a.out)],
            check=True, capture_output=True,
        )  # fmt: skip
    print(f"wrote {a.out}")


if __name__ == "__main__":
    main()
