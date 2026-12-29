"""Composes parity pairs (prototype left, React right) into one image per scroll position."""

import sys
from pathlib import Path

from PIL import Image, ImageDraw

d = (
    Path(__file__).resolve().parents[1]
    / "docs/ui/screenshots"
    / (sys.argv[1] if len(sys.argv) > 1 else "landing-parity")
)
for proto in sorted(d.glob("*-proto.png")):
    react = d / proto.name.replace("-proto", "-react")
    if not react.exists():
        continue
    a, b = Image.open(proto).convert("RGB"), Image.open(react).convert("RGB")
    out = Image.new("RGB", (a.width + b.width + 12, max(a.height, b.height) + 22), "#111317")
    out.paste(a, (0, 22))
    out.paste(b, (a.width + 12, 22))
    dr = ImageDraw.Draw(out)
    dr.text((6, 5), "prototype", fill="white")
    dr.text((a.width + 18, 5), "react", fill="white")
    out.save(d / proto.name.replace("-proto", "-side"))
