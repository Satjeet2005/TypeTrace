"""Guard (M7.0): calibration, tuning and research code must not read held-out evaluation sets.

* Gate-only suites (``synth-val2``, ``synth-unknown2``): read once per milestone, through
  ``gate_read`` (logged in docs/reports/gate-reads.md). Only the allow-listed readers may name them.
* Calibration / tuning scripts (file name contains ``calib`` or ``tune``) may read ``synth-tune``
  only: no ``synth-val``, ``synth-unknown``, gate suite or ``synth-test``.
* Research scripts may use the old ``synth-val`` / ``synth-unknown`` (diagnostic sets) but never
  a gate suite or ``synth-test``.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GATE = re.compile(
    r"synth[-_]val2|synth[-_]unknown2|synth[-_]short2|(?<![A-Za-z])(?:val2|unknown2|short2)"
)  # not "real-eval2"
TEST = re.compile(r"synth[-_]test")
OLD_HELD_OUT = re.compile(
    r"synth[-_]val\b|synth[-_]unknown\b|unknown[-_]baseline|research/baseline"
)

# files that legitimately define or read the gate suites (each read is logged by gate_read)
GATE_READERS = {
    "bench/generators/synth.py",  # suite definitions + gate_read
    "bench/m4_eval.py",  # --gate-milestone wrapper
    "typetrace/cli.py",  # CLI option text
    "scripts/make_manifest.py",  # labels-only manifest (logged as a setup check)
    "scripts/gate_report.py",  # the gate report (reads gate runs once per milestone)
    "scripts/readme_results.py",  # formats the generated gate report (M7.1-gates.md) for the README; reads no gate set
    "scripts/gate_report_m71.py",  # the M7.1 gate report (reads gate runs once per milestone)
    "scripts/gate_report_m73.py",  # the M7.3 gate report (reads gate runs once per milestone)
    "bench/generators/vocab.py",
    "bench/generators/vocab_gate.py",
    "tests/test_split_guard.py",
    "tests/test_synth.py",
}
TEST_READERS = {
    "bench/generators/synth.py",
    "bench/m4_eval.py",
    "typetrace/cli.py",
    "bench/generators/vocab.py",
    "scripts/make_manifest.py",
    "tests/test_split_guard.py",
    "tests/test_synth.py",
    "tests/test_research.py",
    "bench/research.py",  # names synth-test only to refuse it
    "scripts/leakage_check.py",  # names synth-test only to refuse it
}


REAL_EVAL = re.compile(r"real[-_]eval")
REAL_CALIB = re.compile(r"real[-_]calib")
# real-eval is report-only: only the capture tooling and tests may name it.
# real-calib may be used for calibration only by Agent A's pre-registered plans: add the script here
# (with the plan named in the comment) when such a plan exists.
REAL_READERS = {
    "bench/capture/split.py",
    "bench/capture/cli.py",
    "bench/capture/candidates2.py",  # the real-eval2 URL batch
    "bench/capture/pages.py",  # names real-eval2 in the --max-pages note
    "bench/capture/watchdog.py",  # real-eval2: names the set it was used for (docstring)
    "bench/capture/freeze.py",  # real-eval2: freezes and verifies the gate-only manifest
    "bench/capture/yield_report.py",  # real-eval2: capture yield diagnostics (no engine)
    "tests/test_split_guard.py",
    # formats the generated real-web summary for the README and names the split only in a note
    "scripts/readme_results.py",
}
REAL_CALIB_PLANS: set[str] = {
    # M7.3 arm R (docs/plans/M7.3.md, owner-approved 2026-12-30): fit the unknown gate and match rule
    "scripts/run_real_calib.py",
    "scripts/calibrate_verdict_real.py",
}


def _files() -> list[Path]:
    out: list[Path] = []
    for d in ("scripts", "bench", "typetrace", "tests"):
        out += [p for p in (ROOT / d).rglob("*.py") if "__pycache__" not in p.parts]
    return sorted(out)


def _rel(p: Path) -> str:
    return p.relative_to(ROOT).as_posix()


@pytest.mark.parametrize("path", _files(), ids=_rel)
def test_only_gate_readers_name_the_gate_suites(path: Path) -> None:
    rel = _rel(path)
    src = path.read_text()
    if rel not in GATE_READERS:
        assert not GATE.search(src), (
            f"{rel} names a gate-only suite; add it to GATE_READERS only if it is a logged gate reader"
        )
    if rel not in TEST_READERS and path.parent.name != "tests":
        assert not TEST.search(src), f"{rel} names synth-test (read only by the frozen run)"


@pytest.mark.parametrize(
    "path", [p for p in _files() if re.search(r"calib|tune", p.name)], ids=_rel
)
def test_calibration_and_tuning_scripts_read_tune_only(path: Path) -> None:
    src = path.read_text()
    assert not OLD_HELD_OUT.search(src), (
        f"{_rel(path)} reads a held-out set; fit on synth-tune only"
    )
    assert not GATE.search(src) and not TEST.search(src), f"{_rel(path)} reads a gate/test suite"


def test_guard_sees_calibration_scripts() -> None:
    names = {p.name for p in _files()}
    assert "calibrate_verdict.py" in names and "calibrate_glyph_error.py" in names


def test_gate_suites_refuse_plain_reads() -> None:
    from bench.generators.synth import SuiteLockedError, load_labels

    for s in ("synth-val2", "synth-unknown2"):
        with pytest.raises(SuiteLockedError):
            load_labels(s)


@pytest.mark.parametrize("path", _files(), ids=_rel)
def test_real_split_names_stay_in_capture_tooling(path: Path) -> None:
    rel = _rel(path)
    src = path.read_text()
    if rel in REAL_READERS or path.parent.name == "tests":
        return
    assert not REAL_EVAL.search(src), f"{rel} names real-eval (report-only split)"
    if rel not in REAL_CALIB_PLANS:
        assert not REAL_CALIB.search(src), f"{rel} names real-calib (pre-registered plans only)"


def test_real_split_is_frozen_and_balanced() -> None:
    import json

    from bench.capture import split

    man = ROOT / "bench/capture/manifests/web500.json"
    assert split.verify(man)
    sp = json.loads(man.read_text())["split"]
    n = {p: sum(1 for v in sp.values() if v == p) for p in split.PARTS}
    assert abs(n[split.CALIB] - n[split.EVAL]) <= 4


def test_real_eval2_is_frozen_gate_only_and_disjoint_from_web500() -> None:
    """real-eval2 is a gate set: frozen hash, no calibration part, no host shared with web500."""
    import json

    from bench.capture import freeze
    from bench.capture.pages import host_of

    man2 = ROOT / "bench/capture/manifests/real-eval2.json"
    assert freeze.verify(man2)
    m2 = json.loads(man2.read_text())
    assert "gate-only" in m2["frozen"]["role"] and "split" not in m2
    web = json.loads((ROOT / "bench/capture/manifests/web500.json").read_text())
    h1 = {host_of(s["url"]) for s in web["samples"]}
    h2 = {host_of(s["url"]) for s in m2["samples"]}
    assert not (h1 & h2), sorted(h1 & h2)[:5]
