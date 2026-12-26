"""Chromium parity smoke test (slow; skipped when no browser is available)."""

from pathlib import Path

import pytest


@pytest.mark.slow
def test_small_parity_run(font_dir: Path, tmp_path: Path) -> None:
    from playwright.sync_api import Error as PlaywrightError

    from bench.generators.parity import (
        PAIRED_HINTING,
        chromium_crops,
        load_fonts,
        make_samples,
        run_config,
        summarise,
    )
    from typetrace.config import default_config

    fonts = load_fonts(font_dir)
    samples = make_samples(list(fonts.values()), 15, seed=7)
    try:
        crops = chromium_crops(samples, fonts, "none", tmp_path)
    except PlaywrightError as exc:
        pytest.skip(f"Chromium unavailable: {exc}")
    df = run_config(samples, fonts, crops, default_config(), PAIRED_HINTING["none"])
    assert summarise(df)["mean"] > 0.95


def test_chromium_hinting_flag_is_required() -> None:
    import inspect

    from bench.generators.chromium_render import ChromiumRenderer

    param = inspect.signature(ChromiumRenderer.__init__).parameters["hinting"]
    assert param.default is inspect.Parameter.empty
    with pytest.raises(Exception, match="invalid font-render-hinting"):
        ChromiumRenderer("default")  # type: ignore[arg-type]
