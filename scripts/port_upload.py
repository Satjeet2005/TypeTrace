"""One-off port of the prototype's upload view (``tpl-upload``) into ui/src/upload/.

Generates ``upload.css`` (the template's <style>, every rule scoped under ``.tt-upload``) and
``decor.html`` (the fixed sky backdrop: gradient, cumulus clouds, flares, 'a' blueprint, Vernier
dial). The interactive part (header, hero, drop plate, options, samples) is written by hand as JSX in
``ui/src/routes/Upload.tsx`` with the prototype's class strings, because it is driven by React state.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
src = (ROOT / "docs/ui/typetrace-prototype.html").read_text()
start = src.index('<template id="tpl-upload"')
tpl = src[src.index(">", start) + 1 : src.index("</template>", start)]
css_raw = tpl[tpl.index("<style>") + 7 : tpl.index("</style>")]
markup = tpl[tpl.index("</style>") + 8 :]

# the fixed backdrop is everything before the header comment
cut = markup.index(
    "<!-- =========================================================================\n       2. UPLOAD HEADER"
)
decor = markup[:cut].strip()
out_dir = ROOT / "ui/src/upload"
out_dir.mkdir(parents=True, exist_ok=True)
(out_dir / "decor.html").write_text(decor + "\n")


def scope(sel: str) -> str:
    parts = []
    for s in (x.strip() for x in sel.split(",")):
        parts.append(".tt-upload" if s in (":root", "body") else ".tt-upload " + s)
    return ", ".join(parts)


def walk(css: str) -> str:
    out, i = [], 0
    while i < len(css):
        j = css.find("{", i)
        if j < 0:
            out.append(css[i:])
            break
        head = css[i:j]
        depth, k = 1, j + 1
        while depth:
            depth += {"{": 1, "}": -1}.get(css[k], 0)
            k += 1
        body = css[j + 1 : k - 1]
        h = head.strip()
        if h.startswith("@keyframes"):
            out.append(f"{head}{{{body}}}")
        elif h.startswith("@media"):
            out.append(f"{head}{{{walk(body)}}}")
        else:
            out.append(f"{head[: len(head) - len(head.lstrip())]}{scope(h)}{{{body}}}")
        i = k
    return "".join(out)


css = walk(re.sub(r"/\*.*?\*/", "", css_raw, flags=re.S)).replace(
    "overflow-x: hidden;", "overflow-x: clip;"
)
header = (
    "/* Ported from docs/ui/typetrace-prototype.html (tpl-upload <style>) by scripts/port_upload.py.\n"
    "   Every rule is scoped under .tt-upload. */\n"
)
(out_dir / "upload.css").write_text(header + css.strip() + "\n")
print("ok", len(decor), len(css))
