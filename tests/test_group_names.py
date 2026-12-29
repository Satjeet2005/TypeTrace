"""One canonical display name per equivalence group, with the members listed."""

from __future__ import annotations

from pathlib import Path

import pytest

from typetrace.index.store import FontIndex

INDEX = Path("data/index")


@pytest.mark.skipif(not (INDEX / "meta.sqlite").exists(), reason="needs the built index")
@pytest.mark.slow
def test_group_info_picks_a_real_primary_member() -> None:
    idx = FontIndex(INDEX)
    name, members = idx.group_info("notoserif")
    assert name == "Noto Serif" and members[0] == "Noto Serif" and len(members) >= 3
    name, members = idx.group_info("aneklatin")
    assert name == "Anek Latin"  # the Latin member, not Anek Tamil
    name, members = idx.group_info("inter")
    assert name == "Inter" and members == ["Inter"]  # single-family designs list one member
