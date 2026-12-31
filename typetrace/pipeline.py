"""``analyze()``: stages 1-8 (preprocess, OCR, metrics, retrieval, shortlist, fit, verdict, output).

:class:`Engine` owns the heavy, reusable parts (index, embedder, OCR backend, process pool).
Candidate fitting runs in worker processes (``search.workers``); everything else is in-process.
"""

from __future__ import annotations

import logging
import multiprocessing as mp
import os
import time
from collections.abc import Callable, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from typetrace.config import Config, default_config
from typetrace.errors import CancelledError, FitError, TypeTraceError
from typetrace.fit.objective import Observation, make_observation
from typetrace.fit.search import (
    FileFit,
    Point,
    Window,
    full_line,
    get_font,
    refine,
    screen_font,
)
from typetrace.fit.seed import ObsFacts, observed_facts
from typetrace.fit.shortlist import ShortlistEntry, adaptive_k, build_shortlist
from typetrace.fit.variants import text_variants
from typetrace.fit.window import choose_window, choose_windows
from typetrace.fonts import FontInfo
from typetrace.index.embed import DinoEmbedder
from typetrace.index.samples import normalise_line
from typetrace.index.store import FontIndex
from typetrace.ingest import load_image, preprocess
from typetrace.models import (
    AnalyzeRequest,
    BBox,
    Candidate,
    CssResult,
    Evidence,
    RegionResult,
    RenderParams,
    TraceEvent,
    WarningItem,
)
from typetrace.output.css import css_for
from typetrace.output.evidence import (
    build_evidence,
    heatmap_image,
    mask_image,
    overlay_image,
    write_png,
    write_trace,
)
from typetrace.text import TesseractOcr, measure_line, read_line
from typetrace.text.glyph_boxes import glyph_crops
from typetrace.verdict import (
    FusionInput,
    Ranked,
    decide,
    disambiguating_chars,
    display_choice,
    fused_scores,
)

log = logging.getLogger(__name__)

Cov = NDArray[np.float32]
ROOT = Path(__file__).resolve().parent.parent


def _init_worker() -> None:
    import cv2

    cv2.setNumThreads(1)
    os.environ.setdefault("OMP_NUM_THREADS", "1")


def _screen_job(args: tuple[Any, ...]) -> FileFit:
    return screen_font(*args)


def _scale_point(p: Point, k: float, dpr: float) -> Point:
    """Convert a half-resolution point to full resolution (lengths ``* k``)."""
    return replace(
        p,
        size_px=p.size_px * k,
        tracking_px=p.tracking_px * k,
        size0=p.size0 * k,
        tracking0=p.tracking0 * k,
        ink_w0=p.ink_w0 * k,
        offset_x_px=p.offset_x_px * k,
        offset_y_px=p.offset_y_px * k,
        dpr=dpr,
    )


