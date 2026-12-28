"""Research seams: pluggable scorer/renderer and the locked synth-test suite."""

from __future__ import annotations

from pathlib import Path

import pytest

from bench.generators import synth
from typetrace.config import default_config
from typetrace.fit import plugins
from typetrace.fit.objective import Terms, evaluate, make_observation
from typetrace.fit.plugins import PluginError, get_renderer, get_scorer, register_scorer
from typetrace.fit.search import get_font
from typetrace.models import RenderParams
from typetrace.render import render


def _cfg(**research: object):  # type: ignore[no-untyped-def]
    cfg = default_config()
    return cfg.model_copy(update={"research": cfg.research.model_copy(update=research)})


def test_defaults_are_the_baseline_implementations() -> None:
    from typetrace.fit.objective import objective

    cfg = default_config()
    assert get_scorer(cfg) is objective
    assert get_renderer(cfg) is render


def test_unknown_names_raise() -> None:
    with pytest.raises(PluginError):
        get_scorer(_cfg(scorer="nope"))
    with pytest.raises(PluginError):
        get_renderer(_cfg(renderer="nope"))
    with pytest.raises(PluginError):
        get_scorer(_cfg(scorer="x", plugins=("no_such_module_xyz",)))


def test_default_name_is_reserved() -> None:
    with pytest.raises(PluginError):
        register_scorer("default")


def test_registered_scorer_is_used_by_evaluate(font_dir: Path) -> None:
    @register_scorer("const_test")
    def const(*args: object, **kw: object) -> Terms:
        return Terms(0.0, 0.0, 0.0, 0.123, 0.0, 0.0)

    font = get_font(str(font_dir / "Roboto-Variable.ttf"))
    cfg = _cfg(scorer="const_test")
    true = RenderParams(size_px=30.0, weight=400)
    ren = render("Reports", font, true, cfg)
    obs = make_observation(ren.coverage, None, cfg)
    assert evaluate(obs, font, "Reports", true, cfg).terms.d == pytest.approx(0.123)
    plugins._SCORERS.pop("const_test")


def test_suites_registered_and_distinct() -> None:
    s = synth.SUITES
    assert s["synth-val"].seed not in {s["synth-tune"].seed, s["synth-test"].seed}
    assert s["synth-val"].split == "tune" and s["synth-test"].split == "test"
    assert s["synth-test"].n == 4000 and s["synth-test"].seed == 2001


def test_synth_test_is_locked_outside_frozen_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    log = tmp_path / "test_runs.md"
    monkeypatch.setattr(synth, "TEST_RUNS_LOG", log)
    with pytest.raises(synth.SuiteLockedError):
        synth.load_labels("synth-test", tmp_path)
    with (
        synth.frozen_test_access("bench run --suite synth-test --frozen"),
        pytest.raises(FileNotFoundError),  # unlocked: now fails only on the missing file
    ):
        synth.load_labels("synth-test", tmp_path)
    with pytest.raises(synth.SuiteLockedError):  # and locks again afterwards
        synth.load_labels("synth-test", tmp_path)
    assert "bench run --suite synth-test --frozen" in log.read_text()
