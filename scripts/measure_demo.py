"""Measure a running TypeTrace demo (local or the Space): health time, analyse latency, guard checks.

    uv run --no-sync python scripts/measure_demo.py http://127.0.0.1:8766 [--guards]

Analyses the first detected line of five UI fixtures (detect + analyze, wall time per request) and prints
the median. ``--guards`` also checks the public-demo limits (5 MB body, 4096 px side, rate limit).
"""

from __future__ import annotations

import argparse
import io
import statistics
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ["hero", "fresh-roboto", "pricing-table", "mobile-nav", "saas-hero"]


def send(c: httpx.Client, path: str, **kw: object) -> tuple[httpx.Response, float]:
    """POST, waiting out the demo's rate limit (429); returns the response and the seconds of the
    successful request only (the wait is not counted)."""
    while True:
        t = time.perf_counter()
        r = c.post(path, **kw)  # type: ignore[arg-type]
        if r.status_code != 429:
            return r, time.perf_counter() - t
        time.sleep(float(r.headers.get("retry-after", "5")))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("base")
    ap.add_argument("--guards", action="store_true")
    a = ap.parse_args()
    c = httpx.Client(base_url=a.base.rstrip("/"), timeout=300, follow_redirects=True)
    t = time.perf_counter()
    h = c.get("/v1/health").json()
    print(f"health {h} in {time.perf_counter() - t:.2f}s")
    times = []
    for name in FIXTURES:
        img = ROOT / "ui/fixtures" / name / "screenshot.png"
        rd, dt = send(c, "/v1/detect", files={"image": (img.name, img.read_bytes(), "image/png")})
        d = rd.json()
        if not d.get("lines"):
            print(f"{name:14s} no text line detected, skipped")
            continue
        line = max(d["lines"], key=lambda ln: ln["bbox_px"]["x1"] - ln["bbox_px"]["x0"])
        body = {
            "upload_id": d["upload_id"],
            "regions": [{"bbox_px": line["bbox_px"], "text": line["ocr"]["text"]}],
        }
        r, at = send(c, "/v1/analyze", json=body)
        best = (r.json()["regions"][0].get("best") or {}).get("family")
        times.append(at)
        print(f"{name:14s} detect {dt:5.1f}s analyze {at:5.1f}s -> {best} ({r.status_code})")
    print(
        f"analyze p50 {statistics.median(times):.2f}s  min {min(times):.2f}  max {max(times):.2f}"
    )
    if a.guards:
        big = b"0" * (6 * 1024 * 1024)
        print(
            "6 MB body ->",
            c.post("/v1/detect", files={"image": ("x.png", big, "image/png")}).status_code,
        )
        from PIL import Image

        buf = io.BytesIO()
        Image.new("RGB", (5000, 40), "white").save(buf, "PNG")
        r = c.post("/v1/detect", files={"image": ("w.png", buf.getvalue(), "image/png")})
        print("5000 px wide ->", r.status_code, r.json().get("message"))
        print("url mode ->", c.post("/v1/context", json={}).status_code)
        codes = [c.get("/v1/health").status_code for _ in range(300)]
        print("rate limit after", codes.index(429) if 429 in codes else "never", "light requests")


if __name__ == "__main__":
    main()
