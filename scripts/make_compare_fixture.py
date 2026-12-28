"""Compare-mode fixture: a design page and a build page with deliberate style differences, run
through the real engine (``service.compare``). Output: ``ui/fixtures/compare/``.

Usage: ``.venv/bin/python scripts/make_compare_fixture.py``. Nothing is hand-written: the pairing,
statuses, fixes and evidence are the engine's.
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_ui_fixtures import face, screenshot

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "ui" / "fixtures" / "compare"
FACES = face("Inter", "inter", "Inter[opsz,wght].ttf") + face(
    "Manrope", "manrope", "Manrope[wght].ttf", "200 800"
)

DESIGN = """<div style="padding:48px 56px;width:760px">
<h1 style="font:700 40px/1.1 Inter;letter-spacing:-0.02em;margin:0 0 14px">Ship software your customers trust</h1>
<p style="font:400 18px/1.4 Inter;color:#444;margin:0 0 22px">Plan, build and release from one place.</p>
<span style="display:inline-block;background:#111;color:#fff;font:600 16px Inter;padding:12px 20px;border-radius:8px">Start free trial</span></div>"""
BUILD = """<div style="padding:48px 56px;width:760px">
<h1 style="font:600 38px/1.1 Manrope;letter-spacing:0;margin:0 0 14px">Ship software your customers trust</h1>
<p style="font:400 18px/1.4 Inter;color:#444;margin:0 0 22px">Plan, build and release from one place.</p>
<span style="display:inline-block;background:#111;color:#fff;font:600 16px Inter;padding:12px 20px;border-radius:8px">Start free trial</span>
<p style="font:500 13px Inter;margin:22px 0 0;color:#777">Beta program open</p></div>"""


def main() -> None:
    from typetrace.api import service
    from typetrace.models import RegionResult
    from typetrace.output.store import RunStore
    from typetrace.pipeline import Engine

    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    for name, body, h in (("design", DESIGN, 300), ("build", BUILD, 340)):
        screenshot(
            name, {"dpr": 2, "size": (880, h), "css": FACES, "body": body}, OUT / f"{name}.png"
        )
    engine = Engine(workers=0)
    try:
        with tempfile.TemporaryDirectory() as td:
            store = RunStore(Path(td))
            d = service.detect(engine, store, (OUT / "design.png").read_bytes())
            b = service.detect(engine, store, (OUT / "build.png").read_bytes())
            resp = service.compare(engine, store, d, b, 2.0, 2.0)

            def keep(r: RegionResult | None, tag: str) -> RegionResult | None:
                if r is None:
                    return None
                ev = r.evidence.model_dump()
                new: dict[str, str | None] = {}
                for k, v in ev.items():
                    if v and k.endswith("_png"):
                        dest = f"{tag}-{Path(v).name}"
                        shutil.copy(v, OUT / dest)
                        new[k] = dest
                    else:
                        new[k] = None if k == "trace_jsonl" else v
                return r.model_copy(update={"evidence": r.evidence.model_copy(update=new)})

            pairs = [
                p.model_copy(
                    update={
                        "design": keep(p.design, f"pair{p.index:02d}-design"),
                        "build": keep(p.build, f"pair{p.index:02d}-build"),
                    }
                )
                for p in resp.pairs
            ]
            resp = resp.model_copy(update={"pairs": pairs})
        (OUT / "response.json").write_text(resp.model_dump_json(indent=1))
        (OUT / "sizes.json").write_text(
            json.dumps(
                {
                    "design": {"w": d.width_px, "h": d.height_px},
                    "build": {"w": b.width_px, "h": b.height_px},
                }
            )
        )
        for p in resp.pairs:
            print(p.index, p.status, repr(p.design_text), repr(p.build_text), len(p.fixes))
        print(resp.summary)
    finally:
        engine.close()


if __name__ == "__main__":
    main()
