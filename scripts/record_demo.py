"""Record the README demo (GIF + MP4): screenshot in, region select, analysis trace, result, Copy CSS.

Runs a real analysis against a local engine, so it needs the API and the UI dev server, plus ``ffmpeg``:

    typetrace serve --port 8766
    cd ui && TT_API=http://127.0.0.1:8766 TT_UI_PORT=5174 npm run dev
    uv run --no-sync python scripts/record_demo.py --ui http://127.0.0.1:5174

Storyboard (about 15 s after editing): upload page, drop ``ui/fixtures/saas-hero/screenshot.png``, pick the
headline region, the analysis trace, the result (overlay aligning, verdict, parameters with ranges), Copy CSS.
The engine's waiting time is sped up (``--wait-speed``) so the clip fits; every other phase is real time.
Writes ``docs/media/demo.gif`` (1200 px wide, 12 fps, looping, under 8 MB) and ``docs/media/demo.mp4``.
Nothing is uploaded anywhere.
"""

from __future__ import annotations

import argparse
import base64
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
W, H = 1280, 760

CURSOR_JS = """
(() => {
  if (document.getElementById('__cur')) return;
  const c = document.createElement('div'); c.id = '__cur';
  c.style.cssText = 'position:fixed;z-index:2147483647;width:18px;height:18px;border-radius:50%;' +
    'background:rgba(17,19,23,.82);border:2px solid #fff;box-shadow:0 1px 6px rgba(0,0,0,.45);' +
    'pointer-events:none;left:-40px;top:-40px;transform:translate(-50%,-50%);transition:transform .08s';
  document.documentElement.appendChild(c);
  addEventListener('mousemove', e => { c.style.left = e.clientX + 'px'; c.style.top = e.clientY + 'px'; }, true);
  addEventListener('mousedown', () => c.style.transform = 'translate(-50%,-50%) scale(.7)', true);
  addEventListener('mouseup', () => c.style.transform = 'translate(-50%,-50%) scale(1)', true);
})();
"""


def glide(page: Page, locator_or_xy: object, steps: int = 10) -> None:
    """Move the (visible) cursor to the centre of an element in small steps."""
    if isinstance(locator_or_xy, tuple):
        x, y = locator_or_xy
    else:
        box = locator_or_xy.bounding_box()  # type: ignore[attr-defined]
        assert box is not None
        x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(x, y, steps=steps)


def drop_file(page: Page, selector: str, path: Path) -> None:
    """Dispatch a real drag-and-drop of ``path`` onto the drop zone."""
    b64 = base64.b64encode(path.read_bytes()).decode()
    page.evaluate(
        """async ([sel, b64, name]) => {
          const bin = Uint8Array.from(atob(b64), c => c.charCodeAt(0));
          const dt = new DataTransfer(); dt.items.add(new File([bin], name, {type: 'image/png'}));
          const el = document.querySelector(sel);
          const fire = t => el.dispatchEvent(new DragEvent(t, {bubbles: true, cancelable: true, dataTransfer: dt}));
          fire('dragenter'); fire('dragover');
          await new Promise(r => setTimeout(r, 700));  // the zone shows its dragging state
          fire('drop');
        }""",
        [selector, b64, path.name],
    )


