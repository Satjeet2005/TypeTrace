"""Release hygiene: generated README block is fresh, version strings agree, licence files exist."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import typetrace

ROOT = Path(__file__).resolve().parents[1]


def test_readme_results_block_is_fresh() -> None:
    r = subprocess.run(
        [sys.executable, str(ROOT / "scripts/readme_results.py"), "--check"],
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0, r.stdout


def test_version_strings_agree() -> None:
    py = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    ui = json.loads((ROOT / "ui/package.json").read_text())["version"]
    api = json.loads((ROOT / "ui/api/openapi.json").read_text())["info"]["version"]
    assert typetrace.__version__ == py == ui == api
    assert re.search(rf"^## \[{re.escape(py)}\]", (ROOT / "CHANGELOG.md").read_text(), re.M)


def test_licence_files_exist() -> None:
    assert "MIT License" in (ROOT / "LICENSE").read_text()
    assert "DINOv2" in (ROOT / "THIRD_PARTY.md").read_text()


FONT_EXT = (".ttf", ".otf", ".woff", ".woff2", ".ttc", ".eot")
# every tracked font file, with its licence; only these licences may be redistributed
ALLOWED_LICENCES = {"OFL-1.1", "Apache-2.0", "UFL-1.0"}
TRACKED_FONTS = {
    "tests/fonts/Inter-Variable.ttf": "OFL-1.1",
    "tests/fonts/JetBrainsMono-Variable.ttf": "OFL-1.1",
    "tests/fonts/Lora-Variable.ttf": "OFL-1.1",
    "tests/fonts/Manrope-Variable.ttf": "OFL-1.1",
    "tests/fonts/Roboto-Variable.ttf": "OFL-1.1",
    "ui/public/fonts/inter-latin-wght.woff2": "OFL-1.1",
}


def test_tracked_font_files_are_open_licence() -> None:
    files = subprocess.run(
        ["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.splitlines()
    fonts = {f for f in files if f.lower().endswith(FONT_EXT)}
    unlisted = fonts - set(TRACKED_FONTS)
    assert not unlisted, (
        f"font files without a recorded open licence (e.g. Switzer): {sorted(unlisted)}"
    )
    assert set(TRACKED_FONTS.values()) <= ALLOWED_LICENCES
