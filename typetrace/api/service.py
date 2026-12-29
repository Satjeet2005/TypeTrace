"""Shared service layer: detect, analyze and compare. REST and MCP both call these functions.

They take an :class:`~typetrace.pipeline.Engine` and a :class:`~typetrace.output.store.RunStore`
and return the models of :mod:`typetrace.models`, so every surface serves the same contract.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import cv2
import numpy as np

from typetrace.config import Config
from typetrace.errors import CancelledError, UnsupportedScriptError
from typetrace.ingest import load_image
from typetrace.models import (
    AnalyzeBody,
    AnalyzeRequest,
    AnalyzeResponse,
    BBox,
    ComparePair,
    CompareResponse,
    CompareStatus,
    DetectedLine,
    DetectResponse,
    DprGuess,
    Fix,
    OcrLine,
    RegionResult,
    RegionSpec,
    TraceEvent,
    WarningItem,
)
from typetrace.output.store import RunStore
from typetrace.pipeline import Engine
from typetrace.text.dpr import guess_dpr
from typetrace.text.osd import osd_script
from typetrace.text.script import is_latin_text, script_name

EventSink = Callable[[TraceEvent], None]


def detect(engine: Engine, store: RunStore, data: bytes) -> DetectResponse:
    """Store an uploaded screenshot and return the text lines found in it."""
    cfg = engine.cfg
    uid = store.put_upload(data)
    rgb = load_image(store.upload_path(uid))
    h, w = int(rgb.shape[0]), int(rgb.shape[1])
    found = [ln for ln in engine.ocr.detect_lines(rgb) if ln.text.strip() and ln.bbox_px]
    found.sort(key=lambda ln: (ln.bbox_px.y0, ln.bbox_px.x0))  # type: ignore[union-attr]
    gray = np.asarray(cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY), dtype=np.uint8)
    if float(np.mean(gray)) < 127:  # light-on-dark: OSD wants dark ink on light
        gray = np.asarray(255 - gray, dtype=np.uint8)

    def line_script(ln: OcrLine) -> str | None:
        """Unsupported script of one line: Tesseract OSD on its crop (the English-only OCR text
        of non-Latin writing is Latin-looking garbage), else the Unicode check of the text."""
        assert ln.bbox_px is not None
        b = ln.bbox_px
        crop = gray[max(0, b.y0 - 3) : b.y1 + 3, max(0, b.x0 - 3) : b.x1 + 3]
        return osd_script(crop, cfg) or (None if is_latin_text(ln.text) else script_name(ln.text))

    with ThreadPoolExecutor(max_workers=4) as pool:
        scripts = list(pool.map(line_script, found))
    lines = []
    for i, ln in enumerate(found):
        assert ln.bbox_px is not None
        lines.append(
            DetectedLine(
                id=i,
                bbox_px=ln.bbox_px,
                ocr=ln,
                too_small=(ln.bbox_px.y1 - ln.bbox_px.y0) < cfg.api.min_text_px,
                script="latin" if scripts[i] is None else "other",
                script_name=scripts[i] or "Latin",
            )
        )
    guess = guess_dpr(w, [ln.bbox_px.y1 - ln.bbox_px.y0 for ln in found if ln.bbox_px])
    return DetectResponse(
        upload_id=uid,
        width_px=w,
        height_px=h,
        lines=lines,
        min_text_px=cfg.api.min_text_px,
        low_ocr_conf=cfg.verdict.low_ocr_conf,
        dpr_guess=guess,
    )


def _pad(box: BBox, pad: int) -> BBox:
    return BBox(x0=max(0, box.x0 - pad), y0=max(0, box.y0 - pad), x1=box.x1 + pad, y1=box.y1 + pad)


def _with_guess(result: RegionResult, guess: DprGuess | None) -> RegionResult:
    """Attach the DPR guess: the 'assumed' warning becomes a 'guessed' one carrying its evidence."""
    if guess is None:
        return result
    items = [w for w in result.warning_items if w.code != "dpr_assumed"]
    items.insert(
        0,
        WarningItem(
            code="dpr_guessed", severity="info", text=f"DPR guessed {guess.dpr:g}x ({guess.reason})"
        ),
    )
    return result.model_copy(
        update={
            "dpr_guess": guess,
            "warning_items": items,
            "warnings": [w.text for w in items],
        }
    )


def run_id_for(body: AnalyzeBody) -> str:
    """Deterministic id of an analysis request."""
    return RunStore.run_id(body.upload_id, body.model_dump_json())


def check_supported(body: AnalyzeBody) -> None:
    """Raise `UnsupportedScriptError` when known text is not Latin (nothing to fit)."""
    for spec in body.regions:
        if spec.text is not None and not is_latin_text(spec.text):
            raise UnsupportedScriptError(
                f"{script_name(spec.text)} text is not supported: TypeTrace handles Latin only."
            )


def analyze(
    engine: Engine,
    store: RunStore,
    body: AnalyzeBody,
    on_event: EventSink | None = None,
    cancel: Callable[[], bool] | None = None,
) -> AnalyzeResponse:
    """Analyse each requested region of an uploaded image; evidence goes to the run store."""
    cfg = engine.cfg
    check_supported(body)
    path = store.upload_path(body.upload_id)
    rid = run_id_for(body)
    results: list[RegionResult] = []
    guess: DprGuess | None = None
    if body.dpr is None:  # "Auto": infer from the image width, never assume silently
        width = int(load_image(path).shape[1])
        guess = guess_dpr(width, [r.bbox_px.y1 - r.bbox_px.y0 for r in body.regions])
    dpr = body.dpr if body.dpr is not None else (guess.dpr if guess else None)
    for i, spec in enumerate(body.regions):
        if cancel is not None and cancel():
            raise CancelledError("analysis cancelled")

        def sink(ev: TraceEvent, i: int = i) -> None:
            if on_event is not None:
                on_event(ev.model_copy(update={"region": i}))

        req = AnalyzeRequest(
            image_path=str(path),
            bbox_px=_pad(spec.bbox_px, cfg.api.region_pad_px),
            text=spec.text,
            dpr=dpr,
            out_dir=str(store.region_dir(rid, i)),
            hinting_prior=body.hinting_prior,
        )
        res = engine.analyze(req, on_event=sink, cancel=cancel).result
        # report the box the caller asked for (the engine analysed it plus a pad)
        results.append(_with_guess(res.model_copy(update={"region": spec.bbox_px}), guess))
        if on_event is not None:
            on_event(TraceEvent(type="region", region=i))
    resp = AnalyzeResponse(id=rid, upload_id=body.upload_id, regions=results)
    store.write_text(rid, "response.json", resp.model_dump_json(indent=1))
    return resp


# ------------------------------------------------------------------------------- compare
def _norm(text: str) -> str:
    return " ".join(text.casefold().split())


def _centre(ln: DetectedLine, w: int, h: int) -> tuple[float, float]:
    b = ln.bbox_px
    return ((b.x0 + b.x1) / 2 / max(w, 1), (b.y0 + b.y1) / 2 / max(h, 1))


@dataclass(frozen=True)
class Pairing:
    """Indices into the design / build line lists (``None`` = no counterpart) and the status."""

    design: int | None
    build: int | None
    status: CompareStatus


def pair_lines(
    design: DetectResponse, build: DetectResponse, max_dist: float = 0.12
) -> list[Pairing]:
    """Pair design and build lines.

    Same text (case and spacing ignored) pairs first, nearest relative position wins; the rest
    pair by relative position within ``max_dist`` as ``content_diff``; anything left is
    ``unpaired``. ``match`` / ``mismatch`` are decided later from the fitted styles.
    """
    da, db = design.lines, build.lines
    ca = [_centre(ln, design.width_px, design.height_px) for ln in da]
    cb = [_centre(ln, build.width_px, build.height_px) for ln in db]

    def dist(i: int, j: int) -> float:
        return float(((ca[i][0] - cb[j][0]) ** 2 + (ca[i][1] - cb[j][1]) ** 2) ** 0.5)

    used_b: set[int] = set()
    pairs: dict[int, tuple[int, CompareStatus]] = {}
    for i, ln in enumerate(da):
        cands = [
            j
            for j, lb in enumerate(db)
            if j not in used_b and _norm(lb.ocr.text) == _norm(ln.ocr.text)
        ]
        if cands:
            j = min(cands, key=lambda j: (dist(i, j), j))
            used_b.add(j)
            pairs[i] = (j, "match")
    for i in range(len(da)):
        if i in pairs:
            continue
        cands = [j for j in range(len(db)) if j not in used_b and dist(i, j) <= max_dist]
        if cands:
            j = min(cands, key=lambda j: (dist(i, j), j))
            used_b.add(j)
            pairs[i] = (j, "content_diff")
    out = [
        Pairing(i, pairs[i][0] if i in pairs else None, pairs[i][1] if i in pairs else "unpaired")
        for i in range(len(da))
    ]
    out += [Pairing(None, j, "unpaired") for j in range(len(db)) if j not in used_b]
    return out


def _fixes(index: int, d: RegionResult, b: RegionResult) -> list[Fix]:
    """Properties to change in the build so it matches the design, with an impact in [0, 1]."""
    out: list[Fix] = []
    if d.best is None or b.best is None or not d.css or not b.css:
        return out
    dc, bc = d.css[0], b.css[0]
    if d.best.family != b.best.family:
        out.append(
            Fix(
                region_index=index,
                prop="font-family",
                design=d.best.family,
                build=b.best.family,
                impact=1.0,
                css=f'font-family: "{d.best.family}";',
            )
        )
    dw = abs(dc.font_weight - bc.font_weight)
    if dw >= 50:
        out.append(
            Fix(
                region_index=index,
                prop="font-weight",
                design=f"{dc.font_weight:g}",
                build=f"{bc.font_weight:g}",
                impact=round(min(1.0, dw / 400), 3),
                css=f"font-weight: {dc.font_weight:g};",
            )
        )
    ds = abs(dc.font_size_px - bc.font_size_px)
    if ds > max(0.5, 0.02 * dc.font_size_px):
        out.append(
            Fix(
                region_index=index,
                prop="font-size",
                design=f"{dc.font_size_px:g} px",
                build=f"{bc.font_size_px:g} px",
                impact=round(min(1.0, ds / (0.25 * dc.font_size_px)), 3),
                css=f"font-size: {dc.font_size_px:g}px;",
            )
        )
    dt = abs(dc.letter_spacing_em - bc.letter_spacing_em)
    if dt > 0.01:
        out.append(
            Fix(
                region_index=index,
                prop="letter-spacing",
                design=f"{dc.letter_spacing_em:g} em",
                build=f"{bc.letter_spacing_em:g} em",
                impact=round(min(1.0, dt / 0.1), 3),
                css=f"letter-spacing: {dc.letter_spacing_em:g}em;",
            )
        )
    return out


def compare(
    engine: Engine,
    store: RunStore,
    design: DetectResponse,
    build: DetectResponse,
    dpr_design: float | None = None,
    dpr_build: float | None = None,
    on_event: EventSink | None = None,
) -> CompareResponse:
    """Pair the lines of two screenshots, fit both sides of each pair and rank the style fixes."""
    cfg: Config = engine.cfg
    pairings = pair_lines(design, build)
    rid = RunStore.run_id(
        "compare", design.upload_id, build.upload_id, str(dpr_design), str(dpr_build)
    )
    budget = cfg.api.max_compare_pairs
    pairs: list[ComparePair] = []
    fixes: list[Fix] = []
    used = 0
    for idx, p in enumerate(pairings):
        dl = design.lines[p.design] if p.design is not None else None
        bl = build.lines[p.build] if p.build is not None else None
        pair = ComparePair(
            index=idx,
            status=p.status,
            design_text=dl.ocr.text if dl else "",
            build_text=bl.ocr.text if bl else "",
        )
        if dl is not None and bl is not None and used < budget:
            used += 1
            dres = analyze(
                engine,
                store,
                AnalyzeBody(
                    upload_id=design.upload_id,
                    regions=[RegionSpec(bbox_px=dl.bbox_px)],
                    dpr=dpr_design,
                ),
            ).regions[0]
            bres = analyze(
                engine,
                store,
                AnalyzeBody(
                    upload_id=build.upload_id,
                    regions=[RegionSpec(bbox_px=bl.bbox_px)],
                    dpr=dpr_build,
                ),
            ).regions[0]
            pair = pair.model_copy(update={"design": dres, "build": bres})
            if p.status == "match":
                fx = _fixes(idx, dres, bres)
                pair = pair.model_copy(
                    update={"fixes": fx, "status": "mismatch" if fx else "match"}
                )
                fixes += fx
        pairs.append(pair)
        if on_event is not None:
            on_event(TraceEvent(type="region", region=idx))
    fixes.sort(key=lambda f: (-f.impact, f.region_index, f.prop))
    summary: dict[str, int] = {"match": 0, "mismatch": 0, "content_diff": 0, "unpaired": 0}
    for pr in pairs:
        summary[pr.status] += 1
    summary["fixes"] = len(fixes)
    resp = CompareResponse(id=rid, pairs=pairs, fixes=fixes, summary=summary)
    store.write_text(rid, "response.json", json.dumps(json.loads(resp.model_dump_json()), indent=1))
    return resp
