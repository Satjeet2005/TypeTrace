"""Draft the URL candidate list for human approval (``data-b/url-candidates.csv``).

Sources: the Tranco top-sites ranking (home pages) and a hand-written list of design-heavy
public pages (SaaS landing pages, portfolios, e-commerce, news, docs). Every URL is checked
against robots.txt for ``TypeTraceEval`` and the denylist; nothing is captured until a human
sets ``approved`` in the CSV.
"""

from __future__ import annotations

import io
import logging
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from bench.capture.pages import (
    USER_AGENT_VERSION,
    Candidate,
    fetch_robots,
    host_of,
    is_denied,
    robots_allows,
)

log = logging.getLogger(__name__)
TRANCO_URL = "https://tranco-list.eu/top-1m.csv.zip"

CURATED: dict[str, list[str]] = {
    "saas": [
        "https://stripe.com",
        "https://linear.app",
        "https://vercel.com",
        "https://www.notion.com",
        "https://slack.com",
        "https://www.figma.com",
        "https://www.atlassian.com",
        "https://www.shopify.com",
        "https://www.hubspot.com",
        "https://www.mailchimp.com",
        "https://www.dropbox.com",
        "https://zapier.com",
        "https://www.twilio.com",
        "https://www.intercom.com",
        "https://www.datadoghq.com",
        "https://www.cloudflare.com",
        "https://www.digitalocean.com",
        "https://supabase.com",
        "https://railway.app",
        "https://www.netlify.com",
        "https://posthog.com",
        "https://cal.com",
        "https://resend.com",
        "https://www.loom.com",
        "https://airtable.com",
        "https://www.canva.com",
        "https://miro.com",
        "https://webflow.com",
        "https://framer.com",
        "https://www.squarespace.com",
        "https://www.wix.com",
        "https://mixpanel.com",
        "https://www.zoom.us",
        "https://asana.com",
        "https://trello.com",
        "https://clickup.com",
        "https://monday.com",
        "https://www.typeform.com",
        "https://www.calendly.com",
        "https://www.grammarly.com",
    ],
    "docs": [
        "https://docs.python.org/3/",
        "https://developer.mozilla.org/en-US/",
        "https://react.dev",
        "https://vuejs.org",
        "https://svelte.dev",
        "https://nextjs.org/docs",
        "https://tailwindcss.com",
        "https://docs.docker.com",
        "https://kubernetes.io/docs/home/",
        "https://www.rust-lang.org",
        "https://go.dev",
        "https://nodejs.org",
        "https://www.postgresql.org",
        "https://git-scm.com",
        "https://docs.github.com",
        "https://learn.microsoft.com/en-us/",
        "https://developer.android.com",
        "https://docs.stripe.com",
        "https://readthedocs.org",
        "https://www.typescriptlang.org",
        "https://astro.build",
        "https://vite.dev",
        "https://pytorch.org",
        "https://numpy.org",
        "https://pandas.pydata.org",
        "https://fastapi.tiangolo.com",
        "https://docs.djangoproject.com",
        "https://rubyonrails.org",
        "https://laravel.com",
        "https://www.mongodb.com/docs/",
    ],
    "news": [
        "https://www.bbc.com/news",
        "https://www.theguardian.com/international",
        "https://www.npr.org",
        "https://apnews.com",
        "https://www.reuters.com",
        "https://www.cnn.com",
        "https://www.washingtonpost.com",
        "https://www.economist.com",
        "https://www.vox.com",
        "https://www.theverge.com",
        "https://arstechnica.com",
        "https://www.wired.com",
        "https://techcrunch.com",
        "https://www.nature.com",
        "https://www.scientificamerican.com",
        "https://www.aljazeera.com",
        "https://www.latimes.com",
        "https://www.usatoday.com",
        "https://www.politico.com",
        "https://www.propublica.org",
        "https://www.newyorker.com",
        "https://www.theatlantic.com",
        "https://www.smithsonianmag.com",
        "https://www.espn.com",
        "https://news.ycombinator.com",
    ],
    "ecommerce": [
        "https://www.etsy.com",
        "https://www.target.com",
        "https://www.walmart.com",
        "https://www.bestbuy.com",
        "https://www.ikea.com",
        "https://www.nike.com",
        "https://www.adidas.com",
        "https://www.allbirds.com",
        "https://www.glossier.com",
        "https://www.warbyparker.com",
        "https://www.patagonia.com",
        "https://www.apple.com",
        "https://www.samsung.com",
        "https://www.sonos.com",
        "https://www.lego.com",
        "https://www.sephora.com",
        "https://www.zara.com",
        "https://www.uniqlo.com",
        "https://www.wayfair.com",
        "https://www.chewy.com",
        "https://www.homedepot.com",
        "https://www.lowes.com",
        "https://www.rei.com",
        "https://www.gymshark.com",
        "https://www.casper.com",
    ],
    "portfolio": [
        "https://www.awwwards.com",
        "https://dribbble.com",
        "https://www.behance.net",
        "https://brittanychiang.com",
        "https://www.pentagram.com",
        "https://www.ideo.com",
        "https://www.fantasy.co",
        "https://www.metalab.com",
        "https://www.huge.com",
        "https://www.frog.design",
        "https://www.collins.co",
        "https://www.wolffolins.com",
        "https://www.instrument.com",
        "https://www.work.co",
        "https://www.locomotive.ca",
        "https://www.activetheory.net",
        "https://www.makemepulse.com",
        "https://www.dogstudio.co",
        "https://www.basicagency.com",
        "https://www.ueno.co",
    ],
    "content": [
        "https://en.wikipedia.org/wiki/Typography",
        "https://www.nasa.gov",
        "https://www.mozilla.org",
        "https://www.gov.uk",
        "https://www.nhs.uk",
        "https://www.coursera.org",
        "https://www.khanacademy.org",
        "https://www.goodreads.com",
        "https://www.imdb.com",
        "https://www.spotify.com",
        "https://www.airbnb.com",
        "https://www.booking.com",
        "https://www.duolingo.com",
        "https://www.strava.com",
        "https://www.coinbase.com",
        "https://www.wise.com",
        "https://monzo.com",
        "https://www.revolut.com",
        "https://www.kickstarter.com",
        "https://www.producthunt.com",
    ],
}


