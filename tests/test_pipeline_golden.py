"""Full-pipeline golden: with the glyph channel off (and the M7.0 calibration) the engine must
reproduce, field for field, the output of the engine as it was before the glyph channel existed.

Cases: the hero UI fixture and five synthetic lines (bundled OFL fonts). Timing and evidence file
paths are excluded. Needs ``data/index``, the tesseract binary: slow.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests._pipeline_golden import GOLD, HERO, M70_SETS, run_cases

ROOT = Path(__file__).resolve().parents[1]

pytestmark = [
    pytest.mark.slow,
    pytest.mark.skipif(
        not (ROOT / "data" / "index" / "meta.sqlite").exists() or not HERO.exists(),
        reason="needs data/index and the UI fixtures",
    ),
]


def test_glyph_disabled_reproduces_the_pre_glyph_engine() -> None:
    golden = json.loads((GOLD / "golden.json").read_text())
    got = run_cases(M70_SETS, GOLD)
    assert sorted(got) == sorted(golden)
    for name in sorted(golden):
        assert got[name] == golden[name], f"{name} differs from the pre-glyph engine"


def test_glyph_channel_is_on_in_the_default_config() -> None:
    from typetrace.config import default_config

    cfg = default_config()
    assert cfg.glyph.enabled and cfg.glyph.lam > 0 and cfg.fusion.refine_retrieval_top == 3
