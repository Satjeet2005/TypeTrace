"""Second URL batch (real-eval2): hosts disjoint from the first capture (web500).

Same sources and categories as ``candidates.py`` (Tranco top-sites home pages, a hand-written list of
design-heavy public pages), same checks (robots.txt for ``TypeTraceEval``, ToS denylist, infrastructure
and non-Latin filters). Every host that appears in the first candidate CSV or in the web500 manifest is
excluded, so the two batches share no domain. Nothing is captured until a human approves the CSV.
"""

from __future__ import annotations

import csv
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from bench.capture.candidates import _check, not_a_page, tranco_top
from bench.capture.pages import Candidate, host_of, is_denied

CURATED_2: dict[str, list[str]] = {
    "saas": [
        "https://asana.com", "https://trello.com", "https://clickup.com", "https://basecamp.com",
        "https://www.zendesk.com", "https://www.freshworks.com", "https://www.pipedrive.com",
        "https://www.salesforce.com", "https://zoom.us", "https://calendly.com",
        "https://www.typeform.com", "https://www.squarespace.com", "https://www.wix.com",
        "https://www.godaddy.com", "https://www.namecheap.com", "https://www.hostinger.com",
        "https://fly.io", "https://render.com", "https://www.heroku.com", "https://planetscale.com",
        "https://neon.tech", "https://www.mongodb.com", "https://redis.io", "https://www.elastic.co",
        "https://www.snowflake.com", "https://www.databricks.com", "https://www.confluent.io",
        "https://www.hashicorp.com", "https://grafana.com", "https://sentry.io",
        "https://www.pagerduty.com", "https://newrelic.com", "https://www.splunk.com",
        "https://circleci.com", "https://about.gitlab.com", "https://www.jetbrains.com",
        "https://www.postman.com", "https://retool.com", "https://airbyte.com",
        "https://www.fivetran.com", "https://segment.com", "https://mixpanel.com",
        "https://www.hotjar.com", "https://www.fullstory.com", "https://sendgrid.com",
        "https://www.mailgun.com", "https://postmarkapp.com", "https://www.paddle.com",
        "https://www.lemonsqueezy.com", "https://gumroad.com", "https://substack.com",
        "https://ghost.org", "https://www.beehiiv.com", "https://buffer.com",
        "https://www.hootsuite.com", "https://www.semrush.com", "https://ahrefs.com",
        "https://moz.com", "https://www.grammarly.com", "https://www.deepl.com",
        "https://www.descript.com", "https://otter.ai", "https://www.anthropic.com",
        "https://openai.com", "https://huggingface.co", "https://www.perplexity.ai",
        "https://replit.com", "https://codesandbox.io", "https://stackblitz.com",
        "https://www.sketch.com", "https://lottiefiles.com", "https://www.framer.com/features",
    ],
    "docs": [
        "https://docs.djangoproject.com", "https://flask.palletsprojects.com",
        "https://fastapi.tiangolo.com", "https://numpy.org/doc/", "https://pandas.pydata.org/docs/",
        "https://scikit-learn.org/stable/", "https://pytorch.org/docs/stable/",
        "https://www.tensorflow.org/api_docs", "https://nextjs.org/docs", "https://react.dev",
        "https://vuejs.org", "https://angular.dev", "https://svelte.dev", "https://tailwindcss.com",
        "https://getbootstrap.com", "https://mui.com", "https://ant.design",
        "https://www.radix-ui.com", "https://ui.shadcn.com", "https://www.rust-lang.org",
        "https://go.dev", "https://kotlinlang.org", "https://www.swift.org", "https://www.ruby-lang.org",
        "https://www.php.net", "https://deno.com", "https://bun.sh", "https://kubernetes.io",
        "https://developer.hashicorp.com", "https://www.postgresql.org", "https://www.sqlite.org",
        "https://graphql.org", "https://redux.js.org", "https://expressjs.com", "https://laravel.com",
        "https://rubyonrails.org", "https://spring.io", "https://vite.dev", "https://astro.build",
        "https://remix.run", "https://nuxt.com", "https://www.typescriptlang.org",
        "https://eslint.org", "https://prettier.io", "https://jestjs.io", "https://playwright.dev",
        "https://docs.docker.com", "https://docs.github.com", "https://git-scm.com",
    ],
    "news": [
        "https://www.theguardian.com", "https://www.reuters.com", "https://apnews.com",
        "https://www.npr.org", "https://www.aljazeera.com", "https://www.bloomberg.com",
        "https://www.ft.com", "https://www.economist.com", "https://www.theatlantic.com",
        "https://www.newyorker.com", "https://www.wired.com", "https://www.theverge.com",
        "https://techcrunch.com", "https://arstechnica.com", "https://www.engadget.com",
        "https://www.vox.com", "https://www.axios.com", "https://www.politico.com",
        "https://www.cnn.com", "https://www.nbcnews.com", "https://www.cbsnews.com",
        "https://abcnews.go.com", "https://www.usatoday.com", "https://www.latimes.com",
        "https://www.washingtonpost.com", "https://time.com", "https://www.forbes.com",
        "https://www.fastcompany.com", "https://www.businessinsider.com", "https://www.vice.com",
        "https://www.propublica.org", "https://www.theinformation.com", "https://www.semafor.com",
        "https://www.bbc.com/news", "https://www.dw.com/en", "https://www.france24.com/en",
    ],
    "ecommerce": [
        "https://www.etsy.com", "https://www.ebay.com", "https://www.walmart.com",
        "https://www.target.com", "https://www.bestbuy.com", "https://www.homedepot.com",
        "https://www.lowes.com", "https://www.ikea.com", "https://www.wayfair.com",
        "https://www.zara.com", "https://www.hm.com", "https://www.nike.com", "https://www.adidas.com",
        "https://www.patagonia.com", "https://www.allbirds.com", "https://www.warbyparker.com",
        "https://www.glossier.com", "https://www.sephora.com", "https://www.ulta.com",
        "https://www.nordstrom.com", "https://www.macys.com", "https://www.newegg.com",
        "https://www.bhphotovideo.com", "https://www.rei.com", "https://www.uniqlo.com",
        "https://www.asos.com", "https://www.zalando.com", "https://www.gap.com",
        "https://www.lululemon.com", "https://www.everlane.com", "https://www.casper.com",
        "https://www.brooklinen.com", "https://www.parachutehome.com", "https://www.mejuri.com",
        "https://www.aesop.com", "https://www.cos.com", "https://www.arket.com",
    ],
    "portfolio": [
        "https://brittanychiang.com", "https://bruno-simon.com", "https://paco.me",
        "https://leerob.com", "https://www.joshwcomeau.com", "https://overreacted.io",
        "https://www.swyx.io", "https://kentcdodds.com", "https://www.sarasoueidan.com",
        "https://adamwathan.me", "https://rauno.me", "https://emilkowal.ski", "https://benji.org",
        "https://www.lynnandtonic.com", "https://tobiasahlin.com", "https://jakearchibald.com",
        "https://ethanmarcotte.com", "https://www.robinrendle.com", "https://daverupert.com",
        "https://zachleat.com", "https://bram.us", "https://lea.verou.me", "https://www.cassie.codes",
        "https://www.maxwellito.com", "https://www.ibelick.com", "https://www.aaronwhite.dev",
        "https://tonsky.me", "https://www.rachelandrew.co.uk", "https://frankchimero.com",
        "https://www.tobiasvanschneider.com",
    ],
    "content": [
        "https://www.smashingmagazine.com", "https://alistapart.com", "https://css-tricks.com",
        "https://web.dev", "https://developer.mozilla.org", "https://www.freecodecamp.org",
        "https://dev.to", "https://hashnode.com", "https://www.themarginalian.org",
        "https://www.nngroup.com", "https://www.ted.com", "https://www.goodreads.com",
        "https://archive.org", "https://www.gutenberg.org", "https://www.mozilla.org",
        "https://www.wikihow.com", "https://www.healthline.com", "https://www.nasa.gov",
        "https://www.nationalgeographic.com", "https://www.smithsonianmag.com",
        "https://www.khanacademy.org", "https://www.coursera.org", "https://www.udemy.com",
        "https://www.edx.org", "https://www.duolingo.com", "https://letterboxd.com",
        "https://www.imdb.com", "https://www.britannica.com", "https://www.allrecipes.com",
        "https://www.seriouseats.com", "https://www.bonappetit.com", "https://www.curbed.com",
        "https://www.atlasobscura.com", "https://www.lonelyplanet.com",
    ],
}  # fmt: skip