def tranco_top(n: int, cache: Path) -> list[str]:
    """First ``n`` registrable domains of the latest Tranco list (cached zip in ``cache``)."""
    cache.parent.mkdir(parents=True, exist_ok=True)
    if not cache.exists():
        req = urllib.request.Request(TRANCO_URL, headers={"User-Agent": USER_AGENT_VERSION})
        with urllib.request.urlopen(req, timeout=60) as r:
            cache.write_bytes(r.read())
    with zipfile.ZipFile(io.BytesIO(cache.read_bytes())) as z:
        lines = z.read(z.namelist()[0]).decode().splitlines()
    return [ln.split(",", 1)[1] for ln in lines[:n]]


INFRA_TOKENS = (
    "cdn", "googleapis", "gstatic", "analytics", "tagmanager", "syndication", "doubleclick",
    "amazonaws", "cloudfront", "akamai", "fastly", "cloudflare", "azure", "trafficmanager",
    "aliyun", "root-servers", "ntp.org", "pki", "digicert", "lencr", "ocsp", "crashlytics",
    "app-measurement", "measurement", "scorecardresearch", "sentry", "hcaptcha", "recaptcha",
    "ipify", "workers.dev", "pages.dev", "github.io", "windowsupdate", "msedge", "bing.net",
    "googleusercontent", "gravatar", "okcdn", "yandex.net", "applovin", "unity3d", "quickconnect",
    "publicnode", "meraki", "firefox-portal", "doi.org", "bit.ly", "goo.gl", "wa.me", "t.me",
    "youtu.be", "forms.gle", "discord.gg", "whatsapp.net", "tiktokv", "icloud-content",
    "apple-dns", "mzstatic", "samsungcloud", "samsungcloudsolution", "live.com", "office.com",
    "sharepoint", "microsoftonline", "outlook.com", "skype.com", "msn.com", "windows.com",
    "centinel", "triplink", "astrumu", "pushy.io", "forter", "nic.ru", "reg.ru", "gandi",
    "googledomains", "cloudflare-dns", "telekom.net",
    "taboola", "criteo", "rubicon", "adsrvr", "smartadserver", "inmobi", "vungle", "appsflyer",
    "branch.io", "onelink", "clarity.ms", "doubleverify", "stackadapt", "conviva", "flurry",
    "braze", "media.net", "360yield", "aboutads", "markmonitor", "verisign", "dnsmadeeasy",
    "alidns", "vercel-dns", "dyndns", "duckdns", "cloudns", "opendns", "afternic", "hugedomains",
    "dropcatch", "expireddomains", "userapi", "usercontent", "githubusercontent",
    "googletagservices", "mtgglobals", "hicloud", "ezvizlife", "kwai", "g.page", "share.google",
    "wixsite", "myshopify", "xhamster", "mogujie", "shop.app", "tinyurl", "wp.com", "addtoany",
    "ip-api", "youtube-nocookie", "chatgpt.site", "atlassian.net", "adobe.io", "amazontrust",
    "amplitude", "optimizely", "onetrust", "launchdarkly", "dynatrace", "auvik", "cpanel",
    "plesk", "wps.com", "vercel.app", "ntp", "example.com", "nginx.org", "attn.tv", "intercom.io",
    "googleblog", "gmail.com", "cloud.microsoft", "icloud.com", "t-online", "comcast.net",
    "charter.net", "free.fr", "miui", "mi.com", "telegram.me", "xiaomi",
)  # fmt: skip
NON_LATIN_HOSTS = (
    "qq.com",
    "163.com",
    "taobao",
    "bilibili",
    "tencent",
    "netease",
    "alibaba",
    "aliexpress",
    "huawei",
    "temu",
    "shein",
    "tp-link",
    "alibaba",
)
NON_LATIN_TLDS = (".ru", ".cn", ".jp", ".kr", ".tw", ".th", ".ir", ".sa", ".eg", ".vn", ".ua")