def _half(cov: Cov) -> Cov:
    """Half-resolution coverage (area average), ``(H//2, W//2) float32``."""
    import cv2

    h, w = cov.shape
    return np.ascontiguousarray(
        cv2.resize(cov, (max(w // 2, 1), max(h // 2, 1)), interpolation=cv2.INTER_AREA)
    )


def _refine_job(args: tuple[Any, ...]) -> FileFit:
    return refine(*args)


def _full_job(args: tuple[Any, ...]) -> FileFit:
    return full_line(*args)


@dataclass
class Fitted:
    """Everything the pipeline keeps about one analysed line (also used by the benchmarks)."""

    result: RegionResult
    points: list[Point] = field(default_factory=list)
    text: str = ""
    shortlist: list[ShortlistEntry] = field(default_factory=list)
    retrieval_designs: list[str] = field(default_factory=list)
    trace: list[dict[str, Any]] = field(default_factory=list)
    from_outside_top10: bool = False
    k: int = 10
    cand_info: list[dict[str, Any]] = field(default_factory=list)
    meta_info: dict[str, float] = field(default_factory=dict)


class Engine:
    """Reusable analysis engine. ``workers=0`` runs candidate fits in-process (tests)."""

    def __init__(
        self,
        index_dir: Path | None = None,
        config: Config | None = None,
        workers: int | None = None,
        device: str = "cpu",
    ) -> None:
        self.cfg = config or default_config()
        self.index = FontIndex(index_dir or ROOT / "data" / "index", self.cfg)
        self.embedder = DinoEmbedder(self.cfg, device=device)
        self.index.check_embedder(self.embedder.adapter_sha256)
        self.ocr = TesseractOcr(self.cfg)
        self.glyph: Any = None
        if self.cfg.glyph.enabled:
            from typetrace.index.glyph import GlyphScorer
            from typetrace.index.glyph_render import resolve_path

            gc = self.cfg.glyph
            self.glyph = GlyphScorer(
                resolve_path(gc.model, ROOT),
                resolve_path(gc.protos, ROOT),
                self.index.groups,
                gc.proto_tau,
                gc.head_weight,
            )
        self.workers = self.cfg.search.workers if workers is None else workers
        self._pool: ProcessPoolExecutor | None = None
        self._cancel: Callable[[], bool] | None = None  # set for the duration of analyze()
        if self.workers > 0:
            self._pool = ProcessPoolExecutor(
                self.workers, mp_context=mp.get_context("spawn"), initializer=_init_worker
            )
            list(self._pool.map(_noop, range(self.workers)))  # warm the workers

    def close(self) -> None:
        if self._pool is not None:
            self._pool.shutdown()
            self._pool = None

    def _check_cancel(self) -> None:
        if self._cancel is not None and self._cancel():
            raise CancelledError("analysis cancelled")

    def _map(self, fn: Any, jobs: list[tuple[Any, ...]]) -> list[FileFit]:
        """Run ``fn`` over ``jobs``; the cancel flag is checked between candidates (in process)
        or between batches of ``2 * workers`` candidates (process pool)."""
        if self._pool is None:
            out = []
            for j in jobs:
                self._check_cancel()
                out.append(fn(j))
            return out
        res: list[FileFit] = []
        step = max(1, self.workers * 2)
        for i in range(0, len(jobs), step):
            self._check_cancel()
            res.extend(self._pool.map(fn, jobs[i : i + step]))
        return res

    # ------------------------------------------------------------------ analyze
    def analyze(
        self,
        req: AnalyzeRequest,
        force_slugs: Sequence[str] = (),
        only_slugs: Sequence[str] | None = None,
        only_files: Sequence[str] | None = None,
        on_event: Callable[[TraceEvent], None] | None = None,
        cancel: Callable[[], bool] | None = None,
        exclude_groups: Sequence[str] = (),
    ) -> Fitted:
        """Analyse one text region of an image (stages 1-8).

        ``cancel`` is polled between pipeline stages and between candidate fits; when it returns
        true the analysis stops with ``CancelledError`` (a fit already running finishes first).

        ``on_event`` receives a ``stage`` event as each pipeline stage ends and ``candidate`` events
        (running best D per font) after screening and refinement; used by the API's SSE trace.
        ``force_slugs`` (benchmarks only) adds those families to the shortlist; ``only_slugs`` /
        ``only_files`` (benchmarks only) restrict it to those families / file names.
        ``exclude_groups`` (benchmarks only) removes those equivalence groups from retrieval and the
        shortlist: the simulated open set used to calibrate the unknown gate on tune lines.
        """
        self._cancel = cancel
        try:
            return self._analyze(
                req, force_slugs, only_slugs, only_files, on_event, tuple(exclude_groups)
            )
        finally:
            self._cancel = None

    def _analyze(
        self,
        req: AnalyzeRequest,
        force_slugs: Sequence[str] = (),
        only_slugs: Sequence[str] | None = None,
        only_files: Sequence[str] | None = None,
        on_event: Callable[[TraceEvent], None] | None = None,
        exclude_groups: tuple[str, ...] = (),
    ) -> Fitted:
        cfg = self.cfg
        timing: dict[str, float] = {}
        t_all = time.perf_counter()

        def emit(ev: TraceEvent) -> None:
            if on_event is not None:
                on_event(ev)

        def lap(name: str, t0: float) -> float:
            self._check_cancel()
            dt = (time.perf_counter() - t0) * 1000
            timing[name] = timing.get(name, 0.0) + dt
            emit(TraceEvent(type="stage", stage=name, ms=round(dt, 1)))
            return time.perf_counter()

        def candidates(fits: list[FileFit]) -> None:
            if on_event is None:
                return
            best: dict[str, float] = {}
            for step, row in enumerate((r for f in fits for r in f.trace), start=1):
                fid, d = str(row["file"]), float(row["d"])
                if d < best.get(fid, float("inf")):
                    best[fid] = d
                    emit(TraceEvent(type="candidate", font_id=fid, d=round(d, 5), step=step))

        t = time.perf_counter()
        pre = preprocess(load_image(req.image_path), req.bbox_px, cfg.ingest)
        cov = pre.coverage
        t = lap("preprocess", t)
        warnings: list[WarningItem] = []
        try:
            line = read_line(cov, self.ocr, req.text)
        except TypeTraceError as exc:
            warnings.append(WarningItem(code="ocr_failed", text=f"OCR failed: {exc}"))
            line = None
        text = (line.text if line else "") or ""
        hyps = list(line.hypotheses) if line else []
        t = lap("ocr", t)
        if not text.strip():
            return Fitted(
                self._empty(
                    pre.bbox_px,
                    [*warnings, WarningItem(code="ocr_failed", text="no text recognised")],
                    timing,
                )
            )
        metrics = measure_line(cov, text, cfg)
        facts = observed_facts(cov, text, metrics, cfg)
        obs = make_observation(cov, metrics.baseline_px, cfg)
        t = lap("metrics", t)

        dpr = req.dpr
        ink_h = metrics.ink_y1_px - metrics.ink_y0_px
        est_css = ink_h / (dpr or 1.0) / 0.85
        k = adaptive_k(len(text.replace(" ", "")), est_css, dpr, cfg)
        vec = self.embedder.embed([normalise_line(cov, cfg)])[0]
        if exclude_groups:
            hits = [
                h
                for h in self.index.search_families(vec, k + len(exclude_groups) + 8)
                if h.instances[0].group not in exclude_groups
            ][:k]
        else:
            hits = self.index.search_families(vec, k)
        glyph_pen: dict[str, float] = {}
        injected: dict[str, int] = {}
        if self.glyph is not None and line is not None:
            hits, glyph_pen, injected = self._glyph_inject(hits, cov, line, exclude_groups)
        entries = build_shortlist(hits, self.index, cfg, force_slugs)
        if exclude_groups:
            entries = [e for e in entries if e.group not in exclude_groups]
        if only_slugs is not None:
            entries = [e for e in entries if e.slug in set(only_slugs)]
        if only_files is not None:
            entries = [e for e in entries if Path(e.path).name in set(only_files)]
        t = lap("retrieval", t)

        paths = [e.path for e in entries]
        full_text, full_facts, full_obs = text, facts, obs
        win: tuple[str, Cov] | None = None
        extra: list[Window] = []
        if cfg.search.piecewise:
            pieces = choose_windows(cov, text, cfg, cfg.search.pieces)
            if pieces:
                win = pieces[0]
                for pt, pc in pieces[1:]:
                    pm = measure_line(pc, pt, cfg)
                    extra.append(
                        Window(
                            pt,
                            make_observation(pc, pm.baseline_px, cfg),
                            observed_facts(pc, pt, pm, cfg),
                        )
                    )
        else:
            win = choose_window(cov, text, cfg)
        if win is not None:
            text, wcov = win
            wm = measure_line(wcov, text, cfg)
            facts = observed_facts(wcov, text, wm, cfg)
            obs = make_observation(wcov, wm.baseline_px, cfg)
        ex = tuple(extra)
        if (
            cfg.search.halving
            and dpr is not None
            and (obs.ink_y1 - obs.ink_y0) >= cfg.search.halving_min_ink_px
        ):
            screen = self._screen_half(paths, text, obs, facts, dpr, cfg, ex, win, cov)
        else:
            screen = self._map(_screen_job, [(p, text, obs, facts, dpr, cfg, ex) for p in paths])
        screen = self._rescue_families(screen, entries, text, obs, facts, dpr, cfg, ex)
        candidates(screen)
        t = lap("screen", t)
        variants = text_variants(text, hyps, cfg) if (req.text is None) else [text]
        if len(variants) > 1:
            text, facts, obs, screen = self._choose_variant(
                variants, text, screen, cov, metrics, dpr, cfg, hyps, req
            )
            t = lap("variants", t)

        by_path = {e.path: e for e in entries}
        ranked = sorted((f for f in screen if f.points), key=lambda f: f.points[0].d)
        picks: list[FileFit] = []
        seen_fam: set[str] = set()
        for f in ranked:  # best file of each family first
            fam = by_path[f.path].slug
            if fam not in seen_fam:
                seen_fam.add(fam)
                picks.append(f)
            if len(picks) >= cfg.search.refine_top_k:
                break
        picked = {f.path for f in picks}
        for hit in hits[: cfg.fusion.refine_retrieval_top]:  # retrieval's own picks are refined too
            grp = hit.instances[0].group
            best_f = next((f for f in ranked if by_path[f.path].group == grp), None)
            if best_f is not None and best_f.path not in picked:
                picks.append(best_f)
                picked.add(best_f.path)
        if cfg.search.refine_extra != "none":
            picks = self._extra_files(picks, ranked, by_path, cfg.search.refine_extra)
        try_int = float("inf") if req.hinting_prior == "mac_win" else 0.25
        refined = self._map(
            _refine_job,
            [(f.path, f.points[0], text, obs, facts, cfg, try_int, ex) for f in picks],
        )
        candidates(refined)
        w1_info: dict[str, float] = {}
        if cfg.search.weight_search_margin > 0:
            more, w1_info = self._weight_search(
                picks, ranked, by_path, text, obs, facts, cfg, try_int, ex
            )
            if more:
                refined = refined + more
                candidates(more)
        t = lap("refine", t)
        if win is not None:
            text, facts, obs = full_text, full_facts, full_obs
            refined = self._map(
                _full_job,
                [(r.path, r.points[0], text, obs, facts, cfg) for r in refined if r.points],
            )
            t = lap("full_line", t)

        fitted = [r for r in refined if r.points]
        group_sim = {h.instances[0].group: h.score for h in hits}
        top_sim = hits[0].score if hits else 0.0
        floor_sim = hits[-1].score if hits else 0.0
        items = [
            FusionInput(
                by_path[r.path].group,
                r.points[0].d,
                group_sim.get(by_path[r.path].group),
                glyph_pen.get(by_path[r.path].group, 0.0),
            )
            for r in fitted
        ]
        fscore = fused_scores(items, top_sim, floor_sim, len(text.replace(" ", "")), cfg)
        order = sorted(range(len(fitted)), key=lambda i: (fscore[i], fitted[i].path))
        cand_info = [
            {
                "file": Path(fitted[i].path).name,
                "group": items[i].group,
                "d": items[i].d,
                "sim": items[i].sim,
                "fused": fscore[i],
                "pen": glyph_pen.get(items[i].group),
                "inj": injected.get(items[i].group),
            }
            for i in order
        ]
        meta_info = {
            **w1_info,
            "top_sim": top_sim,
            "floor_sim": floor_sim,
            "n_chars": len(text.replace(" ", "")),
        }
        fitted = [fitted[i] for i in order]
        trace = [row for f in screen + refined for row in f.trace]
        if not fitted:
            return Fitted(
                self._empty(
                    pre.bbox_px,
                    [
                        *warnings,
                        WarningItem(code="verdict_note", text="no candidate could be fitted"),
                    ],
                    timing,
                )
            )
        result = self._finish(
            req,
            pre.bbox_px,
            text,
            obs,
            metrics.baseline_px,
            fitted,
            screen,
            by_path,
            warnings,
            timing,
            top_sim,
        )
        # evidence files
        if req.out_dir:
            out = Path(req.out_dir)
            best = fitted[0].points[0]
            ev = build_evidence(obs, get_font(best.path), text, best.params(), cfg)
            write_png(out / "overlay.png", overlay_image(ev))
            write_png(out / "heatmap.png", heatmap_image(ev))
            write_trace(out / "trace.jsonl", trace)
            write_png(out / "original.png", mask_image(ev.observed))
            write_png(out / "reconstruction.png", mask_image(ev.rendered))
            oh, ow = ev.observed.shape
            result = result.model_copy(
                update={
                    "evidence": Evidence(
                        overlay_png=str(out / "overlay.png"),
                        heatmap_png=str(out / "heatmap.png"),
                        original_png=str(out / "original.png"),
                        reconstruction_png=str(out / "reconstruction.png"),
                        trace_jsonl=str(out / "trace.jsonl"),
                        per_glyph_error=ev.glyph_errors,
                        glyph_boxes=ev.glyph_boxes,
                        crop_origin_px=(obs.crop_x0, obs.crop_y0),
                        crop_size_px=(ow, oh),
                        glyph_error_ok=cfg.verdict.glyph_error_ok,
                        glyph_error_warn=cfg.verdict.glyph_error_warn,
                    )
                }
            )
        timing["total"] = (time.perf_counter() - t_all) * 1000
        w_items = list(result.warning_items)
        low = [c for c in (line.chars if line else []) if c.conf < cfg.verdict.low_ocr_conf]
        if line is not None and line.source == "ocr" and low:
            w_items.append(
                WarningItem(
                    code="low_ocr_confidence",
                    text="low OCR confidence for: " + " ".join(f"'{c.char}'" for c in low),
                )
            )
        result = result.model_copy(
            update={
                "timing_ms": {k2: round(v, 1) for k2, v in timing.items()},
                "ocr": line,
                "metrics": metrics,
                "text": full_text,
                "warning_items": w_items,
                "warnings": [w.text for w in w_items],
            }
        )
        top10 = {h.slug for h in hits[: cfg.shortlist.k_default]}
        best_group = by_path[fitted[0].points[0].path].group
        return Fitted(
            result,
            [f.points[0] for f in fitted],
            text,
            entries,
            [h.slug for h in hits],
            trace,
            from_outside_top10=best_group not in top10,
            k=k,
            cand_info=cand_info,
            meta_info=meta_info,
        )

    # ----------------------------------------------------------------- helpers
    def _weight_search(
        self,
        picks: list[FileFit],
        ranked: list[FileFit],
        by_path: dict[str, ShortlistEntry],
        text: str,
        obs: Any,
        facts: Any,
        cfg: Config,
        try_int: float,
        ex: Any,
    ) -> tuple[list[FileFit], dict[str, float]]:
        """W1: weight-only refinement of the static files of weight-uncertain families.

        For each picked design with a static best file, ``margin`` = screening D of the best file
        of a different weight class minus the best file's D. Below ``search.weight_search_margin``
        every other static file of the family (same upright/italic kind, at most
        ``weight_search_max_files``) is refined from its own screening point.
        """
        from typetrace.fit.search import get_font

        theta = cfg.search.weight_search_margin
        have = {f.path for f in picks}
        todo: list[FileFit] = []
        margins: list[float] = []
        for f in picks:
            name = Path(f.path).name.lower()
            if "[" in name:
                continue  # variable file: continuous weight sweep already in the fit
            fam = [
                g
                for g in ranked
                if by_path[g.path].slug == by_path[f.path].slug
                and "[" not in Path(g.path).name.lower()
                and ("italic" in Path(g.path).name.lower()) == ("italic" in name)
            ]
            wcls = {g.path: get_font(g.path).os2_weight_class for g in fam}
            others = [g for g in fam if wcls[g.path] != wcls[f.path]]
            if not others:
                continue
            m = min(g.points[0].d for g in others) - f.points[0].d
            margins.append(m)
            if m < theta:
                n_fam = 0
                for g in sorted(others, key=lambda g: (g.points[0].d, g.path)):
                    if g.path not in have and n_fam < cfg.search.weight_search_max_files:
                        have.add(g.path)
                        todo.append(g)
                        n_fam += 1
        info = {
            "w1_margin": min(margins) if margins else float("nan"),
            "w1_triggered": float(bool(todo)),
        }
        if not todo:
            return [], info
        out = self._map(
            _refine_job, [(g.path, g.points[0], text, obs, facts, cfg, try_int, ex) for g in todo]
        )
        return out, info

    def _extra_files(
        self,
        picks: list[FileFit],
        ranked: list[FileFit],
        by_path: dict[str, ShortlistEntry],
        mode: str,
    ) -> list[FileFit]:
        """SL-01: add more files of each picked family to the refinement set.

        ``second``: the next-best screened file of the family. ``neighbours``: the previous and
        next weight among the family's screened files of the same kind (static or variable,
        upright or italic). Files already picked are skipped; order is deterministic.
        """
        from typetrace.fit.search import get_font

        # instance weight for variable fonts, OS/2 weight class for static files (weight is None)
        inst_w = {str(i.path): i.weight for i in self.index.instances}

        def weight_of(path: str) -> float:
            w = inst_w.get(path)
            return float(w) if w is not None else float(get_font(path).os2_weight_class)

        def kind(path: str) -> tuple[bool, bool]:
            name = Path(path).name.lower()
            return ("[" in name, "italic" in name)

        have = {f.path for f in picks}
        out = list(picks)
        for f in picks:
            fam = [g for g in ranked if by_path[g.path].slug == by_path[f.path].slug]
            if mode == "second":
                extra = [g for g in fam if g.path not in have][:1]
            else:
                same = sorted(
                    (g for g in fam if kind(g.path) == kind(f.path)),
                    key=lambda g: (weight_of(g.path), g.path),
                )
                paths = [g.path for g in same]
                extra = []
                if f.path in paths:
                    i = paths.index(f.path)
                    extra = [same[j] for j in (i - 1, i + 1) if 0 <= j < len(same)]
                extra = [g for g in extra if g.path not in have]
            for g in extra:
                have.add(g.path)
                out.append(g)
        return out

    def _glyph_inject(
        self, hits: list[Any], cov: Cov, line: Any, exclude_groups: tuple[str, ...]
    ) -> tuple[list[Any], dict[str, float], dict[str, int]]:
        """Add the glyph ranking's top designs after retrieval's first hit; per-design penalty.

        Returns ``(hits, penalty per design, {injected design: 1-based glyph rank})``.

        Injected designs carry the retrieval floor similarity, so ``top_sim`` is unchanged.
        """
        gc = self.cfg.glyph
        crops, chars = glyph_crops(cov, line)
        res = self.glyph.score(crops, chars)
        if res is None or not hits:
            return hits, {}, {}
        pen = res.penalty
        groups: list[str] = self.glyph.groups
        pen_by = {g: float(pen[i]) for i, g in enumerate(groups)}
        if gc.inject_m <= 0:
            return hits, pen_by, {}
        have = {h.instances[0].group for h in hits}
        floor = hits[-1].score
        order = sorted(
            (i for i, g in enumerate(groups) if g not in exclude_groups),
            key=lambda i: (float(pen[i]), groups[i]),
        )[: gc.inject_m]
        new = [(r + 1, groups[i]) for r, i in enumerate(order) if groups[i] not in have]
        extra = [self.index.hit_for_group(g, floor) for _, g in new]
        return [hits[0], *extra, *hits[1:]], pen_by, {g: r for r, g in new}

    def _rescue_families(
        self,
        screen: list[FileFit],
        entries: list[ShortlistEntry],
        text: str,
        obs: Observation,
        facts: ObsFacts,
        dpr: float | None,
        cfg: Config,
        ex: tuple[Window, ...],
    ) -> list[FileFit]:
        """Stroke pruning never removes a whole family: its closest file is screened anyway."""
        if not cfg.search.stroke_filter:
            return screen
        slug_of = {e.path: e.slug for e in entries}
        alive = {slug_of[f.path] for f in screen if f.points}
        best: dict[str, FileFit] = {}
        for f in screen:
            sl = slug_of[f.path]
            rescue = not f.points and sl not in alive and f.pruned_err is not None
            if rescue and (sl not in best or (f.pruned_err or 0.0) < (best[sl].pruned_err or 9.0)):
                best[sl] = f
        if not best:
            return screen
        redo = {f.path for f in best.values()}
        res = self._map(
            _screen_job, [(p, text, obs, facts, dpr, cfg, ex, True) for p in sorted(redo)]
        )
        by = {r.path: r for r in res}
        return [by.get(f.path, f) for f in screen]

    def _screen_half(
        self,
        paths: list[str],
        text: str,
        obs: Observation,
        facts: ObsFacts,
        dpr: float | None,
        cfg: Config,
        extra: tuple[Window, ...],
        win: tuple[str, Cov] | None,
        cov: Cov,
    ) -> list[FileFit]:
        """Coarse screen of every candidate at half resolution; points are rescaled to full size."""
        src = win[1] if win is not None else cov
        hc = _half(src)
        hm = measure_line(hc, text, cfg)
        hobs = make_observation(hc, hm.baseline_px, cfg)
        hfacts = observed_facts(hc, text, hm, cfg)
        hex_: list[Window] = []
        for w in extra:
            # extra windows are screened at half resolution too (rebuilt from their full obs)
            wc = _half(w.obs.cov)
            wm = measure_line(wc, w.text, cfg)
            hex_.append(
                Window(
                    w.text,
                    make_observation(wc, wm.baseline_px, cfg),
                    observed_facts(wc, w.text, wm, cfg),
                )
            )
        hdpr = None if dpr is None else dpr / 2.0
        res = self._map(
            _screen_job, [(p, text, hobs, hfacts, hdpr, cfg, tuple(hex_)) for p in paths]
        )
        out: list[FileFit] = []
        for f in res:
            pts = [_scale_point(p, 2.0, p.dpr * 2.0) for p in f.points]
            out.append(replace(f, points=pts))
        return out

    def _empty(
        self, box: BBox, warnings: list[WarningItem], timing: dict[str, float]
    ) -> RegionResult:
        return RegionResult(
            region=box,
            verdict="unknown",
            warnings=[w.text for w in warnings],
            warning_items=warnings,
            timing_ms=timing,
        )

    def _choose_variant(
        self,
        variants: list[str],
        text: str,
        screen: list[FileFit],
        cov: Cov,
        metrics: Any,
        dpr: float | None,
        cfg: Config,
        hyps: list[tuple[str, float]],
        req: AnalyzeRequest,
    ) -> tuple[str, ObsFacts, Observation, list[FileFit]]:
        """Pick the text hypothesis with the lowest D on the 5 best files; refit the screen."""
        top = sorted((f for f in screen if f.points), key=lambda f: f.points[0].d)[:5]
        best: tuple[float, str, list[FileFit]] = (
            min((f.points[0].d for f in top), default=9.0),
            text,
            screen,
        )
        for v in variants[1:]:
            try:
                m2 = measure_line(cov, v, cfg)
                f2 = observed_facts(cov, v, m2, cfg)
                o2 = make_observation(cov, m2.baseline_px, cfg)
            except TypeTraceError:
                continue
            res = self._map(_screen_job, [(f.path, v, o2, f2, dpr, cfg) for f in top])
            d = min((r.points[0].d for r in res if r.points), default=9.0)
            if d < best[0] * 0.97:  # require a real improvement over the current best text
                best = (d, v, res)
        chosen = best[1]
        if chosen == text:
            m = measure_line(cov, text, cfg)
            return (
                text,
                observed_facts(cov, text, m, cfg),
                make_observation(cov, m.baseline_px, cfg),
                screen,
            )
        m = measure_line(cov, chosen, cfg)
        facts = observed_facts(cov, chosen, m, cfg)
        obs = make_observation(cov, m.baseline_px, cfg)
        # the variant's screen only covers the top files; keep them as the candidate pool
        return chosen, facts, obs, best[2]

    def _finish(
        self,
        req: AnalyzeRequest,
        box: BBox,
        text: str,
        obs: Observation,
        baseline: float,
        fitted: list[FileFit],
        screen: list[FileFit],
        by_path: dict[str, ShortlistEntry],
        warnings: list[WarningItem],
        timing: dict[str, float],
        top_sim: float | None = None,
    ) -> RegionResult:
        cfg = self.cfg
        t0 = time.perf_counter()
        pts = [f.points[0] for f in fitted]
        rest = [
            f.points[0]
            for f in sorted((f for f in screen if f.points), key=lambda f: f.points[0].d)
            if f.path not in {p.path for p in pts}
        ]
        ordered = pts + rest[:6]
        ranked = [
            Ranked(
                p.path,
                by_path[p.path].slug,
                by_path[p.path].group,
                p.d,
                len(self.index.group_info(by_path[p.path].group)[1]) or 1,
            )
            for p in ordered
        ]
        best = pts[0]
        integer_win = best.advance_mode == "integer"
        dec = decide(ranked, integer_win, cfg, top_sim, self.index.near_dups)
        eq_groups = {ranked[0].group, *(r.group for r in dec.equivalents)}
        if dec.label == "equivalent_set" and dec.equivalents:
            # near-duplicate designs are shown with the Latin-primary family first (M7.3 tie-break)
            pool = [ranked[0], *dec.equivalents]
            k = display_choice(
                [(self.index.group_info(r.group)[0] or r.slug, r.d, r.slug) for r in pool]
            )
            if k:
                i = next(j for j, r in enumerate(ranked) if r.path == pool[k].path)
                ordered[0], ordered[i] = ordered[i], ordered[0]
                ranked[0], ranked[i] = ranked[i], ranked[0]
                best = ordered[0]
        font = get_font(best.path)
        if integer_win:
            warnings.append(
                WarningItem(
                    code="hinted_input",
                    text="hinted integer glyph advances fit best: low-confidence input (Chromium "
                    "on Linux with full hinting); verdict capped at approximate",
                )
            )
        if best.seed_warning:
            warnings.append(WarningItem(code="seed_disagreement", text=best.seed_warning))
        rival = (
            dec.rivals[0]
            if dec.rivals
            else next((r for r in ranked[1:] if r.group != ranked[0].group), None)
        )
        disamb: list[str] = []
        if rival is not None:
            rp = next(p for p in ordered if p.path == rival.path)
            disamb = disambiguating_chars(
                font, best.params(), get_font(rp.path), rp.params(), None, cfg
            )

        def cand(p: Point) -> Candidate:
            f = get_font(p.path)
            grp = by_path[p.path].group
            canonical, members = self.index.group_info(grp)
            member_ids, member_lic = (
                self.index.group_members(
                    grp, members, "italic" if "italic" in f.style.lower() else "normal"
                )
                if len(members) > 1
                else ([], [])
            )
            return Candidate(
                member_font_ids=member_ids,
                member_licenses=member_lic,
                group=grp,
                canonical_family=canonical or f.family,
                members=members if len(members) > 1 else [],
                font_id=Path(p.path).name,
                family=f.family,
                style=f.style,
                license=f.license,
                params=p.params().model_copy(
                    update={
                        "offset_x_px": p.offset_x_px,
                        "offset_y_px": p.offset_y_px,
                        "weight": _file_weight(p.weight, f),
                    }
                ),
                d_score=round(p.d, 5),
            )

        dprs = [req.dpr] if req.dpr else [1.0, 2.0]
        css: list[CssResult] = [
            css_for(
                font.family,
                best.size_px,
                best.tracking_px,
                _file_weight(best.weight, font),
                font.is_variable,
                d,
            )
            for d in dprs
        ]
        size_range, track_range = _resolution(
            best.size_px,
            best.tracking_px,
            best.dpr,
            req.dpr is not None,
            best.d <= cfg.identifiability.reliable_max_d,
            text,
            obs,
            cfg,
            warnings,
        )
        timing["verdict_css"] = (time.perf_counter() - t0) * 1000
        if req.dpr is None:
            warnings.append(
                WarningItem(
                    code="dpr_assumed",
                    severity="info",
                    text="device pixel ratio not given: CSS values are for 1x and 2x",
                )
            )
        if dec.reason and dec.label != "match":
            warnings.append(WarningItem(code="verdict_note", severity="info", text=dec.reason))
        ink_h = obs.ink_y1 - obs.ink_y0
        if (
            best.weight is not None
            and best.weight <= cfg.verdict.thin_weight_max
            and ink_h < cfg.verdict.thin_ink_px
        ):
            warnings.append(
                WarningItem(
                    code="thin_weight",
                    severity="info",
                    text="very thin strokes at this size: weight is hard to measure",
                )
            )
        # the five best, plus every member of a near-duplicate equivalent set
        shown = [
            p
            for i, p in enumerate(ordered)
            if i < 5 or (dec.label == "equivalent_set" and by_path[p.path].group in eq_groups)
        ]
        ranks = [p.d for p in shown]
        groups = [by_path[p.path].group for p in shown]

        def margin(i: int) -> float | None:
            nxt = next((j for j in range(i + 1, len(ranks)) if groups[j] != groups[i]), None)
            return None if nxt is None else round(ranks[nxt] - ranks[i], 5)

        cands = [
            cand(p).model_copy(
                update={
                    "rank": i,
                    "margin_to_next": margin(i),
                    "in_equivalent_set": dec.label == "equivalent_set"
                    and (groups[i] == ranked[0].group or groups[i] in eq_groups),
                }
            )
            for i, p in enumerate(shown)
        ]
        if dec.label == "equivalent_set" and cands[0].members:
            css = [
                css_for(
                    font.family,
                    best.size_px,
                    best.tracking_px,
                    _file_weight(best.weight, font),
                    font.is_variable,
                    d,
                    stack=cands[0].members,
                )
                for d in dprs
            ]
        return RegionResult(
            region=box,
            verdict=dec.label,
            assumed_dpr=None if req.dpr else dprs,
            best=cands[0],
            candidates=cands,
            disambiguating_chars=disamb,
            css=css,
            size_css_range=size_range,
            tracking_em_range=track_range,
            timing_ms=timing,
            rendering_profile="hinted_integer_advances"
            if integer_win
            else "unhinted_linear_advances",
            warnings=[w.text for w in warnings],
            warning_items=warnings,
            size_px=round(best.size_px, 3),
            dpr=best.dpr,
            text=text,
            index_families=len(self.index.group_of),
        )


def _resolution(
    size_px: float,
    tracking_px: float,
    dpr: float,
    dpr_known: bool,
    reliable: bool,
    text: str,
    obs: Observation,
    cfg: Config,
    warnings: list[WarningItem],
) -> tuple[tuple[float, float] | None, tuple[float, float] | None]:
    """Reported intervals for size (CSS px) and tracking (em), and unidentifiable warnings.

    Intervals use the calibrated half-widths ``size_range_px`` / ``tracking_range_px`` (90% of
    reliable synth-tune lines contain the truth), not the gate tolerance. Tracking moves the line
    width by ``tracking_em * size_px * (n_chars - 1)`` device px; size moves the ink height by
    ``ink_h / size_css`` device px per CSS px. A parameter whose 0.01 em (tracking) or 1 CSS px
    (size) step moves the extent by less than ``tol_px`` cannot be resolved (warning).
    With an unknown DPR the size interval is the union over ``plausible_dprs``. When the fit is
    unreliable (best D above ``identifiability.reliable_max_d``) no interval is reported: a
    precise-looking range around a poor fit would mislead, so a ``measurement_unreliable`` warning
    is added instead.
    """
    tol = cfg.identifiability.tol_px
    n_gaps = max(len(text) - 1, 0)
    ink_h = obs.ink_y1 - obs.ink_y0
    size_css = size_px / dpr
    size_rng = track_rng = None
    if ink_h > 0 and size_css > 0:
        if ink_h / size_css < tol:
            warnings.append(
                WarningItem(
                    code="size_unresolvable",
                    text="font size cannot be resolved at this size (ink height too small)",
                )
            )
        if reliable:
            dprs = (dpr,) if dpr_known else cfg.identifiability.plausible_dprs
            half = cfg.identifiability.size_range_px
            lo = min((size_px - half * size_px / ink_h) / d for d in dprs)
            hi = max((size_px + half * size_px / ink_h) / d for d in dprs)
            size_rng = (round(lo, 3), round(hi, 3))
    if n_gaps > 0 and size_px > 0:
        if 0.01 * size_px * n_gaps < tol:
            warnings.append(
                WarningItem(
                    code="tracking_unresolvable",
                    text="letter spacing cannot be resolved at this size",
                )
            )
        if reliable:
            half_em = cfg.identifiability.tracking_range_px / (size_px * n_gaps)
            c_em = tracking_px / size_px
            track_rng = (round(c_em - half_em, 4), round(c_em + half_em, 4))
    if not reliable:
        warnings.append(
            WarningItem(
                code="measurement_unreliable",
                text="the fit is poor: size and letter spacing cannot be reported reliably",
            )
        )
    return size_rng, track_rng


def _file_weight(weight: float | None, font: FontInfo) -> float | None:
    """Weight to report: the fitted ``wght`` for variable fonts, the file's OS/2 ``usWeightClass``
    for a static file (the fit carries no weight for those)."""
    if font.is_variable or weight is not None:
        return weight
    return float(font.os2_weight_class)


def _noop(_: int) -> int:
    return 0


_ENGINE: Engine | None = None


def analyze(req: AnalyzeRequest) -> RegionResult:
    """Convenience wrapper around a lazily created default :class:`Engine`."""
    global _ENGINE
    if _ENGINE is None:
        _ENGINE = Engine()
    return _ENGINE.analyze(req).result


__all__ = ["Engine", "FitError", "Fitted", "RenderParams", "analyze"]
