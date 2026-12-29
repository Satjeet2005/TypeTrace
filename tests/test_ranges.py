"""Reported size / tracking intervals: DPR-unknown widening, unreliable fits, measured coverage."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

from typetrace.config import default_config
from typetrace.models import WarningItem
from typetrace.pipeline import _resolution

CFG = default_config()
OBS = SimpleNamespace(ink_y0=10.0, ink_y1=40.0)  # 30 device px of ink height


def _res(dpr_known: bool, reliable: bool) -> tuple[object, object, list[WarningItem]]:
    w: list[WarningItem] = []
    s, t = _resolution(60.0, -1.2, 2.0, dpr_known, reliable, "Hello world", OBS, CFG, w)  # type: ignore[arg-type]
    return s, t, w


def test_unknown_dpr_widens_the_size_interval_to_all_plausible_dprs() -> None:
    known, _, _ = _res(True, True)
    unknown, _, _ = _res(False, True)
    assert known is not None and unknown is not None
    lo_k, hi_k = known  # type: ignore[misc]
    lo_u, hi_u = unknown  # type: ignore[misc]
    assert lo_u <= lo_k and hi_u >= hi_k
    assert lo_u < 60.0 / 3 and hi_u > 60.0  # covers 3x down to 1x


def test_unreliable_fit_reports_no_interval_but_a_warning() -> None:
    s, t, w = _res(True, False)
    assert s is None and t is None
    assert [x.code for x in w] == ["measurement_unreliable"]


@pytest.mark.skipif(
    not Path("data/results/m4/gate-baseline.parquet").exists(), reason="needs the M4 run"
)
def test_reported_intervals_contain_the_truth_at_the_stated_rate() -> None:
    """Containment on synth-tune lines with a reliable fit (D <= reliable_max_d): ~90% by design.

    ``size_err_px`` is |size error| in device px of ink height and ``track_err_px`` the tracking
    error in device px of line width, i.e. exactly the half-widths the intervals use.
    """
    d = pd.read_parquet("data/results/m4/gate-baseline.parquet")
    d = d[d.ok & (d.d <= CFG.identifiability.reliable_max_d)]
    size = float((d.size_err_px <= CFG.identifiability.size_range_px).mean())
    track = float((d.track_err_px <= CFG.identifiability.tracking_range_px).mean())
    assert size >= 0.88 and track >= 0.88, (size, track)
