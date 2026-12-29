"""MCP server (MCPServer): ``analyze_typography``, ``compare_typography``, ``explain_ambiguity``.

Thin wrappers over :mod:`typetrace.api.service`; every tool returns the same models as the CLI
and the REST API (as JSON-compatible dicts). Run with ``typetrace mcp`` (stdio).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer

from typetrace.api import service
from typetrace.models import (
    AmbiguityExplanation,
    AnalyzeBody,
    BBox,
    RegionResult,
    RegionSpec,
)
from typetrace.output.store import RunStore
from typetrace.pipeline import Engine


def _box(bbox: list[int] | None) -> BBox | None:
    if bbox is None:
        return None
    if len(bbox) != 4:
        raise ValueError("bbox must be [x0, y0, x1, y1] in image pixels")
    return BBox(x0=bbox[0], y0=bbox[1], x1=bbox[2], y1=bbox[3])


def explain(result: RegionResult) -> AmbiguityExplanation:
    """Describe the tie (if any) behind a verdict."""
    tied = [c for c in result.candidates if c.in_equivalent_set] or (
        [result.best] if result.best else []
    )
    if result.verdict == "equivalent_set":
        text = f"{len(tied)} fonts reproduce the text equally well. " + (
            f"A sample containing {' '.join(result.disambiguating_chars)} would separate them."
            if result.disambiguating_chars
            else "The text is too short to separate them."
        )
    elif result.verdict == "match":
        text = "One font matches clearly; no ambiguity."
    elif result.verdict == "approximate":
        text = "No font matches exactly; the best candidate is the closest reproducible font."
    else:
        text = "No font in the index is close; the original may be a commercial or custom font."
    return AmbiguityExplanation(
        verdict=result.verdict,
        tied=tied,
        disambiguating_chars=result.disambiguating_chars,
        explanation=text,
    )


def create_server(engine: Engine | None = None, store: RunStore | None = None) -> MCPServer[Any]:
    """Build the MCP server; the engine loads lazily on the first tool call."""
    state: dict[str, Any] = {"engine": engine, "store": store}

    def eng() -> tuple[Engine, RunStore]:
        if state["engine"] is None:
            state["engine"] = Engine()
        e: Engine = state["engine"]
        if state["store"] is None:
            state["store"] = RunStore(Path(e.cfg.api.data_dir), e.cfg.api.max_upload_mb << 20)
        return e, state["store"]

    mcp = MCPServer("typetrace")

    def analyse(
        image_path: str, bbox: list[int] | None, text: str | None, dpr: float | None
    ) -> RegionResult:
        e, s = eng()
        uid = s.put_upload(Path(image_path).read_bytes())
        box = _box(bbox)
        if box is None:
            det = service.detect(e, s, Path(image_path).read_bytes())
            if not det.lines:
                raise ValueError("no text found: pass bbox=[x0, y0, x1, y1]")
            box = det.lines[0].bbox_px
        body = AnalyzeBody(upload_id=uid, regions=[RegionSpec(bbox_px=box, text=text)], dpr=dpr)
        return service.analyze(e, s, body).regions[0]

    @mcp.tool()
    def analyze_typography(
        image_path: str,
        bbox: list[int] | None = None,
        text: str | None = None,
        dpr: float | None = None,
    ) -> dict[str, Any]:
        """Identify the font, weight, size, letter spacing and CSS of one text line in an image.

        ``bbox`` is [x0, y0, x1, y1] in image pixels (default: the first detected line); ``text``
        overrides OCR; ``dpr`` is the device pixel ratio if known. Returns a RegionResult.
        """
        return analyse(image_path, bbox, text, dpr).model_dump(mode="json")

    @mcp.tool()
    def compare_typography(design_path: str, build_path: str) -> dict[str, Any]:
        """Compare the typography of a design screenshot with a build screenshot.

        Pairs text lines, fits both sides and returns per-line status (match, mismatch,
        content_diff, unpaired) and the CSS fixes ranked by impact.
        """
        e, s = eng()
        a = service.detect(e, s, Path(design_path).read_bytes())
        b = service.detect(e, s, Path(build_path).read_bytes())
        return service.compare(e, s, a, b).model_dump(mode="json")

    @mcp.tool()
    def explain_ambiguity(
        image_path: str, bbox: list[int] | None = None, text: str | None = None
    ) -> dict[str, Any]:
        """Explain which fonts tie for a text line and which characters would tell them apart."""
        return explain(analyse(image_path, bbox, text, None)).model_dump(mode="json")

    return mcp


def main() -> None:
    """Entry point: serve over stdio."""
    create_server().run()
