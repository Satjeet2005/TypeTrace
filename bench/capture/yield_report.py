"""Why did a captured page give no samples? A diagnostic for the capture yield (no screenshots are kept).

Reasons, in order: ``hung`` (the watchdog killed the run), ``navigation`` (every profile failed with a
timeout or browser error, from the capture log), then, for pages that loaded but yielded nothing, one extra
polite desktop visit classifies them: ``http_error``, ``bot_wall`` (captcha / challenge / blocked),
``consent_wall`` (cookie or consent dialog and little page text) or ``no_usable_text`` (no eligible Latin
text element, flat or image backgrounds, text not visibly changing, non-Latin pages). The same user agent,
robots.txt decisions and delay as the capture apply.

    python -m bench.capture.yield_report --name real-eval2 --urls data-b/url-candidates-2.csv \
        --log data-b/real-eval2.log --out docs/reports/real-eval2-yield.md
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import time
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd
from playwright.sync_api import sync_playwright

from bench.capture.pages import USER_AGENT_VERSION

BOT = re.compile(
    r"captcha|verify (you are|you're) (a )?human|are you a robot|access denied|just a moment|unusual traffic|"
    r"request blocked|blocked|attention required|checking your browser|enable javascript and cookies",
    re.I,
)
CONSENT = re.compile(r"cookie|consent|gdpr|privacy choices|accept all|manage preferences", re.I)
FAIL = re.compile(r"capture failed for (\S+) \(([^)]*)\): (.*)")
DONE = re.compile(r"^\[\d+/\d+\] (\S+): (\d+) samples")


def parse_log(path: Path) -> tuple[dict[str, int], dict[str, list[str]]]:
    """``samples per url`` and ``failure messages per url`` from the capture log."""
    samples: dict[str, int] = {}
    fails: dict[str, list[str]] = defaultdict(list)
    for ln in path.read_text(errors="replace").splitlines():
        if m := DONE.match(ln):
            samples[m.group(1)] = int(m.group(2))
        elif m := FAIL.match(ln):
            fails[m.group(1)].append(m.group(3))
    return samples, fails


def probe(urls: list[str]) -> dict[str, str]:
    """One desktop visit per URL; returns a reason for each."""
    out: dict[str, str] = {}
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        ua = (
            f"Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
            f"Chrome/{b.version} Safari/537.36 {USER_AGENT_VERSION}"
        )
        ctx = b.new_context(viewport={"width": 1280, "height": 800}, user_agent=ua)
        for u in urls:
            page = ctx.new_page()
            try:
                resp = page.goto(u, wait_until="domcontentloaded", timeout=25_000)
                page.wait_for_timeout(2500)
                status = resp.status if resp else 0
                title = page.title()
                text = page.evaluate("document.body ? document.body.innerText : ''")[:4000]
                dialog = page.evaluate(
                    "!!document.querySelector('[role=dialog],[aria-modal=true],[id*=cookie i],[class*=consent i]')"
                )
                if status >= 400:
                    out[u] = (
                        "bot_wall"
                        if status in (401, 403, 429) and BOT.search(title + text)
                        else "http_error"
                    )
                elif BOT.search(title) or (len(text) < 600 and BOT.search(text)):
                    out[u] = "bot_wall"
                elif (dialog or CONSENT.search(text[:600])) and len(text) < 1500:
                    out[u] = "consent_wall"
                else:
                    out[u] = "no_usable_text"
            except Exception:
                out[u] = "navigation"
            finally:
                page.close()
            time.sleep(2.0)
        b.close()
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default="real-eval2")
    ap.add_argument("--urls", type=Path, required=True)
    ap.add_argument("--log", type=Path, required=True)
    ap.add_argument("--data", type=Path, default=Path("data-b/real"))
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--reuse", type=Path, help="json of earlier probe results")
    a = ap.parse_args()
    d = a.data / a.name
    cat = {
        r["url"].strip(): r["category"]
        for r in csv.DictReader(a.urls.open())
        if r["approved"] == "yes"
    }
    samples, fails = parse_log(a.log)
    hung = set((d / "hung.txt").read_text().split()) if (d / "hung.txt").exists() else set()
    zero = [u for u in cat if u in hung or samples.get(u, 0) == 0]
    reason: dict[str, str] = {}
    todo = []
    for u in zero:
        if u in hung:
            reason[u] = "hung"
        elif (
            fails.get(u)
            and all("imeout" in m or "net::" in m for m in fails[u])
            and len(fails[u]) >= 2
        ):
            reason[u] = "navigation"
        else:
            todo.append(u)
    probed = json.loads(a.reuse.read_text()) if a.reuse else probe([u for u in todo])
    (a.out.parent / f"{a.name}-yield-probe.json").write_text(
        json.dumps(probed, indent=1, sort_keys=True)
    )
    reason.update(probed)
    lab = pd.read_parquet(d / "labels.parquet")
    pages = len(cat)
    ok = pages - len(zero)
    lines = [f"# {a.name}: capture yield", ""]
    lines += [
        f"Pages approved: {pages}. Pages with samples: {ok} ({100 * ok / pages:.1f}%). "
        f"Zero-sample pages: {len(zero)}. web500 for comparison: 276 captured, 241 with samples (87%; ~84% in the plan).",
        "",
        "## Zero-sample pages by reason",
        "",
        "| reason | pages |",
        "|---|---:|",
    ]
    rc = Counter(reason.values())
    lines += [f"| {k} | {v} |" for k, v in sorted(rc.items(), key=lambda kv: -kv[1])]
    cats = sorted(set(cat.values()))
    lines += [
        "",
        "## By category",
        "",
        "| category | approved | with samples | yield | " + " | ".join(sorted(rc)) + " |",
    ]
    lines += ["|---|---:|---:|---:|" + "---:|" * len(rc)]
    for c in cats:
        us = [u for u in cat if cat[u] == c]
        z = [u for u in us if u in reason]
        lines.append(
            f"| {c} | {len(us)} | {len(us) - len(z)} | {100 * (len(us) - len(z)) / len(us):.0f}% | "
            + " | ".join(str(sum(reason[u] == r for u in z)) for r in sorted(rc))
            + " |"
        )
    lines += [
        "",
        "## Usable rows by label class",
        "",
        "| class | rows | pages |",
        "|---|---:|---:|",
    ]
    pg = lab.groupby("label_class")["url"].nunique() if "url" in lab else None
    for k, v in lab.label_class.value_counts().items():
        lines.append(f"| {k} | {v} | {pg[k] if pg is not None else 'n/a'} |")
    lines.append(
        f"| **total** | {len(lab)} | {lab['url'].nunique() if 'url' in lab else 'n/a'} |"
    )
    a.out.write_text("\n".join(lines) + "\n")
    print(a.out)


if __name__ == "__main__":
    main()
