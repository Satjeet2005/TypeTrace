"""Select the M3 font corpus from the Google Fonts repository and download it.

Network use is allowed here (scripts/ is not part of the engine). Reproducible: the selection
depends only on the pinned repository commit and the rule below.

Rule (documented in docs/DECISIONS.md):
  eligible = licence in {OFL, APACHE2, UFL}, "latin" subset, at least one ``normal`` style file,
             total TTF size <= MAX_FAMILY_MB, not a symbol/icon family.
  1. The MUST_INCLUDE families (the owner's list) are always indexed.
  2. Per category, remaining eligible families are ordered by sha1("typetrace-corpus-v1:" + name)
     and taken until the category quota (QUOTAS) is reached.
  3. The next HOLDOUT_QUOTAS families per category in the same order are held out (never indexed;
     for the Unknown suite).

Usage:  uv run python scripts/fetch_fonts.py [--select-only] [--commit SHA]
Writes configs/corpus.toml and downloads TTFs + licence files into data/fonts/<slug>/.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import urllib.request
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "data" / "cache" / "google-fonts"
OUT = ROOT / "data" / "fonts"
CONFIG = ROOT / "configs" / "corpus.toml"
REPO = "https://github.com/google/fonts.git"
LICENSE_DIRS = {"OFL": "ofl", "APACHE2": "apache", "UFL": "ufl"}
MAX_FAMILY_MB = 6.0

MUST_INCLUDE = [
    "Inter", "Roboto", "Open Sans", "Manrope", "Poppins", "Lato", "Montserrat", "Nunito",
    "Work Sans", "DM Sans", "IBM Plex Sans", "Source Sans 3", "Lora", "Merriweather",
    "Playfair Display", "JetBrains Mono", "Fira Code",
]  # fmt: skip
QUOTAS = {"SANS_SERIF": 130, "SERIF": 80, "MONOSPACE": 25, "DISPLAY": 35, "HANDWRITING": 30}
HOLDOUT_QUOTAS = {"SANS_SERIF": 13, "SERIF": 8, "MONOSPACE": 3, "DISPLAY": 3, "HANDWRITING": 3}


@dataclass(frozen=True)
class Family:
    name: str
    slug: str
    license: str
    category: str
    path: str  # e.g. ofl/inter
    ttf_bytes: int
    files: tuple[str, ...]


def git(*args: str, cwd: Path = CACHE) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout


def api(url: str) -> dict:  # type: ignore[type-arg]
    with urllib.request.urlopen(url, timeout=60) as r:
        return json.load(r)  # type: ignore[no-any-return]


def resolve_commit(commit: str | None) -> str:
    """Pin the commit (default: current main head)."""
    return commit or str(api("https://api.github.com/repos/google/fonts/commits/main")["sha"])


def ttf_sizes(commit: str) -> tuple[dict[str, int], dict[str, list[str]]]:
    """TTF sizes per family directory from the GitHub tree API (no blob download needed)."""
    tree = api(f"https://api.github.com/repos/google/fonts/git/trees/{commit}?recursive=1")
    if tree.get("truncated"):
        sys.exit("GitHub tree listing truncated")
    sizes: dict[str, int] = {}
    names: dict[str, list[str]] = {}
    for e in tree["tree"]:
        path = e["path"]
        if (
            e["type"] == "blob"
            and path.endswith(".ttf")
            and path.split("/")[0] in LICENSE_DIRS.values()
        ):
            d, name = path.rsplit("/", 1)
            sizes[d] = sizes.get(d, 0) + e["size"]
            names.setdefault(d, []).append(name)
    return sizes, names


def ensure_clone(commit: str) -> None:
    if not (CACHE / ".git").exists():
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["git", "clone", "-q", "--filter=blob:none", "--no-checkout", REPO, str(CACHE)],
            check=True,
        )
    git(
        "sparse-checkout",
        "set",
        "--no-cone",
        *[f"/{d}/*/METADATA.pb" for d in LICENSE_DIRS.values()],
    )
    subprocess.run(["git", "fetch", "-q", "origin", commit], cwd=CACHE, check=True)
    git("checkout", "-q", "--detach", commit)


def read_families(sizes: dict[str, int], names: dict[str, list[str]]) -> list[Family]:
    out = []
    for mpath in sorted((CACHE).glob("*/*/METADATA.pb")):
        text = mpath.read_text()
        d = mpath.parent.relative_to(CACHE).as_posix()
        name = re.search(r'^name: "(.*)"', text, re.M)
        lic = re.search(r'^license: "(.*)"', text, re.M)
        cat = re.search(r'^category: "(.*)"', text, re.M)
        if not (name and lic and cat) or lic.group(1) not in LICENSE_DIRS:
            continue
        if '"latin"' not in text or not re.search(r'style: "normal"', text):
            continue
        if re.search(r"icon|symbol", name.group(1), re.I):
            continue
        if d not in sizes or (sizes[d] > MAX_FAMILY_MB * 1e6 and name.group(1) not in MUST_INCLUDE):
            continue
        out.append(
            Family(
                name.group(1),
                d.split("/")[1],
                lic.group(1),
                cat.group(1),
                d,
                sizes[d],
                tuple(sorted(names[d])),
            )
        )
    return out


def order_key(f: Family) -> str:
    return hashlib.sha1(f"typetrace-corpus-v1:{f.name}".encode()).hexdigest()


def select(fams: list[Family]) -> tuple[list[Family], list[Family]]:
    by_name = {f.name: f for f in fams}
    missing = [n for n in MUST_INCLUDE if n not in by_name]
    if missing:
        sys.exit(f"must-include families not found/eligible: {missing}")
    chosen = [by_name[n] for n in MUST_INCLUDE]
    held: list[Family] = []
    for cat, quota in QUOTAS.items():
        pool = sorted((f for f in fams if f.category == cat), key=order_key)
        have = [f for f in chosen if f.category == cat]
        rest = [f for f in pool if f not in have]
        take = rest[: max(0, quota - len(have))]
        chosen += take
        held += rest[len(take) : len(take) + HOLDOUT_QUOTAS[cat]]
    key = lambda f: f.name.lower()  # noqa: E731
    return sorted(chosen, key=key), sorted(held, key=key)


def write_config(commit: str, chosen: list[Family], held: list[Family]) -> None:
    def block(title: str, fams: list[Family]) -> str:
        rows = "".join(
            f'  {{ name = "{f.name}", slug = "{f.slug}", license = "{f.license}", '
            f'category = "{f.category}" }},\n'
            for f in fams
        )
        return f"{title} = [\n{rows}]\n"

    CONFIG.write_text(
        "# Generated by scripts/fetch_fonts.py. Do not edit by hand.\n"
        f'source_commit = "{commit}"\nsource_repo = "{REPO}"\n\n'
        + block("indexed", chosen)
        + "\n# Never indexed; used only for the Unknown suite.\n"
        + block("holdout", held)
    )


def download(fams: list[Family]) -> None:
    git("sparse-checkout", "set", "--no-cone", *[f"/{f.path}/" for f in fams])
    git("checkout", "-q")
    for f in fams:
        dst = OUT / f.slug
        dst.mkdir(parents=True, exist_ok=True)
        src = CACHE / f.path
        for p in sorted(src.iterdir()):
            if p.suffix == ".ttf" or p.name in {"OFL.txt", "LICENSE.txt", "UFL.txt", "METADATA.pb"}:
                shutil.copy2(p, dst / p.name)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--select-only", action="store_true")
    ap.add_argument("--commit", default=None)
    args = ap.parse_args()
    commit = resolve_commit(args.commit)
    sizes, names = ttf_sizes(commit)
    ensure_clone(commit)
    fams = read_families(sizes, names)
    chosen, held = select(fams)
    write_config(commit, chosen, held)
    print(f"eligible {len(fams)}, indexed {len(chosen)}, holdout {len(held)} @ {commit[:10]}")
    if not args.select_only:
        download(chosen + held)
        total = sum(p.stat().st_size for p in OUT.rglob("*.ttf"))
        print(f"downloaded to {OUT} ({total / 1e6:.0f} MB of TTF)")


if __name__ == "__main__":
    main()
