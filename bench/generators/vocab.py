"""UI-string vocabulary for Synth, with a deterministic held-out split.

Every item (phrase or word) is assigned to the ``test`` side when ``sha1(item) % 5 == 0``
(about 20%), otherwise to ``tune``. Suites ``synth-tune`` and ``synth-hinted`` draw only from
the tune side; ``synth-test`` (M5) draws only from the test side, so test strings never appear
in tune. Generated numbers/prices use a different RNG seed per suite.
"""

from __future__ import annotations

import hashlib
import random
from typing import Literal

Split = Literal["tune", "test", "gate"]

BUTTONS = [
    "Sign in",
    "Sign up",
    "Log in",
    "Log out",
    "Get started",
    "Learn more",
    "Contact us",
    "Buy now",
    "Add to cart",
    "Checkout",
    "Continue",
    "Cancel",
    "Save changes",
    "Delete",
    "Submit",
    "Subscribe",
    "Download",
    "Upload",
    "Try for free",
    "Book a demo",
    "Read more",
    "View all",
    "Next",
    "Back",
    "Apply",
    "Reset",
    "Confirm",
    "Send message",
    "Join now",
    "Open app",
    "Start trial",
    "Share",
    "Copy link",
    "Edit profile",
    "Create account",
    "Forgot password?",
    "Skip",
    "Done",
    "Update",
    "Install",
    "Explore",
    "Request access",
    "See pricing",
    "Watch video",
    "Follow",
    "Invite team",
    "Export CSV",
    "Add member",
    "Remove",
    "Retry",
]
HEADINGS = [
    "Ideas into reality",
    "Build faster with less",
    "Welcome back",
    "Your dashboard",
    "Pricing plans",
    "Simple, transparent pricing",
    "Everything you need to ship",
    "Meet the team",
    "Frequently asked questions",
    "Latest news and updates",
    "Trusted by thousands of teams",
    "Design that scales",
    "Make it yours",
    "Typography matters",
    "Settings and privacy",
    "Recent activity",
    "Getting started guide",
    "Why choose us",
    "Our mission",
    "Customer stories",
    "The future of work",
    "Hello, world",
    "Quarterly report",
    "Project overview",
    "Account security",
    "Notifications",
    "Billing history",
    "Order summary",
    "Upcoming events",
    "Featured products",
    "Shop the collection",
    "Weekly digest",
    "Release notes",
    "API reference",
    "Community forum",
    "Help center",
    "Terms of service",
    "Join the waitlist",
    "A better way to work",
    "Quick brown fox",
]
NAV = [
    "Home",
    "About",
    "Products",
    "Pricing",
    "Blog",
    "Docs",
    "Support",
    "Careers",
    "Contact",
    "Features",
    "Solutions",
    "Resources",
    "Customers",
    "Partners",
    "Login",
    "Dashboard",
    "Settings",
    "Profile",
    "Messages",
    "Notifications",
    "Search",
    "Explore",
    "Library",
    "Projects",
    "Teams",
    "Reports",
    "Analytics",
    "Billing",
    "Security",
    "Integrations",
    "Changelog",
    "Status",
    "Press",
    "Legal",
    "Privacy",
    "Terms",
    "FAQ",
    "Community",
    "Events",
    "Shop",
    "Cart",
    "Wishlist",
    "Orders",
    "Help",
    "Overview",
    "Activity",
    "Inbox",
    "Calendar",
    "Tasks",
    "Files",
]
WORDS = [
    "the",
    "quick",
    "brown",
    "fox",
    "jumps",
    "over",
    "lazy",
    "dog",
    "design",
    "system",
    "build",
    "ship",
    "faster",
    "with",
    "your",
    "team",
    "every",
    "project",
    "needs",
    "clear",
    "simple",
    "powerful",
    "tools",
    "that",
    "help",
    "you",
    "create",
    "share",
    "manage",
    "track",
    "grow",
    "learn",
    "explore",
    "discover",
    "connect",
    "collaborate",
    "update",
    "review",
    "approve",
    "publish",
    "schedule",
    "invite",
    "customers",
    "love",
    "reliable",
    "secure",
    "flexible",
    "modern",
    "fast",
    "easy",
    "free",
    "premium",
    "account",
    "settings",
    "profile",
    "payment",
    "invoice",
    "subscription",
    "notification",
    "message",
    "report",
    "dashboard",
    "analytics",
    "export",
    "import",
    "sync",
    "backup",
    "restore",
    "search",
    "filter",
    "sort",
    "select",
    "choose",
    "enter",
    "your",
    "email",
    "password",
    "address",
    "number",
    "name",
    "date",
    "today",
    "yesterday",
    "tomorrow",
    "week",
    "month",
    "year",
    "hours",
    "minutes",
    "seconds",
    "ago",
    "new",
    "popular",
    "recent",
    "featured",
    "trending",
    "saved",
    "shared",
    "archived",
    "draft",
    "complete",
    "pending",
    "failed",
    "success",
    "error",
    "warning",
    "info",
    "help",
    "about",
    "contact",
    "support",
    "waffle",
    "office",
    "fjord",
    "quartz",
    "jumpy",
    "wizard",
    "vexing",
    "pack",
    "box",
    "liquor",
    "jugs",
    "Hamburgefonstiv",
    "Illegal",
    "Wwmn",
    "typography",
    "reality",
    "ideas",
    "into",
    "welcome",
    "back",
]
SHORT = [
    "OK",
    "Go",
    "No",
    "Yes",
    "A",
    "x",
    "Hi",
    "Aa",
    "Q&A",
    "1/2",
    "3D",
    "AI",
    "UI",
    "UX",
    "FAQ",
    "Pro",
    "Max",
    "Fn",
    "Esc",
    "+",
    "12",
    "99",
    "5%",
    "$5",
    "#1",
    "v2",
    "ID",
    "TV",
    "PM",
    "AM",
    "e",
    "zz",
    "wy",
]