def not_a_page(url: str) -> str:
    h = host_of(url)
    if any(t in h for t in INFRA_TOKENS):
        return "excluded: infrastructure, not a page"
    if h.endswith(NON_LATIN_TLDS) or any(t in h for t in NON_LATIN_HOSTS):
        return "excluded: likely non-Latin"
    return ""


def _check(url: str) -> tuple[bool, str]:
    body, note = fetch_robots(url)
    return robots_allows(url, body), note


def build(tranco_n: int, cache: Path) -> list[Candidate]:
    """Candidate rows (``approved`` empty): Tranco top ``tranco_n`` plus the curated list."""
    items: list[tuple[str, str, str]] = []
    seen: set[str] = set()
    for cat, urls in CURATED.items():
        for u in urls:
            if host_of(u) not in seen:
                seen.add(host_of(u))
                items.append((u, cat, ""))
    for d in tranco_top(tranco_n, cache):
        if d not in seen:
            seen.add(d)
            items.append(
                (f"https://www.{d}/" if d.count(".") == 1 else f"https://{d}/", "top-sites", "")
            )
    rows: dict[str, Candidate] = {}
    todo: list[tuple[str, str]] = []
    for u, cat, _ in items:
        reason = is_denied(u)
        infra = not_a_page(u) if cat == "top-sites" else ""
        if reason or infra:
            rows[u] = Candidate(u, cat, False, infra or f"excluded: {reason}")
        else:
            todo.append((u, cat))
    with ThreadPoolExecutor(16) as ex:
        results = list(ex.map(lambda uc: _check(uc[0]), todo))
    for (u, cat), (ok, note) in zip(todo, results, strict=True):
        rows[u] = Candidate(u, cat, ok, note if note else ("" if ok else "robots.txt disallows"))
    return [rows[u] for u, _, _ in items]
