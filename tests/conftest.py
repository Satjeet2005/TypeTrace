from pathlib import Path

import pytest

FONT_DIR = Path(__file__).parent / "fonts"


@pytest.fixture(scope="session")
def font_dir() -> Path:
    return FONT_DIR
