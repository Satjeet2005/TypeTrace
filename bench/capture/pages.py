"""URL handling for the capture tool: robots.txt, denylist, candidate lists.

The capture is evaluation-only and polite: it identifies itself (``TypeTraceEval``), honours
robots.txt, waits between requests and never exceeds ``MAX_PAGES``. Terms of service cannot be
checked by code: the URL list is approved by a human and its hash is recorded in the manifest.
"""

from __future__ import annotations

import csv
import hashlib
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

USER_AGENT_TOKEN = "TypeTraceEval"
USER_AGENT_VERSION = f"{USER_AGENT_TOKEN}/0.1"
MAX_PAGES = 500

# Never captured, whatever the list says: ToS forbid automated access or the page is login-walled.
DENY_HOSTS = frozenset(
    {
        "facebook.com", "instagram.com", "linkedin.com", "x.com", "twitter.com", "tiktok.com",
        "whatsapp.com", "web.whatsapp.com", "netflix.com", "amazon.com", "ebay.com", "zillow.com",
        "google.com", "bing.com", "reddit.com", "pinterest.com", "quora.com", "medium.com",
        "nytimes.com", "wsj.com", "bloomberg.com", "ft.com",
        "vk.com", "snapchat.com", "twitch.tv", "discord.com", "paypal.com", "steamcommunity.com",
        "tumblr.com", "uber.com", "max.com", "primevideo.com", "amazonvideo.com", "roblox.com",
        "chatgpt.com", "claude.ai", "deepseek.com", "telegram.org", "mega.co.nz", "chess.com",
    }
)  # fmt: skip
ADULT_WORDS = (
    "porn",
    "xxx",
    "sex",
    "xvideos",
    "xnxx",
    "hentai",
    "onlyfans",
    "adult",
    "escort",
    "xhamster",
    "redtube",
    "youporn",
    "chaturbate",
)


def host_of(url: str) -> str:
    h = (urlsplit(url).hostname or "").lower()
    return h[4:] if h.startswith("www.") else h


def is_denied(url: str) -> str:
    """Reason a URL is refused regardless of robots.txt, or ``""``."""
    h = host_of(url)
    if urlsplit(url).scheme not in ("http", "https"):
        return "scheme"
    if h.startswith("amazon.") or ".amazon." in h:
        return "denylist"
    if any(h == d or h.endswith("." + d) for d in DENY_HOSTS):
        return "denylist"
    if any(w in h for w in ADULT_WORDS):
        return "adult"
    return ""


def robots_allows(url: str, body: str | None) -> bool:
    """Whether ``TypeTraceEval`` may fetch ``url`` given a robots.txt body (``None``: no file)."""
    if body is None:
        return True
    rp = RobotFileParser()
    rp.parse(body.splitlines())
    return rp.can_fetch(USER_AGENT_TOKEN, url)


def fetch_robots(url: str, timeout: float = 8.0) -> tuple[str | None, str]:
    """Download ``robots.txt`` of ``url``'s origin: ``(body or None, note)``.

    404 and friends mean "no restrictions" (``None``); a server or network error is returned as a
    note and the URL is treated as not allowed.
    """
    parts = urlsplit(url)
    req = urllib.request.Request(
        f"{parts.scheme}://{parts.netloc}/robots.txt", headers={"User-Agent": USER_AGENT_VERSION}
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read(512_000).decode("utf-8", "replace"), ""
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            return "User-agent: *\nDisallow: /", f"robots {exc.code}"
        return None, f"robots {exc.code}"
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return "User-agent: *\nDisallow: /", f"robots unreachable: {exc}"


@dataclass(frozen=True)
class Candidate:
    url: str
    category: str
    robots_ok: bool
    notes: str
    approved: bool = False


CSV_FIELDS = ("url", "category", "robots_ok", "notes", "approved")


def write_candidates(path: Path, rows: list[Candidate]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(CSV_FIELDS)
        for r in rows:
            w.writerow(
                [r.url, r.category, str(r.robots_ok).lower(), r.notes, "yes" if r.approved else ""]
            )


def read_approved(path: Path, max_pages: int = MAX_PAGES) -> list[Candidate]:
    """Rows the owner approved (``approved`` column ``yes``/``y``/``1``), re-checked against the
    denylist. Raises ``ValueError`` over ``max_pages`` (default ``MAX_PAGES``; a larger cap needs
    an explicit owner approval, e.g. real-eval2: 575)."""
    out: list[Candidate] = []
    with open(path, newline="") as fh:
        for r in csv.DictReader(fh):
            if (r.get("approved") or "").strip().lower() not in ("yes", "y", "1", "true"):
                continue
            c = Candidate(
                r["url"].strip(),
                r.get("category", ""),
                (r.get("robots_ok") or "").lower() == "true",
                r.get("notes", ""),
                True,
            )
            if not is_denied(c.url) and c.robots_ok:
                out.append(c)
    if len(out) > max_pages:
        raise ValueError(f"{len(out)} approved pages exceed the cap of {max_pages}")
    return out


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def spread(cands: list[Candidate], n: int, seed: int = 1) -> list[Candidate]:
    """``n`` candidates, at most one per registrable-ish host, round-robin over categories.

    Order inside a category is a seeded shuffle, so the pilot is reproducible but not biased
    to the top of the list.
    """
    import random

    rng = random.Random(seed)
    by_cat: dict[str, list[Candidate]] = {}
    for c in cands:
        by_cat.setdefault(c.category, []).append(c)
    for cat in by_cat.values():
        rng.shuffle(cat)
    out: list[Candidate] = []
    hosts: set[str] = set()
    cats = sorted(by_cat)
    while len(out) < n and any(by_cat.values()):
        for k in cats:
            while by_cat[k]:
                c = by_cat[k].pop()
                h = ".".join(host_of(c.url).split(".")[-2:])
                if h not in hosts:
                    hosts.add(h)
                    out.append(c)
                    break
            if len(out) >= n:
                break
    return out
