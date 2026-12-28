"""Script detection helpers (typetrace.text.osd)."""

import numpy as np

from typetrace.config import load_config
from typetrace.text.osd import osd_script, stack_line


def test_stack_line_tiles_vertically() -> None:
    g = np.full((10, 40), 200, np.uint8)
    out = stack_line(g, 3)
    assert out.shape[1] == 40 + 80 and out.shape[0] >= 30 + 80
    assert out.dtype == np.uint8


def test_blank_crop_has_no_script() -> None:
    g = np.full((64, 200), 255, np.uint8)
    assert osd_script(g, load_config()) is None
