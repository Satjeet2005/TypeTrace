import shutil
from pathlib import Path

import pytest

from typetrace.errors import FontLoadError, LicenseError
from typetrace.fonts import load_font_info
from typetrace.fonts.licenses import classify_license_text, require_accepted_license


def test_inter_metadata(font_dir: Path) -> None:
    f = load_font_info(font_dir / "Inter-Variable.ttf")
    assert f.family == "Inter"
    assert f.units_per_em == 2048
    assert f.sx_height > 0 and f.s_cap_height > f.sx_height
    assert f.hhea_ascender > 0 > f.hhea_descender
    wght = f.axis("wght")
    assert wght is not None and (wght.min, wght.max) == (100.0, 900.0)
    assert f.axis("opsz") is not None
    assert f.license == "OFL-1.1"
    assert f.covers("Hello, world 123")
    assert not f.covers("日本")


@pytest.mark.parametrize(
    ("name", "tags"),
    [
        ("Lora-Variable.ttf", ["wght"]),
        ("JetBrainsMono-Variable.ttf", ["wght"]),
        ("Manrope-Variable.ttf", ["wght"]),
        ("Roboto-Variable.ttf", ["wdth", "wght"]),
    ],
)
def test_other_fixtures(font_dir: Path, name: str, tags: list[str]) -> None:
    f = load_font_info(font_dir / name)
    assert sorted(a.tag for a in f.axes) == tags
    assert f.license == "OFL-1.1"


def test_missing_font_raises(tmp_path: Path) -> None:
    with pytest.raises(FontLoadError):
        load_font_info(tmp_path / "nope.ttf")


def test_license_file_fallback(font_dir: Path, tmp_path: Path) -> None:
    shutil.copy(font_dir / "Lora-Variable.ttf", tmp_path / "Lora-Variable.ttf")
    shutil.copy(font_dir / "OFL-Lora.txt", tmp_path / "OFL-Lora.txt")
    assert load_font_info(tmp_path / "Lora-Variable.ttf").license == "OFL-1.1"


def test_classify_and_accept() -> None:
    assert classify_license_text("Licensed under the Apache License, Version 2.0") == "Apache-2.0"
    assert classify_license_text("Ubuntu Font Licence 1.0") == "UFL-1.0"
    assert classify_license_text("All rights reserved") is None
    assert require_accepted_license("OFL-1.1", ("OFL-1.1",), "x") == "OFL-1.1"
    with pytest.raises(LicenseError, match="not accepted"):
        require_accepted_license("GPL-3.0", ("OFL-1.1",), "x.ttf")
    with pytest.raises(LicenseError, match="no recognisable"):
        require_accepted_license(None, ("OFL-1.1",), "x.ttf")


def test_proprietary_name_table_is_rejected(font_dir: Path, tmp_path: Path) -> None:
    from fontTools.ttLib import TTFont

    ttf = TTFont(font_dir / "Lora-Variable.ttf")
    for rec in list(ttf["name"].names):
        if rec.nameID in (13, 14):
            ttf["name"].names.remove(rec)
    ttf["name"].setName("Commercial EULA. All rights reserved.", 13, 3, 1, 0x409)
    out = tmp_path / "Prop.ttf"
    ttf.save(out)
    with pytest.raises(LicenseError):
        load_font_info(out)
    assert load_font_info(out, check_license=False).license is None
