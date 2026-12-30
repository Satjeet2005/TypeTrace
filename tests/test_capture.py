"""Offline tests of the real-capture tooling (bench/capture)."""

from __future__ import annotations

import functools
import http.server
import json
import random
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest

from bench.capture import label, pages, profiles
from bench.capture.dom import pick
from bench.capture.label import Corpus, classify, normalise

ROOT = Path(__file__).resolve().parents[1]


def test_normalise() -> None:
    assert normalise("Inter Variable") == "inter"
    assert normalise("Open Sans") == normalise("OpenSans") == "opensans"
    assert normalise("Roboto Mono Bold") == "robotomono"


def _corpus() -> Corpus:
    return Corpus.load(index_meta=ROOT / "no-such-index.sqlite")


def test_classify_classes() -> None:
    c = _corpus()
    ok = classify([{"familyName": "Inter", "isCustomFont": True, "glyphCount": 9}], c)
    assert ok.label_class == "in_index" and ok.slug == "inter"
    assert (
        classify([{"familyName": "Agbalumo", "isCustomFont": True, "glyphCount": 3}], c).label_class
        == "holdout"
    )
    assert (
        classify([{"familyName": "Gotham", "isCustomFont": True, "glyphCount": 3}], c).label_class
        == "out_of_index"
    )
    assert (
        classify(
            [{"familyName": "DejaVu Sans", "isCustomFont": False, "glyphCount": 3}], c
        ).label_class
        == "system"
    )
    two = [
        {"familyName": "Inter", "isCustomFont": True, "glyphCount": 3},
        {"familyName": "Lora", "isCustomFont": True, "glyphCount": 2},
    ]
    assert classify(two, c).label_class == "mixed"
    assert classify([], c).label_class == "mixed"
    zero = [{"familyName": "Lora", "isCustomFont": True, "glyphCount": 0}, *two[:1]]
    assert classify(zero, c).label_class == "in_index"


def test_robots_and_denylist() -> None:
    body = "User-agent: *\nDisallow: /private\n\nUser-agent: TypeTraceEval\nDisallow: /nope"
    assert pages.robots_allows("https://a.test/x", body)
    assert not pages.robots_allows("https://a.test/nope/y", body)
    assert not pages.robots_allows("https://a.test/", "User-agent: *\nDisallow: /")
    assert pages.robots_allows("https://a.test/", None)
    assert pages.is_denied("https://www.facebook.com/x") == "denylist"
    assert pages.is_denied("https://m.facebook.com/") == "denylist"
    assert pages.is_denied("https://example.com/") == ""
    assert pages.is_denied("ftp://example.com/") == "scheme"


def test_approved_filter_and_cap(tmp_path: Path) -> None:
    rows = [
        pages.Candidate("https://ok.test/", "docs", True, "", True),
        pages.Candidate("https://no.test/", "docs", True, "", False),
        pages.Candidate("https://facebook.com/", "docs", True, "", True),
        pages.Candidate("https://blocked.test/", "docs", False, "", True),
    ]
    p = tmp_path / "c.csv"
    pages.write_candidates(p, rows)
    assert [c.url for c in pages.read_approved(p)] == ["https://ok.test/"]
    many = [
        pages.Candidate(f"https://s{i}.test/", "x", True, "", True)
        for i in range(pages.MAX_PAGES + 1)
    ]
    pages.write_candidates(p, many)
    with pytest.raises(ValueError):
        pages.read_approved(p)


def test_profiles_balanced() -> None:
    counts: dict[str, int] = {}
    for i in range(50):
        for p in profiles.profiles_for(i, 2):
            counts[p.name] = counts.get(p.name, 0) + 1
    assert len(counts) == len(profiles.PROFILES) and set(counts.values()) == {10}
    assert all(p.hinting in ("none", "slight") for p in profiles.PROFILES)


def test_pick_caps_and_balances() -> None:
    cands = [
        {
            "family": "f",
            "weight": "400",
            "size": f"{s}px",
            "spacing": "normal",
            "tag": t,
            "text": "x" * n,
        }
        for s, t, n in [
            (12, "p", 20),
            (16, "a", 8),
            (40, "h1", 10),
            (16, "p", 50),
            (13, "span", 9),
            (15, "a", 6),
        ]
    ]
    got = pick(cands, 4, random.Random(0))
    assert len(got) == 4
    assert {g["size"] for g in got} >= {"40px"}
    assert len(pick(cands, 99, random.Random(0))) == 5  # one 16px duplicate is dropped


@pytest.fixture(scope="module")
def server() -> Iterator[str]:
    root = ROOT / "tests" / "capture_fixtures"
    fonts = ROOT / "tests" / "fonts"

    class H(http.server.SimpleHTTPRequestHandler):
        def translate_path(self, path: str) -> str:
            if path.startswith("/fonts/"):
                return str(fonts / path[len("/fonts/") :])
            return str(root / (path.lstrip("/") or "page.html"))

        def log_message(self, *a: object) -> None:
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(H))
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}/page.html"
    srv.shutdown()


