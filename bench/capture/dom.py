"""In-page extraction of single-line text elements and their computed typography.

``EXTRACT_JS`` runs in the page and returns candidate text boxes; :func:`pick` selects a varied,
capped subset (short UI strings, headings, body text, small text) on the Python side.
"""

from __future__ import annotations

import random
from typing import Any

MIN_CHARS, MAX_CHARS = 3, 60
LATIN = r"^[\u0020-\u007e\u00a0-\u024f\u2018\u2019\u201c\u201d\u2013\u2014\u2026\u00a3\u20ac]+$"

EXTRACT_JS = r"""
(args) => {
  const [minC, maxC, latinSrc] = args;
  const latin = new RegExp(latinSrc);
  const out = [];
  const vw = window.innerWidth, vh = window.innerHeight;
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  window.__tt = window.__tt || 0;
  let n;
  while ((n = walker.nextNode())) {
    const raw = n.nodeValue || '';
    const text = raw.replace(/\s+/g, ' ').trim();
    if (text.length < minC || text.length > maxC || !latin.test(text)) continue;
    const el = n.parentElement;
    if (!el || ['SCRIPT', 'STYLE', 'NOSCRIPT', 'TEXTAREA', 'INPUT', 'SVG'].includes(el.tagName)) continue;
    const cs = getComputedStyle(el);
    if (cs.visibility !== 'visible' || parseFloat(cs.opacity) < 1 || cs.textTransform !== 'none') continue;
    if (cs.webkitTextStroke && parseFloat(cs.webkitTextStrokeWidth) > 0) continue;
    if (cs.backgroundClip === 'text' || cs.webkitBackgroundClip === 'text') continue;
    if (cs.transform !== 'none' || cs.textShadow !== 'none' || cs.filter !== 'none') continue;
    const range = document.createRange();
    range.selectNodeContents(n);
    const rects = Array.from(range.getClientRects()).filter(r => r.width > 1 && r.height > 1);
    if (rects.length !== 1) continue;                       // single visual line only
    const r = rects[0];
    if (r.left < 0 || r.top < 0 || r.right > vw || r.bottom > vh) continue;   // fully in viewport
    const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
    const top = document.elementFromPoint(cx, cy);
    if (!top || !(top === el || el.contains(top) || top.contains(el))) continue; // occluded
    // text colour must differ from the backdrop enough to be measurable: checked on the pixels later
    out.push({
      idx: (() => { let k = el.getAttribute('data-tt'); if (k === null) { k = String(window.__tt++); el.setAttribute('data-tt', k); } return parseInt(k); })(), text, tag: el.tagName.toLowerCase(),
      rect: [r.left, r.top, r.width, r.height],
      color: cs.color, family: cs.fontFamily, weight: cs.fontWeight, style: cs.fontStyle,
      size: cs.fontSize, spacing: cs.letterSpacing, lineHeight: cs.lineHeight,
      variation: cs.fontVariationSettings, opsz: cs.fontOpticalSizing, stretch: cs.fontStretch,
      kerning: cs.fontKerning, synthesis: cs.fontSynthesis,
      ancestors: (() => { let a = el, k = 0; const t = []; while (a && k++ < 4) { t.push(a.tagName.toLowerCase() + (a.className && typeof a.className === 'string' ? '.' + a.className.split(' ')[0] : '')); a = a.parentElement; } return t; })(),
      nodeIndex: Array.from(el.childNodes).indexOf(n),
    });
  }
  return out;
}
"""

# document.fonts: which @font-face rules exist and whether they loaded
FONTS_JS = r"""
() => Array.from(document.fonts).map(f => ({
  family: f.family.replace(/^["']|["']$/g, ''), weight: f.weight, style: f.style, status: f.status
}))
"""


def css_px(value: str) -> float | None:
    """``"16px"`` -> 16.0; ``"normal"`` and other keywords -> ``None``."""
    v = value.strip()
    if v.endswith("px"):
        try:
            return float(v[:-2])
        except ValueError:
            return None
    return None


def kind_of(c: dict[str, Any]) -> str:
    """Coarse role of a candidate, used to balance the sample: short / heading / body / small."""
    size = css_px(c["size"]) or 16.0
    tag = c["tag"]
    n = len(c["text"])
    if tag in ("h1", "h2", "h3") or size >= 28:
        return "heading"
    if size <= 14:
        return "small"
    if tag in ("a", "button", "label", "span", "li", "th", "td", "option", "summary") and n <= 24:
        return "short"
    if n >= 30:
        return "body"
    return "short"


def pick(cands: list[dict[str, Any]], cap: int, rng: random.Random) -> list[dict[str, Any]]:
    """At most ``cap`` candidates: distinct (family, weight, size) first, balanced over kinds.

    Round-robin over the roles (short, small, heading, body) so a page does not contribute only
    one kind of text.
    """
    seen: set[tuple[str, str, str, str]] = set()
    buckets: dict[str, list[dict[str, Any]]] = {"short": [], "small": [], "heading": [], "body": []}
    pool = list(cands)
    rng.shuffle(pool)
    for c in pool:
        key = (c["family"], c["weight"], c["size"], c["spacing"])
        if key in seen:
            continue
        seen.add(key)
        buckets[kind_of(c)].append(c)
    chosen: list[dict[str, Any]] = []
    while len(chosen) < cap and any(buckets.values()):
        for k in ("short", "small", "heading", "body"):
            if buckets[k] and len(chosen) < cap:
                chosen.append(buckets[k].pop())
    return chosen
