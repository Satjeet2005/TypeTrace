"""``analyze()``: stages 1-8 (preprocess, OCR, metrics, retrieval, shortlist, fit, verdict, output).

:class:`Engine` owns the heavy, reusable parts (index, embedder, OCR backend, process pool).
Candidate fitting runs in worker processes (``search.workers``); everything else is in-process.
"""

from __future__ import annotations

import logging
import multiprocessing as mp
import os
import time
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from typetrace.config import Config, default_config
from typetrace.errors import FitError, TypeTraceError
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
)
from typetrace.output.css import css_for
from typetrace.output.evidence import (
    build_evidence,
    heatmap_image,
    overlay_image,
    write_png,
    write_trace,
)
from typetrace.text import TesseractOcr, measure_line, read_line
from typetrace.verdict import FusionInput, Ranked, decide, disambiguating_chars, fused_scores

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
        self.workers = self.cfg.search.workers if workers is None else workers
        self._pool: ProcessPoolExecutor | None = None
        if self.workers > 0:
            self._pool = ProcessPoolExecutor(
                self.workers, mp_context=mp.get_context("spawn"), initializer=_init_worker
            )
            list(self._pool.map(_noop, range(self.workers)))  # warm the workers

    def close(self) -> None:
        if self._pool is not None:
            self._pool.shutdown()
            self._pool = None

    def _map(self, fn: Any, jobs: list[tuple[Any, ...]]) -> list[FileFit]:
        if self._pool is None:
            return [fn(j) for j in jobs]
        return list(self._pool.map(fn, jobs, chunksize=max(1, len(jobs) // (self.workers * 3))))

    # ------------------------------------------------------------------ analyze
    def analyze(
        self,
        req: AnalyzeRequest,
        force_slugs: Sequence[str] = (),
        only_slugs: Sequence[str] | None = None,
        only_files: Sequence[str] | None = None,
    ) -> Fitted:
        """Analyse one text region of an image (stages 1-8).

        ``force_slugs`` (benchmarks only) adds those families to the shortlist; ``only_slugs`` /
        ``only_files`` (benchmarks only) restrict it to those families / file names.
        """
        cfg = self.cfg
        timing: dict[str, float] = {}
        t_all = time.perf_counter()

        def lap(name: str, t0: float) -> float:
            timing[name] = timing.get(name, 0.0) + (time.perf_counter() - t0) * 1000
            return time.perf_counter()

        t = time.perf_counter()
        pre = preprocess(load_image(req.image_path), req.bbox_px)
        cov = pre.coverage
        t = lap("preprocess", t)
        warnings: list[str] = []
        try:
            line = read_line(cov, self.ocr, req.text)
        except TypeTraceError as exc:
            warnings.append(f"OCR failed: {exc}")
            line = None
        text = (line.text if line else "") or ""
        hyps = list(line.hypotheses) if line else []
        t = lap("ocr", t)
        if not text.strip():
            return Fitted(self._empty(pre.bbox_px, [*warnings, "no text recognised"], timing))
        metrics = measure_line(cov, text, cfg)
        facts = observed_facts(cov, text, metrics, cfg)
        obs = make_observation(cov, metrics.baseline_px, cfg)
        t = lap("metrics", t)

        dpr = req.dpr
        ink_h = metrics.ink_y1_px - metrics.ink_y0_px
        est_css = ink_h / (dpr or 1.0) / 0.85
        k = adaptive_k(len(text.replace(" ", "")), est_css, dpr, cfg)
        vec = self.embedder.embed([normalise_line(cov, cfg)])[0]
        hits = self.index.search_families(vec, k)
        entries = build_shortlist(hits, self.index, cfg, force_slugs)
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
        refined = self._map(
            _refine_job,
            [(f.path, f.points[0], text, obs, facts, cfg, 0.25, ex) for f in picks],
        )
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
            FusionInput(by_path[r.path].group, r.points[0].d, group_sim.get(by_path[r.path].group))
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
            }
            for i in order
        ]
        meta_info = {
            "top_sim": top_sim,
            "floor_sim": floor_sim,
            "n_chars": len(text.replace(" ", "")),
        }
        fitted = [fitted[i] for i in order]
        trace = [row for f in screen + refined for row in f.trace]
        if not fitted:
            return Fitted(
                self._empty(pre.bbox_px, [*warnings, "no candidate could be fitted"], timing)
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
        )
        # evidence files
        if req.out_dir:
            out = Path(req.out_dir)
            best = fitted[0].points[0]
            ev = build_evidence(obs, get_font(best.path), text, best.params(), cfg)
            write_png(out / "overlay.png", overlay_image(ev))
            write_png(out / "heatmap.png", heatmap_image(ev))
            write_trace(out / "trace.jsonl", trace)
            result = result.model_copy(
                update={
                    "evidence": Evidence(
                        overlay_png=str(out / "overlay.png"),
                        heatmap_png=str(out / "heatmap.png"),
                        trace_jsonl=str(out / "trace.jsonl"),
                        per_glyph_error=ev.glyph_errors,
                    )
                }
            )
        timing["total"] = (time.perf_counter() - t_all) * 1000
        result = result.model_copy(
            update={"timing_ms": {k2: round(v, 1) for k2, v in timing.items()}}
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

    def _empty(self, box: BBox, warnings: list[str], timing: dict[str, float]) -> RegionResult:
        return RegionResult(region=box, verdict="unknown", warnings=warnings, timing_ms=timing)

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
        warnings: list[str],
        timing: dict[str, float],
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
        ranked = [Ranked(p.path, by_path[p.path].slug, by_path[p.path].group, p.d) for p in ordered]
        best = pts[0]
        integer_win = best.advance_mode == "integer"
        dec = decide(ranked, integer_win, cfg)
        font = get_font(best.path)
        if integer_win:
            warnings.append(
                "hinted integer glyph advances fit best: low-confidence input (Chromium on Linux "
                "with full hinting); verdict capped at approximate"
            )
        if best.seed_warning:
            warnings.append(best.seed_warning)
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
            return Candidate(
                font_id=Path(p.path).name,
                family=f.family,
                style=f.style,
                license=f.license,
                params=p.params().model_copy(
                    update={"offset_x_px": p.offset_x_px, "offset_y_px": p.offset_y_px}
                ),
                d_score=round(p.d, 5),
            )

        dprs = [req.dpr] if req.dpr else [1.0, 2.0]
        css: list[CssResult] = [
            css_for(font.family, best.size_px, best.tracking_px, best.weight, font.is_variable, d)
            for d in dprs
        ]
        size_range, track_range = _resolution(
            best.size_px, best.tracking_px, best.dpr, text, obs, cfg, warnings
        )
        timing["verdict_css"] = (time.perf_counter() - t0) * 1000
        return RegionResult(
            region=box,
            verdict=dec.label,
            assumed_dpr=None if req.dpr else dprs,
            best=cand(best),
            candidates=[cand(p) for p in ordered[:5]],
            disambiguating_chars=disamb,
            css=css,
            size_css_range=size_range,
            tracking_em_range=track_range,
            timing_ms=timing,
            rendering_profile="hinted_integer_advances"
            if integer_win
            else "unhinted_linear_advances",
            warnings=warnings + ([dec.reason] if dec.reason and dec.label != "match" else []),
        )


def _resolution(
    size_px: float,
    tracking_px: float,
    dpr: float,
    text: str,
    obs: Observation,
    cfg: Config,
    warnings: list[str],
) -> tuple[tuple[float, float] | None, tuple[float, float] | None]:
    """Resolution intervals (+-``identifiability.tol_px`` device px) and unidentifiable warnings.

    Tracking moves the line width by ``tracking_em * size_px * (n_chars - 1)`` device px; size
    moves the ink height by ``ink_h / size_css`` device px per CSS px. A parameter whose 0.01 em
    (tracking) or 1 CSS px (size) step moves the measured extent by less than ``tol_px`` cannot
    be resolved: a warning is added and the interval is wider than the gate tolerance.
    """
    tol = cfg.identifiability.tol_px
    n_gaps = max(len(text) - 1, 0)
    ink_h = obs.ink_y1 - obs.ink_y0
    size_css = size_px / dpr
    size_rng = track_rng = None
    if ink_h > 0 and size_css > 0:
        per_css = ink_h / size_css
        half = tol / per_css
        size_rng = (round(size_css - half, 3), round(size_css + half, 3))
        if per_css < tol:
            warnings.append("font size cannot be resolved at this size (ink height too small)")
    if n_gaps > 0 and size_px > 0:
        half_em = tol / (size_px * n_gaps)
        c_em = tracking_px / size_px
        track_rng = (round(c_em - half_em, 4), round(c_em + half_em, 4))
        if 0.01 * size_px * n_gaps < tol:
            warnings.append("letter spacing cannot be resolved at this size")
    return size_rng, track_rng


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
