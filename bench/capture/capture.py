"""Playwright capture: element screenshots + computed typography + the face that actually loaded."""

from __future__ import annotations

import contextlib
import hashlib
import json
import logging
import platform
import random
import re
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from playwright.sync_api import Browser, BrowserContext, CDPSession, Page, sync_playwright
from playwright.sync_api import Error as PlaywrightError

from bench.capture.dom import EXTRACT_JS, FONTS_JS, LATIN, MAX_CHARS, MIN_CHARS, css_px, pick
from bench.capture.label import Corpus, classify, normalise
from bench.capture.pages import USER_AGENT_VERSION
from bench.capture.profiles import Profile, profiles_for

log = logging.getLogger(__name__)
PAD_CSS = 3  # CSS px of context around the text box (less: fewer neighbouring lines)
MIN_CHANGED_PX = 12  # pixels that must change when the text is made transparent
PER_PROFILE_CAP = 4
PER_PAGE_CAP = 8
PAGE_DELAY_S = 2.0


@dataclass(frozen=True)
class CaptureOptions:
    out_dir: Path
    per_page_cap: int = PER_PAGE_CAP
    seed: int = 1
    profiles_per_page: int = 2
    delay_s: float = PAGE_DELAY_S
    nav_timeout_ms: int = 25_000


def _stack(family: str) -> list[str]:
    return [p.strip().strip("\"'") for p in re.split(r",(?![^(]*\))", family) if p.strip()]


def truth_for(c: dict[str, Any], faces: list[dict[str, Any]], used_name: str) -> dict[str, Any]:
    """Derive the ground truth from the computed style and the loaded ``@font-face`` rules.

    ``css_face`` is the first family of the CSS stack that has a loaded ``@font-face`` (custom
    font), ``""`` otherwise. ``synthesized`` is true when the browser had to fake bold or italic,
    so the requested weight is not a property of any real face.
    """
    size = css_px(c["size"]) or float("nan")
    sp = css_px(c["spacing"])
    loaded = [f for f in faces if f["status"] == "loaded"]
    css_face = next(
        (
            n
            for n in _stack(c["family"])
            if any(normalise(f["family"]) == normalise(n) for f in loaded)
        ),
        "",
    )
    weight = float(c["weight"]) if re.fullmatch(r"\d+(\.\d+)?", c["weight"]) else float("nan")
    synthesized = False
    face_weight = ""
    if css_face:
        mine = [f for f in loaded if normalise(f["family"]) == normalise(css_face)]
        ws = sorted({str(f["weight"]) for f in mine})
        face_weight = "|".join(ws)
        singles = [float(w) for w in ws if re.fullmatch(r"\d+", w)]
        if singles and len(singles) == len(ws) and weight >= 600 and max(singles) < 600:
            synthesized = True  # static faces only: bold requested, none loaded
        if c["style"] != "normal" and not any(f["style"] != "normal" for f in mine):
            synthesized = True
    return {
        "truth_size_css": size,
        "truth_weight": weight,
        "truth_tracking_em": 0.0 if sp is None or not size else sp / size,
        "css_face": css_face,
        "face_weight": face_weight,
        "synthesized": synthesized,
        "used_family": used_name,
    }


def _flat_background(img: np.ndarray, border: int) -> bool:
    """True when the frame around the text (the outer ``border`` px) is one flat colour."""
    h, w = img.shape[:2]
    if h <= 2 * border or w <= 2 * border:
        return False
    m = np.ones((h, w), bool)
    m[border:-border, border:-border] = False
    px = img[m].astype(np.float32)
    return bool(float(px.std(axis=0).max()) < 6.0)


class _Session:
    """One browser per hinting flag, one context + page per profile."""

    def __init__(self, hinting: str, pw: Any) -> None:
        self.browser: Browser = pw.chromium.launch(
            args=[f"--font-render-hinting={hinting}"], headless=True
        )
        self.hinting = hinting

    def context(self, p: Profile) -> BrowserContext:
        v = self.browser.version
        ua = (
            f"Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
            f"Chrome/{v} {'Mobile ' if p.mobile else ''}Safari/537.36 {USER_AGENT_VERSION}"
        )
        return self.browser.new_context(
            viewport={"width": p.width, "height": p.height},
            device_scale_factor=p.dpr,
            is_mobile=p.mobile,
            has_touch=p.mobile,
            user_agent=ua,
            locale="en-US",
        )