@pytest.mark.slow
def test_capture_fixture_page(server: str, tmp_path: Path) -> None:
    from bench.capture.capture import CaptureOptions, run_capture

    opts = CaptureOptions(out_dir=tmp_path, per_page_cap=20, delay_s=0, profiles_per_page=1)
    rows = run_capture([(server, "fixture")], opts, _corpus())
    by_text = {r["text"]: r for r in rows}
    h = by_text["Hello world"]
    assert h["label_class"] == "in_index" and h["family_slug"] == "inter"
    assert h["truth_size_css"] == 40 and h["truth_weight"] == 700
    assert abs(h["truth_tracking_em"] - (-0.02)) < 1e-6
    assert h["css_face"] == "Brand" and not h["synthesized"]
    assert h["profile_hinting"] in ("none", "slight") and h["profile"]
    assert by_text["Typography matters"]["family_slug"] == "lora"
    assert by_text["System fallback text"]["label_class"] == "system"
    # wrapped, invisible and mixed-face text never become in_index samples
    assert "Invisible text" not in by_text
    assert "Screen reader only" not in by_text  # clipped text: no pixels change, so no sample
    assert not any(r["text"].startswith("This paragraph") for r in rows)
    mixed = [r for r in rows if "faces" in r["text"]]
    assert all(r["label_class"] == "mixed" for r in mixed)
    assert (tmp_path / h["image"]).exists()
    assert json.loads((tmp_path / "labels.jsonl").read_text().splitlines()[0])["origin"] == "web"
    assert label.LABEL_CLASSES


def _write_png(path: Path, w: int = 120, h: int = 40) -> None:
    import cv2
    import numpy as np

    cv2.imwrite(str(path), np.full((h, w, 3), 255, np.uint8))


def test_import_round_trip(tmp_path: Path) -> None:
    from bench.capture.cli import finalize
    from bench.capture.import_real import ImportError_, import_folder

    src = tmp_path / "shots"
    src.mkdir()
    _write_png(src / "a.png")
    _write_png(src / "b.png")
    (src / "labels.csv").write_text(
        "image,family,size_css,dpr,os,weight,letter_spacing_em,text,bbox\n"
        "a.png,Inter,16,2,macos,500,0.01,Hello,4,4,100,30\n".replace("4,4,100,30", '"4,4,100,30"')
        + "b.png,SF Pro Text,14,2,macos,,,,\n"
    )
    out = tmp_path / "ds"
    rows = import_folder(src, out, _corpus())
    assert [r["label_class"] for r in rows] == ["in_index", "out_of_index"]
    assert rows[0]["truth_weight"] == 500 and rows[0]["truth_tracking_em"] == 0.01
    assert (rows[0]["bbox_x0"], rows[0]["bbox_x1"]) == (4, 100)
    assert (rows[1]["bbox_x1"], rows[1]["bbox_y1"]) == (120, 40)
    assert rows[1]["profile_os"] == "macos" and rows[1]["origin"] == "import"
    df = finalize(out, "pytest-import", {"name": "pytest-import"})
    (
        Path(__file__).resolve().parents[1]
        / "bench"
        / "capture"
        / "manifests"
        / "pytest-import.json"
    ).unlink()
    assert len(df) == 2 and (out / "labels.parquet").exists()
    (src / "labels.csv").write_text("image,family\na.png,Inter\n")
    with pytest.raises(ImportError_):
        import_folder(src, tmp_path / "ds2", _corpus())


def test_runner_with_stub_engine(tmp_path: Path) -> None:
    import pandas as pd

    from bench.capture import eval as ev

    def row(i: str, cls: str, group: str, slug: str, size: float) -> dict[str, object]:
        return {
            "id": i, "image": "x.png", "text": "t", "label_class": cls, "group": group,
            "family_slug": slug, "dpr": 2.0, "bbox_x0": 0, "bbox_y0": 0, "bbox_x1": 9, "bbox_y1": 9,
            "truth_size_css": size, "truth_weight": 400.0, "truth_tracking_em": 0.0,
            "synthesized": False, "face_weight": "", "css_face": "", "profile_dpr": 2.0, "profile_hinting": "none",
            "profile_os": "linux", "kind": "text", "flat_bg": True, "url": f"page-{i}",
            "family": "Liberation Sans", "category": "docs", "profile_mobile": False,
        }  # fmt: skip

    ds = tmp_path / "d"
    ds.mkdir()
    pd.DataFrame(
        [
            row("a", "in_index", "inter", "inter", 16),
            row("b", "in_index", "lora", "lora", 16),
            row("c", "out_of_index", "", "", 16),
            row("d", "mixed", "", "", 16),
        ]
    ).to_parquet(ds / "labels.parquet")

    def stub(r: pd.Series, root: Path) -> dict[str, object]:
        if r["id"] == "b":
            return {"verdict": "approximate", "pred_group": "inter", "top_groups": "inter|lora",
                    "pred_size_css": 18.0, "pred_weight": 400.0, "pred_tracking_em": 0.0}  # fmt: skip
        if r["id"] == "c":
            return {"verdict": "unknown", "pred_group": "x", "top_groups": "x"}
        return {"verdict": "match", "pred_group": "inter", "top_groups": "inter",
                "pred_size_css": 16.4, "pred_weight": 420.0, "pred_tracking_em": 0.004}  # fmt: skip

    df = ev.run(ds, stub)
    assert set(df.id) == {"a", "b", "c"}  # mixed is never scored
    s = ev.score(df).set_index("id")
    assert s.loc["a", "top1"] and s.loc["a", "size_ok"] and s.loc["a", "weight_exact"]
    assert not s.loc["b", "top1"] and s.loc["b", "top5"] and not s.loc["b", "size_ok"]
    assert s.loc["c", "says_unknown"] and not s.loc["c", "says_match"]
    md = ev.report(df, "stub")
    assert "in_index" in md and "profile_dpr = 2.0" in md
    other = df.copy()
    other.loc[other.id == "b", "pred_group"] = "lora"
    other.loc[other.id == "b", "top_groups"] = "lora"
    md2 = ev.compare({"v1": df, "v2": other}, twins={})
    assert "Paired differences vs v1" in md2 and "in_index top-1" in md2 and "page-clustered" in md2
    lo, hi = ev.wilson(5, 10)
    assert 0.2 < lo < 0.5 < hi < 0.8


