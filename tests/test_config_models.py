import pytest
from pydantic import ValidationError

from typetrace.config import load_config
from typetrace.errors import ConfigError
from typetrace.models import AnalyzeRequest, BBox, RegionResult, RenderParams


def test_default_config_loads() -> None:
    cfg = load_config()
    assert cfg.fit.max_renders_per_candidate == 400
    assert cfg.fit.tracking_min_em < 0 < cfg.fit.tracking_max_em
    assert "OFL-1.1" in cfg.licenses.accepted


def test_missing_config(tmp_path) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(ConfigError):
        load_config(tmp_path / "nope.toml")


def test_bad_config(tmp_path) -> None:  # type: ignore[no-untyped-def]
    p = tmp_path / "bad.toml"
    p.write_text("[render]\nhinting = 'bogus'\n")
    with pytest.raises(ConfigError):
        load_config(p)


def test_region_result_json_roundtrip() -> None:
    r = RegionResult(region=BBox(x0=0, y0=0, x1=10, y1=5), verdict="unknown")
    assert RegionResult.model_validate_json(r.model_dump_json()) == r


def test_render_params_validation() -> None:
    with pytest.raises(ValidationError):
        RenderParams(size_px=0)
    assert RenderParams(size_px=12).hinting == "none"


def test_request_rejects_bad_dpr() -> None:
    with pytest.raises(ValidationError):
        AnalyzeRequest(image_path="x.png", dpr=0)


def test_region_result_profile_and_warnings() -> None:
    r = RegionResult(region=BBox(x0=0, y0=0, x1=1, y1=1), verdict="approximate")
    assert r.rendering_profile == "unhinted_linear_advances" and r.warnings == []
    h = RegionResult(
        region=BBox(x0=0, y0=0, x1=1, y1=1),
        verdict="approximate",
        rendering_profile="hinted_integer_advances",
        warnings=["hinted layout: low confidence"],
    )
    back = RegionResult.model_validate_json(h.model_dump_json())
    assert back.rendering_profile == "hinted_integer_advances"
    assert back.warnings == ["hinted layout: low confidence"]


def test_render_params_new_fields() -> None:
    p = RenderParams(size_px=12, dpr=2, advance_mode="integer")
    assert (p.dpr, p.advance_mode) == (2, "integer")
    with pytest.raises(ValidationError):
        RenderParams(size_px=12, advance_mode="bogus")  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        RenderParams(size_px=12, dpr=0)