def _used_faces(cdp: CDPSession, root: int, key: int) -> list[dict[str, Any]]:
    nid = cdp.send("DOM.querySelector", {"nodeId": root, "selector": f'[data-tt="{key}"]'})[
        "nodeId"
    ]
    if not nid:
        return []
    r = cdp.send("CSS.getPlatformFontsForNode", {"nodeId": nid})
    return list(r.get("fonts", []))


def capture_page(
    page: Page,
    url: str,
    prof: Profile,
    corpus: Corpus,
    images_dir: Path,
    page_idx: int,
    cap: int,
    rng: random.Random,
    env: dict[str, Any],
    nav_timeout_ms: int,
) -> list[dict[str, Any]]:
    """Capture up to ``cap`` samples from one page under one profile; returns label rows."""
    page.goto(url, wait_until="load", timeout=nav_timeout_ms)
    with contextlib.suppress(PlaywrightError):
        page.wait_for_load_state("networkidle", timeout=5000)
    page.evaluate("document.fonts.ready.then(() => true)")
    time.sleep(0.8)
    cdp = page.context.new_cdp_session(page)
    cdp.send("DOM.enable")
    cdp.send("CSS.enable")
    rows: list[dict[str, Any]] = []
    try:
        for scroll in (0.0, 0.9):
            if len(rows) >= cap:
                break
            page.evaluate(f"window.scrollTo(0, Math.round(window.innerHeight * {scroll}))")
            time.sleep(0.5)
            cands = page.evaluate(EXTRACT_JS, [MIN_CHARS, MAX_CHARS, LATIN])
            want = cap - len(rows)
            chosen = pick(cands, want, rng)
            if not chosen:
                continue
            faces = page.evaluate(FONTS_JS)
            root = cdp.send("DOM.getDocument", {"depth": 0})["root"]["nodeId"]
            for c in chosen:
                row = _one_sample(
                    page,
                    cdp,
                    root,
                    c,
                    faces,
                    prof,
                    corpus,
                    images_dir,
                    f"{page_idx:04d}-{prof.name}-{len(rows):02d}",
                    url,
                    env,
                )
                if row is not None:
                    rows.append(row)
    finally:
        cdp.detach()
    return rows


def _one_sample(
    page: Page,
    cdp: CDPSession,
    root: int,
    c: dict[str, Any],
    faces: list[dict[str, Any]],
    prof: Profile,
    corpus: Corpus,
    images_dir: Path,
    sid: str,
    url: str,
    env: dict[str, Any],
) -> dict[str, Any] | None:
    used = _used_faces(cdp, root, c["idx"])
    lab = classify(used, corpus)
    x, y, w, h = c["rect"]
    clip = {
        "x": max(0.0, x - PAD_CSS),
        "y": max(0.0, y - PAD_CSS),
        "width": w + 2 * PAD_CSS,
        "height": h + 2 * PAD_CSS,
    }
    clip["width"] = min(clip["width"], prof.width - clip["x"])
    png = page.screenshot(clip=clip, type="png")
    img = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        return None
    # visibility proof: the text must change pixels inside its own box (not sr-only, clipped, covered)
    sel = f'[data-tt="{c["idx"]}"]'
    page.evaluate(
        "s => { const e = document.querySelector(s); e.dataset.ttc = e.style.cssText;"
        " e.style.setProperty('color','transparent','important');"
        " e.style.setProperty('-webkit-text-fill-color','transparent','important');"
        " e.style.setProperty('text-shadow','none','important'); }",
        sel,
    )
    try:
        ref = cv2.imdecode(
            np.frombuffer(page.screenshot(clip=clip, type="png"), np.uint8), cv2.IMREAD_COLOR
        )
    finally:
        page.evaluate(
            "s => { const e = document.querySelector(s); e.style.cssText = e.dataset.ttc; delete e.dataset.ttc; }",
            sel,
        )
    if ref is None or ref.shape != img.shape:
        return None
    diff = np.abs(img.astype(np.int16) - ref.astype(np.int16)).max(axis=2) >= 40
    if int(diff.sum()) < MIN_CHANGED_PX:
        return None
    dpr = prof.dpr
    # text box inside the crop, device px (outward rounding)
    bx0, by0 = (x - clip["x"]) * dpr, (y - clip["y"]) * dpr
    bx1, by1 = bx0 + w * dpr, by0 + h * dpr
    H, W = img.shape[:2]
    bbox = [
        max(0, int(np.floor(bx0))),
        max(0, int(np.floor(by0))),
        min(W, int(np.ceil(bx1))),
        min(H, int(np.ceil(by1))),
    ]
    name = f"{sid}.png"
    (images_dir / name).write_bytes(png)
    t = truth_for(c, faces, lab.family)
    return {
        "id": sid,
        "image": f"images/{name}",
        "image_sha256": hashlib.sha256(png).hexdigest(),
        "origin": "web",
        "url": url,
        "text": c["text"],
        "text_sha256": hashlib.sha256(c["text"].encode()).hexdigest(),
        "tag": c["tag"],
        "bbox_x0": bbox[0],
        "bbox_y0": bbox[1],
        "bbox_x1": bbox[2],
        "bbox_y1": bbox[3],
        "dpr": float(dpr),
        "label_class": lab.label_class,
        "family": lab.family,
        "family_slug": lab.slug,
        "group": lab.group,
        "custom_font": lab.custom_font,
        "css_family_stack": c["family"],
        "css_weight": c["weight"],
        "css_style": c["style"],
        "css_size": c["size"],
        "css_letter_spacing": c["spacing"],
        "css_line_height": c["lineHeight"],
        "css_variation": c["variation"],
        "css_opsz": c["opsz"],
        "css_color": c["color"],
        "used_faces": json.dumps(
            sorted(used, key=lambda f: str(f.get("familyName"))), sort_keys=True
        ),
        "kind": "heading"
        if (css_px(c["size"]) or 0) >= 28
        else ("small" if (css_px(c["size"]) or 99) <= 14 else "text"),
        "flat_bg": _flat_background(img, max(2, int(PAD_CSS * dpr / 2))),
        "ink_px": int(diff.sum()),
        "profile": prof.name,
        "profile_dpr": float(dpr),
        "profile_mobile": prof.mobile,
        "profile_hinting": prof.hinting,
        "profile_viewport": f"{prof.width}x{prof.height}",
        "profile_os": env["os"],
        "profile_browser": env["browser"],
        **t,
    }


