"""One-off port of the prototype's candidate-compare view (``tpl-candidates``) into ui/src/candidates/.

Generates ``candidates.css`` (the template's <style>, every rule scoped under ``.tt-cand``). The markup is
written by hand as JSX in ``ui/src/components/candidates/CandidateCompare.tsx`` with the prototype's class
strings, because it is driven by React state and real engine data.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
src = (ROOT / "docs/ui/typetrace-prototype.html").read_text()
start = src.index('<template id="tpl-candidates"')
tpl = src[src.index(">", start) + 1 : src.index("</template>", start)]
css_raw = tpl[tpl.index("<style>") + 7 : tpl.index("</style>")]


def scope(sel: str) -> str:
    parts = []
    for s in (x.strip() for x in sel.split(",")):
        parts.append(".tt-cand" if s in (":root", "body") else ".tt-cand " + s)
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


out_dir = ROOT / "ui/src/candidates"
out_dir.mkdir(parents=True, exist_ok=True)
css = walk(re.sub(r"/\*.*?\*/", "", css_raw, flags=re.S))
header = (
    "/* Ported from docs/ui/typetrace-prototype.html (tpl-candidates <style>) by scripts/port_candidates.py.\n"
    "   Every rule is scoped under .tt-cand. */\n"
)
(out_dir / "candidates.css").write_text(header + css.strip() + "\n")
print("ok", len(css))
