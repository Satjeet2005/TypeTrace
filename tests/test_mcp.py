"""MCP surface: the three tools exist and return the shared models."""

from __future__ import annotations

import asyncio

from typetrace.mcp_server import create_server, explain
from typetrace.models import AmbiguityExplanation, BBox, Candidate, RegionResult, RenderParams


def _cand(family: str, tied: bool) -> Candidate:
    return Candidate(
        font_id=f"{family}.ttf",
        family=family,
        style="Regular",
        params=RenderParams(size_px=20.0),
        d_score=0.1,
        in_equivalent_set=tied,
    )


def test_tools_are_registered() -> None:
    tools = asyncio.run(create_server().list_tools())
    assert {t.name for t in tools} == {
        "analyze_typography",
        "compare_typography",
        "explain_ambiguity",
    }


def test_explain_equivalent_set_names_the_separating_characters() -> None:
    res = RegionResult(
        region=BBox(x0=0, y0=0, x1=1, y1=1),
        verdict="equivalent_set",
        candidates=[_cand("A", True), _cand("B", True), _cand("C", False)],
        disambiguating_chars=["a", "G"],
    )
    out = explain(res)
    assert isinstance(out, AmbiguityExplanation)
    assert [c.family for c in out.tied] == ["A", "B"]
    assert "a G" in out.explanation


def test_explain_other_verdicts_have_plain_text() -> None:
    base = RegionResult(region=BBox(x0=0, y0=0, x1=1, y1=1), verdict="unknown")
    assert "commercial or custom" in explain(base).explanation
    assert "closest" in explain(base.model_copy(update={"verdict": "approximate"})).explanation