def fresh_copy(src: Path, dst: Path) -> Path:
    """Same pixels, new bytes: the API reuses a finished run for an identical request, which would skip
    the analysis trace the clip is meant to show."""
    from PIL import Image, PngImagePlugin

    meta = PngImagePlugin.PngInfo()
    meta.add_text("recorded", str(time.time_ns()))
    Image.open(src).save(dst, pnginfo=meta)
    return dst


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ui", default="http://127.0.0.1:5174")
    ap.add_argument("--sample", type=Path, default=ROOT / "ui/fixtures/saas-hero/screenshot.png")
    ap.add_argument("--out", type=Path, default=ROOT / "docs/media/demo.gif")
    ap.add_argument("--mp4", type=Path, default=ROOT / "docs/media/demo.mp4")
    ap.add_argument("--width", type=int, default=1200)
    ap.add_argument("--fps", type=int, default=12)
    ap.add_argument(
        "--wait-target-s",
        type=float,
        default=3.0,
        help="seconds the engine run takes on screen after the first 1.2 s",
    )
    ap.add_argument("--colors", type=int, default=64)
    ap.add_argument(
        "--dither", default="bayer:bayer_scale=5", help="ffmpeg paletteuse dither option"
    )
    ap.add_argument(
        "--from-raw", type=Path, help="re-encode a kept raw.webm (with marks.txt) without recording"
    )
    ap.add_argument("--keep", type=Path, help="also keep the raw webm and the marks here")
    a = ap.parse_args()
    if shutil.which("ffmpeg") is None:
        raise SystemExit("ffmpeg not found")
    a.out.parent.mkdir(parents=True, exist_ok=True)
    marks: dict[str, float] = {}
    if a.from_raw:
        marks = {
            k: float(v)
            for k, v in (
                ln.split() for ln in (a.from_raw.parent / "marks.txt").read_text().splitlines()
            )
        }
        with tempfile.TemporaryDirectory() as tmp:
            edit(a.from_raw, marks, a, Path(tmp))
        print(f"wrote {a.out} ({a.out.stat().st_size / 1e6:.1f} MB) and {a.mp4}")
        return
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        browser = pw.chromium.launch()
        ctx = browser.new_context(
            viewport={"width": W, "height": H},
            record_video_dir=tmp,
            record_video_size={"width": W, "height": H},
        )
        page = ctx.new_page()
        t0 = time.monotonic()

        def mark(name: str) -> None:
            marks[name] = time.monotonic() - t0

        page.goto(f"{a.ui}/upload")
        page.evaluate(CURSOR_JS)
        page.mouse.move(900, 600)
        page.wait_for_timeout(600)
        # 1. drop the screenshot on the upload page
        mark("drop")
        glide(page, (640, 400))
        drop_file(page, "#dropZone", fresh_copy(a.sample, Path(tmp) / "screenshot.png"))
        mark("dropped")
        page.get_by_test_id("analyse").wait_for(state="visible", timeout=60_000)
        mark("ready")
        page.wait_for_timeout(350)
        glide(page, page.get_by_test_id("analyse"))
        page.wait_for_timeout(250)
        page.get_by_test_id("analyse").click()
        # 2. select the text region
        mark("regions")
        page.get_by_text("Analyse selected").first.wait_for(timeout=60_000)
        mark("regions_ready")
        page.wait_for_timeout(350)
        only_c = page.get_by_text("Only style C")
        glide(page, only_c)
        page.wait_for_timeout(250)
        only_c.click()
        page.wait_for_timeout(400)
        go = page.get_by_text("Analyse selected").first
        glide(page, go)
        page.wait_for_timeout(250)
        go.click()
        # 3. the analysis trace
        mark("trace")
        page.get_by_test_id("result").wait_for(state="visible", timeout=180_000)
        mark("result")
        page.wait_for_timeout(900)  # verdict and parameters
        # sweep the original/reconstruction slider: the glyphs line up edge for edge
        grip = page.locator(".glass-pill").filter(has_text="↔").first
        glide(page, grip)
        box = grip.bounding_box()
        assert box is not None
        gx, gy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        page.mouse.down()
        page.mouse.move(gx - 330, gy, steps=18)
        page.mouse.move(gx + 300, gy, steps=30)
        page.mouse.move(gx, gy, steps=14)
        page.mouse.up()
        page.wait_for_timeout(400)
        # 5. Copy CSS
        mark("copy")
        btn = page.get_by_role("button", name="Copy", exact=True).first
        btn.scroll_into_view_if_needed()
        page.wait_for_timeout(500)
        glide(page, btn)
        page.wait_for_timeout(300)
        btn.click()
        page.wait_for_timeout(1500)
        if a.keep:
            page.screenshot(path=str(a.keep / "end.png"))
        mark("end")
        ctx.close()
        browser.close()
        video = next(Path(tmp).glob("*.webm"))
        if a.keep:
            a.keep.mkdir(parents=True, exist_ok=True)
            shutil.copy(video, a.keep / "raw.webm")
            (a.keep / "marks.txt").write_text("\n".join(f"{k} {v:.2f}" for k, v in marks.items()))
        edit(video, marks, a, Path(tmp))
    print(f"wrote {a.out} ({a.out.stat().st_size / 1e6:.1f} MB) and {a.mp4}")


def edit(video: Path, m: dict[str, float], a: argparse.Namespace, tmp: Path) -> None:
    """Trim the dead start and speed up the engine's waiting phases; everything else stays real time.

    Compressed phases (engine busy): upload detection, region detection and the analysis itself.
    """
    trace_real = 1.2  # the first seconds of the trace play in real time
    seg: list[tuple[float, float, float]] = []  # (start, end, target seconds or 0 = real time)
    seg.append((max(m["drop"] - 0.4, 0.0), m["dropped"] + 0.2, 0))
    seg.append((m["dropped"] + 0.2, m["ready"], 0.6))
    seg.append((m["ready"], m["regions"] + 0.3, 0))
    seg.append((m["regions"] + 0.3, m["regions_ready"], 0.8))
    seg.append((m["regions_ready"], m["trace"] + trace_real, 0))
    seg.append((m["trace"] + trace_real, m["result"], a.wait_target_s))
    seg.append((m["result"], m["end"], 0))
    parts = []
    speeds = []
    for i, (s, e, tgt) in enumerate(seg):
        sp = 1.0 if tgt == 0 else max((e - s) / tgt, 1.0)
        speeds.append(sp)
        parts.append(f"[0:v]trim=start={s:.3f}:end={e:.3f},setpts=(PTS-STARTPTS)/{sp:.4f}[v{i}]")
    cat = "".join(f"[v{i}]" for i in range(len(seg))) + f"concat=n={len(seg)}:v=1:a=0[c]"
    base = f"{';'.join(parts)};{cat};[c]fps={a.fps},scale={a.width}:-2:flags=lanczos"
    pal = tmp / "pal.png"
    run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(video),
            "-filter_complex",
            f"{base},palettegen=max_colors={a.colors}:stats_mode=diff[p]",
            "-map",
            "[p]",
            str(pal),
        ]
    )
    run(
        ["ffmpeg", "-y", "-i", str(video), "-i", str(pal), "-filter_complex",
         f"{base}[x];[x][1:v]paletteuse=dither={a.dither}:diff_mode=rectangle[g]", "-map", "[g]", "-loop", "0", str(a.out)]
    )  # fmt: skip
    run(
        ["ffmpeg", "-y", "-i", str(video), "-filter_complex", f"{base}[o]", "-map", "[o]", "-r", "30", "-c:v", "libx264",
         "-pix_fmt", "yuv420p", "-crf", "20", "-movflags", "+faststart", str(a.mp4)]
    )  # fmt: skip
    total = sum((e - s) / sp for (s, e, _), sp in zip(seg, speeds, strict=True))
    print(f"clip {total:.1f}s, speed-ups x{[round(x, 1) for x in speeds]}")


def run(cmd: list[str]) -> None:
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(r.stderr[-1500:])


if __name__ == "__main__":
    main()
