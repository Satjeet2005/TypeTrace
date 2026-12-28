from __future__ import annotations

import pytest

from typetrace.text.dpr import guess_dpr


@pytest.mark.parametrize(
    ("width", "dpr"),
    [(2880, 2), (3072, 2), (1170, 3), (1290, 3), (1440, 1), (780, 2), (1080, 3)],
)
def test_common_viewport_widths(width: int, dpr: int) -> None:
    g = guess_dpr(width, [60.0])
    assert g is not None and g.dpr == dpr and str(width) in g.reason


def test_arbitrary_crop_gives_no_guess() -> None:
    assert guess_dpr(1337, [40.0]) is None


def test_implausible_text_size_rules_a_hypothesis_out() -> None:
    # 2880 px wide reads as 2x 1440, but a 2 px tall line would be 1 css px: no guess at all
    assert guess_dpr(2880, [2.0]) is None
    # 1440 px: 1x is plausible for 20 px lines
    assert guess_dpr(1440, [20.0]) is not None
