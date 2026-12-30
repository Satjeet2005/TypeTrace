"""Corpus-expansion prep (Agent B, plan docs/plans/B-2.md): candidate list, licence vetting, download.

``select``  builds the vetted list of the most-viewed Latin Google Fonts families that are not in
            ``configs/corpus.toml``, downloads them into ``--work`` and verifies the licences and
            outlines. Writes ``docs/proposals/B-corpus-expansion.{toml,md}``.
``fetch``   downloads exactly the vetted list (TTFs, licence files, METADATA.pb) from the pinned
            commit into ``--dest``. Agent A passes ``--dest data/fonts`` at integration time.

Network use is allowed in ``scripts/``. Nothing here indexes anything or touches ``data/fonts``,
``configs/`` or the engine.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tomllib
import urllib.request
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "data-b" / "expansion"
PROPOSALS = ROOT / "docs" / "proposals"
LIST_TOML = PROPOSALS / "B-corpus-expansion.toml"
LICENSE_DIRS = {"OFL": "ofl", "APACHE2": "apache", "UFL": "ufl"}
ACCEPTED = ("OFL-1.1", "Apache-2.0", "UFL-1.0")
MAX_FAMILY_MB = 6.0
TARGET = 100
STATS_URL = "https://fonts.google.com/metadata/stats"
CATALOGUE_URL = "https://fonts.google.com/metadata/fonts"
UA = {"User-Agent": "TypeTraceEval/0.1"}
LICENCE_FILES = {"OFL.txt", "LICENSE.txt", "UFL.txt", "METADATA.pb"}


def norm(name: str) -> str:
    """Lower-case alphanumerics: ``"Noto Sans"`` == ``"notosans"``."""
    return re.sub(r"[^a-z0-9]", "", name.lower())


@dataclass(frozen=True)
class Cand:
    name: str
    slug: str
    views: int  # 1-year views
    category: str
    license_dir: str  # ofl / apache / ufl
    path: str  # e.g. ofl/inter
    ttf_bytes: int
    files: tuple[str, ...]


def strip_xssi(raw: str) -> object:
    """Google's metadata endpoints prefix the JSON with ``)]}'``."""
    return json.loads(raw[raw.index("\n") + 1 :] if raw.startswith(")]}'") else raw)


def year_views(stats: list[dict]) -> dict[str, int]:  # type: ignore[type-arg]
    return {s["family"]: int(s["viewsByDateRange"]["year"]["views"]) for s in stats}


def latin_text_families(catalogue: list[dict]) -> dict[str, dict]:  # type: ignore[type-arg]
    """Catalogue entries that are open, Latin-primary text families (no icon/symbol sets)."""
    out = {}
    for f in catalogue:
        if f.get("primaryScript"):
            continue
        if "latin" not in f.get("subsets", []):
            continue
        if not f.get("isOpenSource", False):
            continue
        if re.search(r"icon|symbol", f["family"], re.I):
            continue
        out[f["family"]] = f
    return out


def rank_missing(
    views: dict[str, int],
    latin: dict[str, dict],  # type: ignore[type-arg]
    known: set[str],
) -> list[tuple[str, int]]:
    """``(family, 1-year views)`` for Latin text families not in ``known`` (normalised names or
    slugs), most viewed first (ties by name)."""
    rows = [(n, views.get(n, 0)) for n in latin if norm(n) not in known and n in views]
    return sorted(rows, key=lambda r: (-r[1], r[0]))


def view_share(views: dict[str, int], names: set[str], universe: set[str]) -> float:
    """Share of the 1-year views of ``universe`` that ``names`` account for."""
    tot = sum(v for n, v in views.items() if n in universe)
    return sum(v for n, v in views.items() if n in names and n in universe) / tot if tot else 0.0


# ---- repository access -----------------------------------------------------------------


def http(url: str) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90) as r:
        return r.read()  # type: ignore[no-any-return]


def git(clone: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=clone, check=True, capture_output=True, text=True
    ).stdout


def ensure_clone(clone: Path, commit: str, paths: list[str]) -> None:
    if not (clone / ".git").exists():
        clone.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["git", "clone", "-q", "--filter=blob:none", "--no-checkout",
             "https://github.com/google/fonts.git", str(clone)],
            check=True,
        )  # fmt: skip
    subprocess.run(["git", "fetch", "-q", "origin", commit], cwd=clone, check=True)
    git(clone, "sparse-checkout", "set", "--no-cone", *paths)
    git(clone, "checkout", "-q", "--detach", commit)


def tree(commit: str) -> dict[str, dict[str, int | list[str]]]:
    """Per family directory: total TTF bytes and file names (GitHub tree API)."""
    t = json.loads(
        http(f"https://api.github.com/repos/google/fonts/git/trees/{commit}?recursive=1")
    )
    if t.get("truncated"):
        sys.exit("GitHub tree listing truncated")
    out: dict[str, dict[str, int | list[str]]] = {}
    for e in t["tree"]:
        p = e["path"]
        if e["type"] == "blob" and p.endswith(".ttf") and p.split("/")[0] in LICENSE_DIRS.values():
            d, name = p.rsplit("/", 1)
            ent = out.setdefault(d, {"bytes": 0, "files": []})
            ent["bytes"] = int(ent["bytes"]) + int(e["size"])  # type: ignore[call-overload]
            ent["files"].append(name)  # type: ignore[union-attr]
    return out


def metadata_of(clone: Path, d: str) -> dict[str, str]:
    p = clone / d / "METADATA.pb"
    text = p.read_text() if p.exists() else ""
    get = lambda k: m.group(1) if (m := re.search(rf'^{k}: "(.*)"', text, re.M)) else ""  # noqa: E731
    return {
        "name": get("name"), "license": get("license"), "category": get("category"),
        "latin": '"latin"' in text, "normal": bool(re.search(r'style: "normal"', text)),
    }  # fmt: skip


def read_corpus_names() -> tuple[set[str], set[str], dict[str, str], str]:
    """``(indexed names+slugs, holdout names+slugs, holdout name->slug, pinned commit)``, normalised."""
    cfg = tomllib.loads((ROOT / "configs" / "corpus.toml").read_text())
    idx = {norm(e["name"]) for e in cfg["indexed"]} | {norm(e["slug"]) for e in cfg["indexed"]}
    hold = {norm(e["name"]) for e in cfg["holdout"]} | {norm(e["slug"]) for e in cfg["holdout"]}
    return idx, hold, {e["name"]: e["slug"] for e in cfg["holdout"]}, str(cfg["source_commit"])


# ---- select ---------------------------------------------------------------------------


def cmd_select(a: argparse.Namespace) -> None:
    sys.path.insert(0, str(ROOT))
    from bench.capture.twins import index_signatures
    from typetrace.fonts.loader import load_font_info
    from typetrace.index.corpus import latin_signature

    WORK.mkdir(parents=True, exist_ok=True)
    stats_raw = WORK / "stats.raw"
    cat_raw = WORK / "fonts.raw"
    if a.refresh or not stats_raw.exists():
        stats_raw.write_bytes(http(STATS_URL))
        cat_raw.write_bytes(http(CATALOGUE_URL))
    views = year_views(strip_xssi(stats_raw.read_text()))  # type: ignore[arg-type]
    cat = strip_xssi(cat_raw.read_text())["familyMetadataList"]  # type: ignore[index,call-overload]
    latin = latin_text_families(cat)
    known_idx, known_hold, hold_map, corpus_commit = read_corpus_names()
    ranking = rank_missing(views, latin, known_idx | known_hold)
    commit = (
        a.commit
        or json.loads(http("https://api.github.com/repos/google/fonts/commits/main"))["sha"]
    )
    sizes = tree(commit)
    clone = WORK / "gf"
    ensure_clone(clone, commit, [f"/{d}/*/METADATA.pb" for d in LICENSE_DIRS.values()])
    by_name: dict[str, tuple[str, dict[str, str]]] = {}
    for d in sizes:
        md = metadata_of(clone, d)
        if md["name"]:
            by_name[md["name"]] = (d, md)

    idx_sigs = index_signatures()  # signature -> indexed slugs
    hold_sigs = {}
    for name, slug in hold_map.items():
        d = ROOT / "data" / "fonts" / slug
        files = sorted(d.glob("*.ttf")) if d.exists() else []
        reg = next(
            (f for f in files if "regular" in f.name.lower() or "[" in f.name),
            files[0] if files else None,
        )
        sig = latin_signature(reg) if reg else None
        if sig:
            hold_sigs[sig] = name

    vetted: list[dict[str, object]] = []
    covered: list[dict[str, object]] = []
    excluded: list[dict[str, object]] = []

    def exclude(name: str, rank: int, why: str) -> None:
        excluded.append({"name": name, "rank": rank, "views": views.get(name, 0), "reason": why})

    for rank, (name, v) in enumerate(ranking, start=1):
        if len(vetted) >= TARGET:
            break
        hit = by_name.get(name)
        if hit is None:
            exclude(
                name,
                rank,
                "not in the repository (no ofl/apache/ufl directory at the pinned commit)",
            )
            continue
        d, md = hit
        if md["license"] not in LICENSE_DIRS:
            exclude(name, rank, f"METADATA licence {md['license']!r} not OFL/APACHE2/UFL")
            continue
        if not (md["latin"] and md["normal"]):
            exclude(name, rank, "no latin subset or no normal-style file")
            continue
        s = sizes[d]
        if int(s["bytes"]) > MAX_FAMILY_MB * 1e6:  # type: ignore[call-overload]
            exclude(
                name,
                rank,
                f"TTF total {int(s['bytes']) / 1e6:.1f} MB over the {MAX_FAMILY_MB:g} MB limit",
            )  # type: ignore[call-overload]
            continue
        dest = WORK / "fonts" / d.split("/")[1]
        download_family(clone, commit, d, dest)
        ttfs = sorted(dest.glob("*.ttf"))
        if not ttfs:
            exclude(name, rank, "no TTF after download")
            continue
        reg = next((f for f in ttfs if "regular" in f.name.lower()), None) or next(
            (f for f in ttfs if "[" in f.name and "italic" not in f.name.lower()), ttfs[0]
        )
        # licence: three checks must agree on an accepted SPDX id
        spdx = load_font_info(reg, check_license=False).license
        want = {"OFL": "OFL-1.1", "APACHE2": "Apache-2.0", "UFL": "UFL-1.0"}[md["license"]]
        if spdx not in ACCEPTED or d.split("/")[0] != LICENSE_DIRS[md["license"]]:
            exclude(
                name,
                rank,
                f"licence check fails: METADATA {md['license']}, directory {d.split('/')[0]}, detected {spdx}",
            )
            shutil.rmtree(dest, ignore_errors=True)
            continue
        # METADATA and the font file may name two accepted licences (e.g. Roboto Condensed: METADATA
        # OFL, name table Apache-2.0); the index builder reads the file, both are permitted: keep, note
        note = "" if spdx == want else f"METADATA says {want}, the font file says {spdx}"
        sig = latin_signature(reg)
        if sig in hold_sigs:
            exclude(name, rank, f"Latin outlines identical to held-out family {hold_sigs[sig]}")
            shutil.rmtree(dest, ignore_errors=True)
            continue
        if sig in idx_sigs:
            covered.append({"name": name, "rank": rank, "views": v, "twin_of": idx_sigs[sig][0]})
            shutil.rmtree(dest, ignore_errors=True)
            continue
        vetted.append(
            {
                "name": name, "slug": d.split("/")[1], "license": md["license"],
                "category": md["category"], "path": d, "rank": rank, "views": v,
                "spdx_detected": spdx, "note": note, "ttf_mb": round(int(s["bytes"]) / 1e6, 2),  # type: ignore[call-overload]
            }
        )  # fmt: skip
        print(f"[{len(vetted):3d}/{TARGET}] rank {rank:4d} {name}", flush=True)

    write_outputs(
        commit,
        corpus_commit,
        vetted,
        covered,
        excluded,
        views,
        latin,
        known_idx,
        known_hold,
        idx_sigs,
    )


def decisions(
    excluded: list[dict[str, object]], vetted: list[dict[str, object]], total: int
) -> list[str]:
    """Items that need a human decision (size limit, licence notes)."""
    big = [e for e in excluded if "over the" in str(e["reason"])]
    out = []
    if big:
        sh = sum(int(e["views"]) for e in big) / total * 100  # type: ignore[call-overload]
        out.append(
            f"- **Size limit.** {len(big)} head families exceed the 6 MB eligibility limit of `fetch_fonts.py` "
            f"and carry {sh:.1f}% of Latin 1-year views: "
            + ", ".join(
                f"{e['name']} ({e['reason'].split('total ')[1].split(' ')[0]} MB, {100 * int(e['views']) / total:.2f}%)"
                for e in big
            )  # type: ignore[call-overload,attr-defined]
            + ". Raising the limit (or indexing a Latin-only subset of the files) is an index-builder decision; "
            "I did not change it."
        )
    notes = [v for v in vetted if v["note"]]
    for v in notes:
        out.append(
            f"- **Licence note, {v['name']}:** {v['note']}. Both are accepted by invariant 5; the builder reads the file."
        )
    return out or ["- none"]


def download_family(clone: Path, commit: str, d: str, dest: Path) -> None:
    git(clone, "sparse-checkout", "add", f"/{d}/")
    git(clone, "checkout", "-q")
    dest.mkdir(parents=True, exist_ok=True)
    for p in sorted((clone / d).iterdir()):
        if p.suffix == ".ttf" or p.name in LICENCE_FILES:
            shutil.copy2(p, dest / p.name)


def toml_str(s: str) -> str:
    return json.dumps(s)


def write_outputs(
    commit: str,
    corpus_commit: str,
    vetted: list[dict[str, object]],
    covered: list[dict[str, object]],
    excluded: list[dict[str, object]],
    views: dict[str, int],
    latin: dict[str, dict],  # type: ignore[type-arg]
    known_idx: set[str],
    known_hold: set[str],
    idx_sigs: dict[str, list[str]],
) -> None:
    PROPOSALS.mkdir(parents=True, exist_ok=True)
    total = sum(v for n, v in views.items() if n in latin)
    names_idx = {n for n in latin if norm(n) in known_idx}
    names_hold = {n for n in latin if norm(n) in known_hold}
    names_cov = {str(c["name"]) for c in covered}
    names_new = {str(v["name"]) for v in vetted}
    sh = lambda ns: 100 * sum(views.get(n, 0) for n in ns) / total  # noqa: E731
    lines = [
        "# Generated by scripts/expansion_list.py select. Do not edit by hand.",
        f"source_commit = {toml_str(commit)}",
        'source_repo = "https://github.com/google/fonts.git"',
        f"corpus_source_commit = {toml_str(corpus_commit)}",
        "",
        "vetted = [",
    ]
    for v in vetted:
        lines.append(
            f'  {{ name = {toml_str(str(v["name"]))}, slug = "{v["slug"]}", license = "{v["license"]}", '
            f"category = {toml_str(str(v['category']))}, rank = {v['rank']}, "
            f"views_share = {100 * int(v['views']) / total:.3f} }},"  # type: ignore[call-overload]
        )
    lines.append("]")
    LIST_TOML.write_text("\n".join(lines) + "\n")
    cum, rows = 0.0, []
    for i, v in enumerate(vetted, start=1):
        s = 100 * int(v["views"]) / total  # type: ignore[call-overload]
        cum += s
        rows.append(
            f"| {i} | {v['rank']} | {v['name']} | {v['license']}/{v['spdx_detected']}{' (note)' if v['note'] else ''} | {s:.2f}% | {cum:.1f}% |"
        )
    md = [
        "# B-corpus-expansion: vetted top-100 missing Google Fonts families (proposal for Agent A)",
        "",
        f"Generated by `scripts/expansion_list.py select` at google/fonts commit `{commit[:10]}` (the current "
        f"index was built from `{corpus_commit[:10]}`). Nothing here was indexed. List: "
        "`docs/proposals/B-corpus-expansion.toml` (entry format of `configs/corpus.toml`).",
        "",
        "## Method",
        "",
        "Usage = Google Fonts' own 1-year views per family (`fonts.google.com/metadata/stats`), joined to the catalogue. "
        "Universe = open-source, Latin-primary text families with a `latin` subset (no icon sets). A candidate "
        "is walked in order of views and kept when it is: not in `indexed` or `holdout` of `configs/corpus.toml`; in "
        "the repository with licence directory, `METADATA.pb` licence and the font's own name table or licence file "
        "all agreeing on OFL-1.1, Apache-2.0 or UFL-1.0; within the 6 MB eligibility limit of `fetch_fonts.py`; not "
        "outline-identical to a held-out family; not outline-identical to an indexed family (then it is already "
        "covered through its equivalence group). The walk stops at 100 kept families.",
        "",
        "## Coverage (share of 1-year views of Latin-primary text families)",
        "",
        "| set | share |",
        "|---|---|",
        f"| indexed families | {sh(names_idx):.1f}% |",
        f"| held out (never indexed) | {sh(names_hold):.1f}% |",
        f"| missing families that are outline twins of an indexed design (already recognisable) | {sh(names_cov):.1f}% ({len(covered)} families) |",
        f"| **covered today (indexed + twins)** | **{sh(names_idx | names_cov):.1f}%** |",
        f"| the {len(vetted)} vetted families added | +{sh(names_new):.1f}% |",
        f"| **covered after** | **{sh(names_idx | names_cov | names_new):.1f}%** |",
        "",
        "## Already covered through an outline twin (not added)",
        "",
        "| rank | family | views share | identical to indexed |",
        "|---|---|---|---|",
        *[
            f"| {c['rank']} | {c['name']} | {100 * int(c['views']) / total:.2f}% | {c['twin_of']} |"
            for c in covered
        ],  # type: ignore[call-overload]
        "",
        "## Excluded while walking the ranking",
        "",
        "| rank | family | views share | reason |",
        "|---|---|---|---|",
        *[
            f"| {e['rank']} | {e['name']} | {100 * int(e['views']) / total:.2f}% | {e['reason']} |"
            for e in excluded
        ],  # type: ignore[call-overload]
        "",
        "## Decisions for Agent A",
        "",
        *decisions(excluded, vetted, total),
        "",
        "## The vetted list",
        "",
        "| # | rank | family | licence (METADATA/detected) | views share | cumulative |",
        "|---|---|---|---|---|---|",
        *rows,
        "",
    ]
    (PROPOSALS / "B-corpus-expansion.md").write_text("\n".join(md))
    print(f"vetted {len(vetted)}, covered-by-twin {len(covered)}, excluded {len(excluded)}")


# ---- fetch ----------------------------------------------------------------------------


def cmd_fetch(a: argparse.Namespace) -> None:
    cfg = tomllib.loads(LIST_TOML.read_text())
    dest = Path(a.dest)
    clone = WORK / "gf-fetch"
    paths = {e["slug"]: f"{LICENSE_DIRS[e['license']]}/{e['slug']}" for e in cfg["vetted"]}
    ensure_clone(clone, cfg["source_commit"], [f"/{p}/" for p in paths.values()])
    for slug, d in sorted(paths.items()):
        out = dest / slug
        out.mkdir(parents=True, exist_ok=True)
        for p in sorted((clone / d).iterdir()):
            if p.suffix == ".ttf" or p.name in LICENCE_FILES:
                shutil.copy2(p, out / p.name)
    total = sum(p.stat().st_size for p in dest.rglob("*.ttf"))
    print(
        f"{len(paths)} families into {dest} ({total / 1e6:.0f} MB of TTF) at {cfg['source_commit'][:10]}"
    )


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("select")
    s.add_argument("--commit", default=None)
    s.add_argument(
        "--refresh", action="store_true", help="re-download the stats and catalogue JSON"
    )
    f = sub.add_parser("fetch")
    f.add_argument(
        "--dest", required=True, help="e.g. data/fonts (Agent A) or data-b/expansion/fonts"
    )
    a = ap.parse_args()
    (cmd_select if a.cmd == "select" else cmd_fetch)(a)


if __name__ == "__main__":
    main()