def test_spread_one_per_domain_across_categories() -> None:
    cs = [pages.Candidate(f"https://{h}/", c, True, "", True) for h, c in [
        ("a.com", "saas"), ("www.a.com", "news"), ("b.com", "saas"), ("c.org", "news"),
        ("d.net", "docs"), ("e.net", "docs"), ("f.io", "saas")]]  # fmt: skip
    got = pages.spread(cs, 4)
    assert len(got) == 4
    assert len({pages.host_of(c.url).split(".")[-2] for c in got}) == 4
    assert {c.category for c in got} == {"saas", "news", "docs"}


def test_cluster_bootstrap_and_twins() -> None:
    import numpy as np
    import pandas as pd

    from bench.capture import eval as ev
    from bench.capture import stats as st
    from bench.capture.twins import base_family, twin_for

    # 10 pages x 4 rows; page 0 is all wrong, the rest all right: the interval must be wide
    d = pd.DataFrame({"cluster": np.repeat(np.arange(10), 4), "ok": [i >= 4 for i in range(40)]})
    r = st.ratio(d, d.ok, pd.Series(True, index=d.index))
    assert (r.k, r.n, r.pages) == (36, 40, 10) and r.lo < 0.9 < r.hi and r.lo > 0.6
    assert st.ratio(d, d.ok, d.ok & ~d.ok).n == 0  # empty denominator is "n/a", not a crash
    assert base_family("Noto Sans SemiBold") == "Noto Sans" and base_family("Roboto") == "Roboto"
    tw = {"liberationserif": {"slug": "tinos", "group": "tinos"}, "liberationsans": {"slug": ""}}
    assert twin_for("Liberation Serif", tw) == ("tinos", "tinos")
    assert twin_for("Liberation Sans", tw) == ("", "")
    df = pd.DataFrame(
        {
            "id": ["a", "b"], "url": ["u1", ""], "label_class": ["system", "system"],
            "family": ["Liberation Serif", "Liberation Sans"], "group": ["", ""],
        }
    )  # fmt: skip
    out = ev.with_twins(df, tw)
    assert out.scls.tolist() == ["system_twin", "system"] and out.tgroup[0] == "tinos"
    assert out.cluster.tolist() == ["u1", "b"]


def test_weight_exact_uses_file_class_for_static_answers() -> None:
    import pandas as pd

    from bench.capture import eval as ev

    base = {
        "id": ["a", "b"], "ok": [True, True], "label_class": ["in_index"] * 2, "group": ["g", "g"],
        "pred_group": ["g", "g"], "top_groups": ["g", "g"], "synthesized": [False, False],
        "truth_weight": [700.0, 400.0], "face_weight": ["700", "100 900"], "css_face": ["F", "F"],
        "pred_weight": [None, 430.0], "pred_wclass": [700.0, 400.0], "url": ["u", "u"],
        "truth_size_css": [16.0] * 2, "truth_tracking_em": [0.0] * 2, "pred_size_css": [16.0] * 2,
        "pred_tracking_em": [0.0] * 2,
    }  # fmt: skip
    s = ev.score(pd.DataFrame(base), twins={})
    assert s.weight_exact.tolist() == [True, True]  # static answer: usWeightClass 700; 430 -> 400
    assert s.weight_exact_given_family.tolist() == [True, True] and s.w_fam.all()


def test_split_assign_is_stratified_and_deterministic() -> None:
    from bench.capture import split

    rows = [
        {"url": f"https://h{i}.example.com/", "label_class": c}
        for i, c in enumerate(["in_index", "system"] * 10 + ["out_of_index"] * 10)
    ]
    a = split.assign(rows)
    assert a == split.assign(list(reversed(rows)))
    for stratum_cls in ("in_index", "system", "out_of_index"):
        hosts = [f"h{i}.example.com" for i, r in enumerate(rows) if r["label_class"] == stratum_cls]
        assert abs(sum(a[h] == split.CALIB for h in hosts) - len(hosts) / 2) <= 0.5
