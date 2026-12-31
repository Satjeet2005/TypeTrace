"""Command line of the capture tooling: ``python -m bench.capture <command>``."""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

import pandas as pd

from bench.capture import candidates as cand_mod
from bench.capture import pages
from bench.capture.label import Corpus

DATA_B = Path(__file__).resolve().parents[2] / "data-b"
MANIFESTS = Path(__file__).resolve().parent / "manifests"
MANIFEST_COLS = [
    "id", "origin", "url", "category", "image_sha256", "text_sha256", "label_class", "family",
    "family_slug", "group", "profile", "profile_dpr", "profile_hinting", "profile_os",
    "truth_size_css", "truth_weight", "truth_tracking_em", "synthesized", "flat_bg",
]  # fmt: skip


def finalize(out_dir: Path, name: str, extra: dict[str, object]) -> pd.DataFrame:
    """``labels.jsonl`` -> ``labels.parquet`` plus the committed manifest (no images, no text)."""
    rows = [json.loads(x) for x in (out_dir / "labels.jsonl").read_text().splitlines()]
    df = pd.DataFrame(rows)
    df.to_parquet(out_dir / "labels.parquet", index=False)
    MANIFESTS.mkdir(parents=True, exist_ok=True)
    cols = [c for c in MANIFEST_COLS if c in df]
    man = {**extra, "samples": df[cols].to_dict("records")}
    (MANIFESTS / f"{name}.json").write_text(
        json.dumps(man, indent=1, sort_keys=True, default=str) + "\n"
    )
    return df


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m bench.capture")
    sub = ap.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("candidates", help="draft data-b/url-candidates.csv for approval")
    c.add_argument("--tranco", type=int, default=400)
    c.add_argument("--out", type=Path, default=DATA_B / "url-candidates.csv")

    c2 = sub.add_parser(
        "candidates2", help="draft data-b/url-candidates-2.csv (hosts disjoint from batch 1)"
    )
    c2.add_argument("--tranco", type=int, default=8000)
    c2.add_argument("--top-sites", type=int, default=700)
    c2.add_argument("--out", type=Path, default=DATA_B / "url-candidates-2.csv")

    p = sub.add_parser("capture", help="capture approved URLs")
    p.add_argument("--urls", type=Path, default=DATA_B / "url-candidates.csv")
    p.add_argument("--name", required=True)
    p.add_argument("--limit", type=int, default=0, help="first N approved pages (pilot)")
    p.add_argument("--per-page", type=int, default=pages_cap())
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--max-pages", type=int, default=pages.MAX_PAGES, help="owner-approved page cap")
    p.add_argument("--resume", action="store_true", help="continue an interrupted run of --name")

    fz = sub.add_parser("freeze", help="freeze a captured set as gate-only (real-eval2)")
    fz.add_argument("--manifest", type=Path, default=MANIFESTS / "real-eval2.json")
    fz.add_argument("--verify", action="store_true")

    i = sub.add_parser("import", help="import real screenshots + labels.csv")
    i.add_argument("folder", type=Path)
    i.add_argument("--name", required=True)

    e = sub.add_parser("eval", help="run an engine checkout on a dataset")
    e.add_argument("dataset", type=Path)
    e.add_argument("--engine-root", type=Path, default=Path(__file__).resolve().parents[2])
    e.add_argument("--label", default="")
    e.add_argument("--use-label-text", action="store_true")
    e.add_argument("--dpr-unknown", action="store_true")
    e.add_argument("--limit", type=int, default=0)

    t = sub.add_parser("twins", help="(re)build twins.json: verified index twins of system faces")
    t.add_argument("datasets", nargs="+", type=Path)

    v = sub.add_parser("review", help="contact sheet of N random crops with labels")
    v.add_argument("dataset", type=Path)
    v.add_argument("-n", type=int, default=20)
    v.add_argument("--seed", type=int, default=7)

    sp = sub.add_parser("split", help="freeze (or verify) the real-calib / real-eval page split")
    sp.add_argument("manifest", type=Path)
    sp.add_argument("--verify", action="store_true")

    su = sub.add_parser("summary", help="headline numbers of one split part as JSON")
    su.add_argument("results", nargs="+")
    su.add_argument("--part", required=True, choices=["all", "real-calib", "real-eval"])
    su.add_argument("--manifest", type=Path, default=MANIFESTS / "web500.json")
    su.add_argument("--out", type=Path, required=True)

    r = sub.add_parser("compare", help="compare result files (label=path ...)")
    r.add_argument("results", nargs="+")
    r.add_argument("--out", type=Path)
    r.add_argument("--part", choices=["real-calib", "real-eval"], help="restrict to one split part")
    r.add_argument("--manifest", type=Path, default=MANIFESTS / "web500.json")

    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    if a.cmd == "candidates":
        rows = cand_mod.build(a.tranco, DATA_B / "cache" / "tranco.zip")
        pages.write_candidates(a.out, rows)
        print(f"{len(rows)} candidates, {sum(r.robots_ok for r in rows)} robots-ok -> {a.out}")
    elif a.cmd == "candidates2":
        from bench.capture import candidates2

        rows = candidates2.build2(
            DATA_B / "url-candidates.csv",
            MANIFESTS / "web500.json",
            DATA_B / "cache" / "tranco.zip",
            a.tranco,
            a.top_sites,
        )
        pages.write_candidates(a.out, rows)
        print(f"{len(rows)} candidates, {sum(r.robots_ok for r in rows)} robots-ok -> {a.out}")
    elif a.cmd == "capture":
        from bench.capture.capture import CaptureOptions, run_capture

        approved = pages.read_approved(a.urls, a.max_pages)
        if a.limit:
            approved = pages.spread(approved, a.limit, a.seed)
        out = DATA_B / "real" / a.name
        done = out / "pages_done.txt"
        skip = frozenset(done.read_text().split()) if a.resume and done.exists() else frozenset()
        if (out / "labels.jsonl").exists() and not a.resume:
            raise SystemExit(f"{out} already has captures; choose a new --name")
        opts = CaptureOptions(out_dir=out, per_page_cap=a.per_page, seed=a.seed)
        run_capture(
            [(c.url, c.category) for c in approved], opts, Corpus.load(),
            skip=skip,
            progress=lambda n, u, k: print(f"[{n + 1}/{len(approved)}] {u}: {k} samples", flush=True),
        )  # fmt: skip
        df = finalize(
            out,
            a.name,
            {"name": a.name, "url_list_sha256": pages.file_sha256(a.urls), "pages": len(approved)},
        )
        print(df.label_class.value_counts().to_string())
    elif a.cmd == "freeze":
        from bench.capture import freeze as fr

        if a.verify:
            print("ok" if fr.verify(a.manifest) else "MISMATCH")
        else:
            print(json.dumps(fr.freeze(a.manifest), indent=1))
    elif a.cmd == "import":
        from bench.capture.import_real import import_folder

        out = DATA_B / "real" / a.name
        import_folder(a.folder, out, Corpus.load())
        df = finalize(out, a.name, {"name": a.name, "source": "import"})
        print(df.label_class.value_counts().to_string())
    elif a.cmd == "eval":
        from bench.capture import eval as ev

        label = a.label or ev.git_sha(a.engine_root)
        an = ev.make_engine_analyzer(a.engine_root, a.use_label_text, not a.dpr_unknown)
        df = ev.run(a.dataset, an, a.limit or None)
        df["engine"] = label
        path = a.dataset / f"results-{label}.parquet"
        df.to_parquet(path, index=False)
        (a.dataset / f"report-{label}.md").write_text(
            ev.report(df, f"{a.dataset.name}: engine {label}")
        )
        print(f"wrote {path}")
    elif a.cmd == "twins":
        from bench.capture import twins as tw

        fams: list[str] = []
        for ds in a.datasets:
            lab = pd.read_parquet(ds / "labels.parquet")
            fams += lab.loc[lab.label_class == "system", "family"].astype(str).tolist()
        m = tw.build_twin_map(fams)
        tw.TWIN_FILE.write_text(json.dumps(m, indent=1, sort_keys=True) + "\n")
        for v in m.values():
            print(f"{v['family']:<24} -> {v['slug'] or '(no twin)'}")
    elif a.cmd == "split":
        from bench.capture import split as sp_

        if a.verify:
            print("ok" if sp_.verify(a.manifest) else "MISMATCH")
        else:
            m = sp_.write(a.manifest)
            print(m["split_sha256"])
    elif a.cmd == "summary":
        from bench.capture.summary import summarise

        frames = {}
        for item in a.results:
            k, _, v = item.partition("=")
            frames[k] = pd.read_parquet(v)
        tw = json.loads((Path(__file__).parent / "twins.json").read_text())
        a.out.write_text(json.dumps(summarise(frames, a.manifest, a.part, tw), indent=1) + "\n")
    elif a.cmd == "review":
        from bench.capture.review import review

        print(review(a.dataset, a.n, a.seed))
    elif a.cmd == "compare":
        from bench.capture import eval as ev

        res = {}
        for item in a.results:
            k, _, v = item.partition("=")
            res[k] = pd.read_parquet(v)
        head = ""
        if a.part:
            from bench.capture.split import part_of

            sp = json.loads(a.manifest.read_text())["split"]
            res = {k: d[[part_of(str(u), sp) == a.part for u in d["url"]]] for k, d in res.items()}
            head = f"Engine versions on the real-capture set: {a.part}"
        md = ev.compare(res, heading=head)
        if a.out:
            a.out.write_text(md)
        print(md)


def pages_cap() -> int:
    from bench.capture.capture import PER_PAGE_CAP

    return PER_PAGE_CAP