def _side(item: str) -> Split:
    return "test" if int(hashlib.sha1(item.encode()).hexdigest(), 16) % 5 == 0 else "tune"


def _pool(items: list[str], split: Split) -> list[str]:
    return sorted({i for i in items if _side(i) == split})


def vocab_split(split: Split) -> dict[str, list[str]]:
    """Category -> items belonging to ``split`` (sorted, deterministic).

    ``gate`` (synth-val2 / synth-unknown2): new phrases from ``vocab_gate`` plus the tune words.
    """
    if split == "gate":
        from bench.generators import vocab_gate as g

        return {
            "button": sorted(g.GATE_BUTTONS),
            "heading": sorted(g.GATE_HEADINGS),
            "nav": sorted(g.GATE_NAV),
            "word": _pool(WORDS, "tune"),
            "short": sorted(g.GATE_SHORT),
        }
    return {
        "button": _pool(BUTTONS, split),
        "heading": _pool(HEADINGS, split),
        "nav": _pool(NAV, split),
        "word": _pool(WORDS, split),
        "short": _pool(SHORT, split),
    }


def _number(rng: random.Random) -> str:
    kind = rng.randrange(5)
    if kind == 0:
        return f"${rng.randint(1, 999)}.{rng.randint(0, 99):02d}"
    if kind == 1:
        return f"{rng.randint(1, 99)},{rng.randint(0, 999):03d}"
    if kind == 2:
        return f"{rng.randint(0, 100)}%"
    if kind == 3:
        return f"{rng.randint(1, 12):02d}:{rng.randint(0, 59):02d}"
    return f"#{rng.randint(1000, 99999)}"


def make_short_text(rng: random.Random) -> tuple[str, str]:
    """One 1-3 character string for ``synth-short2``: new short words and small numbers."""
    from bench.generators import vocab_gate as g

    return rng.choice(g.GATE_SHORT2), "short"


def make_text(rng: random.Random, split: Split = "tune") -> tuple[str, str]:
    """Return ``(text, category)``; 1-40 Latin characters."""
    v = vocab_split(split)
    cat = rng.choices(
        ["button", "heading", "nav", "body", "number", "short"], [18, 18, 14, 22, 16, 12]
    )[0]
    if cat == "number":
        text = _number(rng)
    elif cat == "body":
        words: list[str] = []
        target = rng.randint(8, 40)
        while len(" ".join(words)) < target:
            words.append(rng.choice(v["word"]))
        text = " ".join(words)
        while len(text) > 40:
            words.pop()
            text = " ".join(words)
        if rng.random() < 0.5 and text:
            text = text[0].upper() + text[1:]
    else:
        key = {"button": "button", "heading": "heading", "nav": "nav", "short": "short"}[cat]
        text = rng.choice(v[key])
    return text[:40].strip() or "a", cat