def run_capture(
    urls: Iterable[tuple[str, str]],
    opts: CaptureOptions,
    corpus: Corpus,
    progress: Callable[[int, str, int], None] | None = None,
    skip: frozenset[str] = frozenset(),
) -> list[dict[str, Any]]:
    """Capture ``(url, category)`` pairs; returns label rows (also appended to ``labels.jsonl``)."""
    images = opts.out_dir / "images"
    images.mkdir(parents=True, exist_ok=True)
    jl = opts.out_dir / "labels.jsonl"
    rows: list[dict[str, Any]] = []
    rng = random.Random(opts.seed)
    with sync_playwright() as pw:
        sessions: dict[str, _Session] = {}
        env = {"os": f"{platform.system()} {platform.release()}", "browser": ""}
        try:
            for i, (url, category) in enumerate(urls):
                if url in skip:  # finished in an earlier run (resume); the index i stays stable
                    continue
                profs = profiles_for(i, opts.profiles_per_page)
                got = 0
                errs: list[str] = []
                for prof in profs:
                    s = sessions.get(prof.hinting) or sessions.setdefault(
                        prof.hinting, _Session(prof.hinting, pw)
                    )
                    env["browser"] = f"chromium {s.browser.version}"
                    ctx = s.context(prof)
                    try:
                        page = ctx.new_page()
                        left = min(PER_PROFILE_CAP, opts.per_page_cap - got)
                        if left <= 0:
                            break
                        r = capture_page(
                            page, url, prof, corpus, images, i, left, rng, env, opts.nav_timeout_ms
                        )
                        for row in r:
                            row["category"] = category
                        got += len(r)
                        rows += r
                        with open(jl, "a") as fh:
                            for row in r:
                                fh.write(json.dumps(row, sort_keys=True, default=str) + "\n")
                    except (PlaywrightError, TimeoutError) as exc:
                        log.warning(
                            "capture failed for %s (%s): %s", url, prof.name, str(exc)[:120]
                        )
                    finally:
                        ctx.close()
                with open(opts.out_dir / "pages_done.txt", "a") as fh:
                    fh.write(url + "\n")
                with open(opts.out_dir / "pages.jsonl", "a") as fh:
                    fh.write(
                        json.dumps(
                            {
                                "i": i,
                                "url": url,
                                "category": category,
                                "samples": got,
                                "errors": errs,
                            }
                        )
                        + "\n"
                    )
                if progress:
                    progress(i, url, got)
                time.sleep(opts.delay_s)
        finally:
            for s in sessions.values():
                s.browser.close()
    return rows