def excluded_hosts(first_csv: Path, manifest: Path) -> set[str]:
    """Every host of the first batch: all rows of its candidate CSV plus the captured pages."""
    hosts = {host_of(r["url"]) for r in csv.DictReader(first_csv.open())}
    if manifest.exists():
        hosts |= {host_of(s["url"]) for s in json.loads(manifest.read_text())["samples"]}
    return hosts


def build2(
    first_csv: Path, manifest: Path, tranco_cache: Path, tranco_n: int = 8000, top_sites: int = 700
) -> list[Candidate]:
    """Candidate rows for batch 2 (``approved`` left empty), disjoint from batch 1."""
    seen = excluded_hosts(first_csv, manifest)
    items: list[tuple[str, str]] = []
    for cat, urls in CURATED_2.items():
        for u in urls:
            if host_of(u) not in seen:
                seen.add(host_of(u))
                items.append((u, cat))
    n_top = 0
    for d in tranco_top(tranco_n, tranco_cache):
        if n_top >= top_sites:
            break
        u = f"https://www.{d}/" if d.count(".") == 1 else f"https://{d}/"
        if host_of(u) in seen or not_a_page(u):
            continue
        seen.add(host_of(u))
        items.append((u, "top-sites"))
        n_top += 1
    rows: dict[str, Candidate] = {}
    todo: list[tuple[str, str]] = []
    for u, cat in items:
        reason = is_denied(u)
        if reason:
            rows[u] = Candidate(u, cat, False, f"excluded: {reason}")
        else:
            todo.append((u, cat))
    with ThreadPoolExecutor(16) as ex:
        results = list(ex.map(lambda uc: _check(uc[0]), todo))
    for (u, cat), (ok, note) in zip(todo, results, strict=True):
        rows[u] = Candidate(u, cat, ok, note if note else ("" if ok else "robots.txt disallows"))
    return [rows[u] for u, _ in items]
