# ruff: noqa: RUF001
"""One-off port of the prototype landing template into ui/src/landing/{landing.html,landing.css}.

Reads docs/ui/typetrace-prototype.html (tpl-landing) and applies the content changes agreed with the
owner (verified wording, real engine values as {{PLACEHOLDERS}} filled at runtime from the hero
fixture). Markup and CSS are otherwise untouched.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
src = (ROOT / "docs/ui/typetrace-prototype.html").read_text()
start = src.index('<template id="tpl-landing"')
end = src.index("</template>", start)
tpl = src[src.index(">", start) + 1 : end]
css_raw = tpl[tpl.index("<style>") + 7 : tpl.index("</style>")]
markup = tpl[tpl.index("</style>") + 8 :]


def rep(s: str, old: str, new: str, count: int = 1) -> str:
    assert s.count(old) == count, (old[:60], s.count(old))
    return s.replace(old, new)


# ---- content changes -------------------------------------------------------------------------
m = markup
m = rep(m, 'tracking-[-0.01em]">exact</em> CSS.', 'tracking-[-0.01em]">verified</em> CSS.')
m = rep(
    m,
    "Identify the typeface, weight, size, and tracking—backed by pixel-level overlay proof.",
    "Identify the typeface, weight, size, and tracking—verified by re-rendering.",
)
m = rep(m, "2× DPR / ±0.001 EM", "{{DPR_LABEL}}")
m = rep(m, "3× / INTER 600", "3× / {{FAMILY_UP}} {{WGHT}}")
m = rep(
    m,
    "Measure exact font weights, sizes, and letter-spacing from any screenshot with pixel-level overlay proof.",
    "Measure font weights, sizes and letter-spacing from any screenshot, verified by re-rendering.",
)
m = rep(m, "REGION 01 / 44×580 px", "REGION 01 / {{REGION_PX}} px")
m = rep(m, "<span>44.0 px</span>", "<span>{{CAP_PX}} px</span>")
m = rep(m, "31.8 x-h", "{{XH_PX}} x-h")
m = rep(m, "absolute top-[28%] left-0 w-2.5 h-px", "absolute left-0 w-2.5 h-px")
m = rep(
    m,
    '<span class="absolute left-0 w-2.5 h-px bg-[#0062E6]"></span>',
    '<span class="absolute left-0 w-2.5 h-px bg-[#0062E6]" style="top: {{XH_TOP_PCT}}%;"></span>',
)
m = rep(m, "4.6 px / 460", "{{STEM_START}}")
m = rep(
    m,
    "font-variation-settings: 'wght' 600; font-weight: 600; letter-spacing: -0.029em;",
    "font-variation-settings: 'wght' {{WGHT_EXACT}}; font-weight: {{WGHT}}; letter-spacing: {{TRACK_EM}}em;",
)
# finale
m = rep(
    m, '<span class="text-[#5C626E]">OFL</span>', '<span class="text-[#5C626E]">{{LICENSE}}</span>'
)
m = rep(
    m,
    "                      Inter\n                    </div>",
    "                      {{FAMILY}}\n                    </div>",
)
m = rep(
    m,
    'SemiBold <strong class="font-semibold text-[#111317]">600</strong>',
    '{{WEIGHT_NAME}} <strong class="font-semibold text-[#111317]">{{WGHT}}</strong>',
)
m = rep(
    m,
    '48 px <span class="text-[#CBD0D8] font-normal">/</span> −0.029 em',
    '{{CSS_SIZE}} px <span class="text-[#CBD0D8] font-normal">/</span> {{TRACK_LABEL}}',
)
m = rep(
    m,
    '<span class="text-[#0E9F6E] font-semibold">✓ 97.4%</span>',
    '<span class="text-[#0E9F6E] font-semibold">✓ verified</span>',
)
m = rep(
    m,
    'err <span class="text-[#111317]">0.031</span>',
    'D <span class="text-[#111317]">{{D_SCORE}}</span></div>\n                    <div class="mt-0.5 font-mono-tab text-[11px] text-[#5C626E]">margin to next <span class="text-[#111317]">{{MARGIN}}</span>',
)
m = rep(m, "03 / Exact CSS", "03 / Verified CSS")
pre_start = m.index('<pre class="m-0 mt-1.5')
pre_end = m.index("</pre>", pre_start) + 6
m = (
    m[:pre_start]
    + '<pre class="m-0 mt-1.5 font-mono-tab text-[11.5px] leading-[1.55] text-[#111317] select-text"><code>{{CSS_HTML}}</code></pre>'
    + m[pre_end:]
)
# editorial strip
m = rep(
    m, 'tracking-[-0.01em]">pixel-exact</em> handoff.', 'tracking-[-0.01em]">verified</em> handoff.'
)
m = rep(
    m,
    "Run the same sub-pixel font solver in the browser, from your terminal, or directly inside your IDE agent.",
    "Run the same engine in the browser, from your terminal, over REST, or directly inside your IDE agent.",
)
m = rep(m, "npx typetrace hero.png", "typetrace analyze hero.png --dpr 2", count=2)
m = rep(
    m,
    "curl -X POST https://api.typetrace.dev/v1/analyze -F image=@hero.png",
    "curl -F image=@hero.png http://127.0.0.1:8765/v1/detect",
)
m = rep(
    m,
    '<code class="font-mono-tab text-[12.5px] text-[#5C626E] truncate">POST /v1/analyze</code>',
    '<code class="font-mono-tab text-[12.5px] text-[#5C626E] truncate">POST /v1/detect, /v1/analyze</code>',
)
m = rep(m, "npx -y @typetrace/mcp-server", "claude mcp add typetrace -- typetrace mcp")
m = rep(m, "Claude Code &amp; Cursor</code>", "typetrace mcp (stdio)</code>")
# nav: there is no benchmark yet; the item points at the CLI/MCP strip
m = rep(m, "              Benchmark\n", "              CLI &amp; MCP\n")
# footer: the "Proof sheet" link returns with the candidate compare screen (item 3a)
m = rep(
    m,
    '          <a href="#compare-candidates" data-nav="compare-candidates" class="hover:text-[#111317] transition-colors">Proof sheet</a>\n',
    "",
)
# the toast element is hosted by the app, not the landing markup
m = re.sub(r"\n\s*<!-- =+\n\s*6\. ACCESSIBLE TOAST.*?-->\s*", "\n", m, flags=re.S)
m = re.sub(r"\n\s*<!-- =+\n\s*7\. SCROLL-DRIVEN.*?-->\s*", "\n", m, flags=re.S)
(ROOT / "ui/src/landing/landing.html").write_text(m.strip() + "\n")


# ---- css: scope every rule under .tt-landing -------------------------------------------------
def scope(sel: str) -> str:
    out = []
    for s in (x.strip() for x in sel.split(",")):
        if s in (":root", "body"):
            out.append(".tt-landing")
        elif s == "html":
            out.append("html.tt-landing-root")
        elif s.startswith("*"):
            out.append(".tt-landing " + s)
        else:
            out.append(".tt-landing " + s)
    return ", ".join(out)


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
            lead = head[: len(head) - len(head.lstrip())]
            out.append(f"{lead}{scope(h)}{{{body}}}")
        i = k
    return "".join(out)


css = re.sub(r"/\*.*?\*/", "", css_raw, flags=re.S)
css = walk(css)
# body{overflow-x:hidden} would break position:sticky when scoped to a div; clip does not
css = css.replace("overflow-x: hidden;", "overflow-x: clip;")
header = (
    "/* Ported from docs/ui/typetrace-prototype.html (tpl-landing <style>) by scripts/port_landing.py.\n"
    "   Every rule is scoped under .tt-landing so it cannot leak into the other routes. */\n"
    "@font-face { font-family: 'Inter'; src: url('/fonts/inter-latin-wght.woff2') format('woff2'); font-weight: 100 900; font-display: swap; }\n"
)
(ROOT / "ui/src/landing/landing.css").write_text(header + css.strip() + "\n")
print("ok", len(m), len(css))
