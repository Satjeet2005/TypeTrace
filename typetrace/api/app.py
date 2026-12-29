"""FastAPI app: thin REST wrapper over :mod:`typetrace.api.service` (M6).

Every JSON body is a model of :mod:`typetrace.models`. Errors are
``{"error_id", "code", "message"}``. Analysis runs on a single worker thread (the engine owns a
process pool and is CPU-bound); ``GET /v1/analyze/{id}/trace`` streams its progress as SSE.
"""

from __future__ import annotations

import asyncio
import logging
import threading
import uuid
from collections.abc import AsyncIterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Annotated, Any

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from sse_starlette.sse import EventSourceResponse

from typetrace import __version__
from typetrace.api import service
from typetrace.errors import CancelledError, TypeTraceError
from typetrace.models import (
    AnalyzeBody,
    AnalyzeResponse,
    CompareResponse,
    DetectResponse,
    ErrorBody,
    RegionResult,
    TraceEvent,
)
from typetrace.output.store import RunStore, StoreError
from typetrace.pipeline import Engine

log = logging.getLogger(__name__)

ERRORS: dict[int | str, dict[str, Any]] = {
    400: {"model": ErrorBody},
    422: {"model": ErrorBody},
    500: {"model": ErrorBody},
}


class Job:
    """A running or finished analysis: its events (for SSE) and its result."""

    def __init__(self) -> None:
        self.events: list[TraceEvent] = []
        self.result: AnalyzeResponse | CompareResponse | None = None
        self.error: TraceEvent | None = None
        self.done = threading.Event()
        self.cancel = threading.Event()
        self.cancelled = False
        self.lock = threading.Lock()

    def push(self, ev: TraceEvent) -> None:
        with self.lock:
            self.events.append(ev)


_EVIDENCE_KEYS = (
    "overlay_png",
    "heatmap_png",
    "original_png",
    "reconstruction_png",
    "trace_jsonl",
)


def _url(value: str | None) -> str | None:
    """``.../runs/<run>/region-NN/<file>`` (as written by the store) -> API URL."""
    if not value:
        return None
    p = Path(value)
    return f"/v1/evidence/{p.parent.parent.name}/{int(p.parent.name.split('-')[1])}/{p.name}"


def _localize_region(r: RegionResult) -> RegionResult:
    ev = r.evidence
    return r.model_copy(
        update={"evidence": ev.model_copy(update={k: _url(getattr(ev, k)) for k in _EVIDENCE_KEYS})}
    )


def localize(resp: AnalyzeResponse) -> AnalyzeResponse:
    """Replace evidence file paths by the URLs the API serves them at."""
    return resp.model_copy(update={"regions": [_localize_region(r) for r in resp.regions]})


def localize_compare(resp: CompareResponse) -> CompareResponse:
    """Same for the regions of a compare result."""
    pairs = [
        p.model_copy(
            update={
                "design": _localize_region(p.design) if p.design else None,
                "build": _localize_region(p.build) if p.build else None,
            }
        )
        for p in resp.pairs
    ]
    return resp.model_copy(update={"pairs": pairs})


def create_app(engine: Engine | None = None, store: RunStore | None = None) -> FastAPI:
    """Build the app. ``engine`` / ``store`` can be injected (tests); defaults are lazy."""
    app = FastAPI(title="TypeTrace", version=__version__)
    state: dict[str, Any] = {"engine": engine, "store": store, "lock": threading.RLock()}
    jobs: dict[str, Job] = {}
    pool = ThreadPoolExecutor(max_workers=1)

    def eng() -> Engine:
        with state["lock"]:
            if state["engine"] is None:
                state["engine"] = Engine()
            return state["engine"]  # type: ignore[no-any-return]

    def st() -> RunStore:
        with state["lock"]:
            if state["store"] is None:
                cfg = eng().cfg
                state["store"] = RunStore(
                    Path(cfg.api.data_dir), cfg.api.max_upload_mb * 1024 * 1024
                )
            return state["store"]  # type: ignore[no-any-return]

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(eng().cfg.api.cors_origins) if engine else ["http://localhost:5173"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    def err(status: int, code: str, message: str) -> JSONResponse:
        return JSONResponse(
            status_code=status,
            content={"error_id": uuid.uuid4().hex[:12], "code": code, "message": message},
        )

    @app.exception_handler(StoreError)
    async def _store_error(_: Request, exc: StoreError) -> JSONResponse:
        return err(400, "bad_input", str(exc))

    @app.exception_handler(TypeTraceError)
    async def _engine_error(_: Request, exc: TypeTraceError) -> JSONResponse:
        return err(422, type(exc).__name__, str(exc))

    @app.exception_handler(Exception)
    async def _unexpected(_: Request, exc: Exception) -> JSONResponse:
        eid = uuid.uuid4().hex[:12]
        log.exception("unhandled error %s", eid)
        return JSONResponse(
            status_code=500,
            content={"error_id": eid, "code": "internal", "message": "internal error"},
        )

    @app.get("/v1/health")
    def health() -> dict[str, Any]:
        """Engine status: version and number of indexed font families."""
        e = eng()
        return {"status": "ok", "version": __version__, "index_families": len(e.index.group_of)}

    @app.post("/v1/detect", response_model=DetectResponse, responses=ERRORS)
    async def detect(image: Annotated[UploadFile, File()]) -> DetectResponse:
        """Find text lines in an uploaded screenshot (multipart field `image`); returns an
        upload id, DPR guess and one OCR line per box.
        """
        data = await image.read()
        return await asyncio.get_running_loop().run_in_executor(
            pool, service.detect, eng(), st(), data
        )

    def start(fn: Any, key: str) -> str:
        known = jobs.get(key)
        if known is not None and not known.cancelled and known.error is None:
            return key  # identical request (same deterministic run id): queued, running or finished
        job = Job()
        jobs[key] = job

        def run() -> None:
            try:
                job.result = fn(job.push, job.cancel.is_set)
            except CancelledError:
                job.cancelled = True
                job.push(TraceEvent(type="cancelled", message="analysis cancelled"))
            except Exception as exc:
                eid = uuid.uuid4().hex[:12]
                log.exception("job %s failed (%s)", key, eid)
                job.error = TraceEvent(type="error", message=str(exc), error_id=eid)
                job.push(job.error)
            finally:
                if job.error is None and not job.cancelled:
                    job.push(TraceEvent(type="done"))
                job.done.set()

        pool.submit(run)
        return key

    @app.post("/v1/analyze", response_model=AnalyzeResponse, responses=ERRORS)
    async def analyze(body: AnalyzeBody, wait: bool = True) -> AnalyzeResponse | JSONResponse:
        """Fit the chosen regions; `wait=false` returns 202 with a run id to follow via
        `/trace` and `GET /v1/analyze/{id}`.
        """
        store = st()
        store.upload_path(body.upload_id)  # fail early with 400 on an unknown upload
        service.check_supported(body)  # 422 before any job exists
        rid = service.run_id_for(body)
        start(lambda sink, cancel: service.analyze(eng(), store, body, sink, cancel), rid)
        if not wait:
            return JSONResponse(status_code=202, content={"id": rid})
        job = jobs[rid]
        await asyncio.get_running_loop().run_in_executor(None, job.done.wait)
        if job.cancelled:
            return err(409, "cancelled", "analysis was cancelled")
        if job.error is not None:
            return err(500, "analysis_failed", job.error.message or "analysis failed")
        assert isinstance(job.result, AnalyzeResponse)
        return localize(job.result)

    @app.get("/v1/analyze/{run_id}", response_model=AnalyzeResponse, responses=ERRORS)
    def analysis(run_id: str) -> AnalyzeResponse | JSONResponse:
        """Fetch a finished analysis (202 while it is still running)."""
        job = jobs.get(run_id)
        if job is not None and not job.done.is_set():
            return JSONResponse(status_code=202, content={"id": run_id, "status": "running"})
        if job is not None and job.cancelled:
            return err(409, "cancelled", "analysis was cancelled")
        if job is not None and job.error is not None:
            return err(500, "analysis_failed", job.error.message or "analysis failed")
        if job is not None and isinstance(job.result, AnalyzeResponse):
            return localize(job.result)
        text = st().read_text(run_id, "response.json")
        if text is None:
            return err(404, "not_found", "unknown analysis id")
        return localize(AnalyzeResponse.model_validate_json(text))

    @app.get(
        "/v1/analyze/{run_id}/trace",
        responses={200: {"model": TraceEvent, "description": "text/event-stream of TraceEvent"}},
    )
    async def trace(run_id: str) -> EventSourceResponse:
        """Server-sent events for a run: stage timings, candidate residuals, then done, error
        or cancelled.
        """
        job = jobs.get(run_id)
        if job is None:
            raise StoreError("unknown analysis id (trace is only kept while the server runs)")

        async def gen() -> AsyncIterator[dict[str, str]]:
            sent = 0
            while True:
                with job.lock:
                    batch = job.events[sent:]
                sent += len(batch)
                for ev in batch:
                    yield {"event": ev.type, "data": ev.model_dump_json(exclude_none=True)}
                    if ev.type in ("done", "error", "cancelled"):
                        return
                await asyncio.sleep(0.05)

        return EventSourceResponse(gen())

    @app.get("/v1/evidence/{run_id}/{region}/{name}")
    def evidence(run_id: str, region: int, name: str) -> FileResponse:
        """One evidence file of a region: overlay, heatmap, original, reconstruction or the
        optimiser trace.
        """
        path = st().evidence_path(run_id, region, name)
        return FileResponse(path, media_type="application/x-ndjson" if name.endswith("l") else None)

    @app.post("/v1/analyze/{run_id}/cancel", status_code=202, responses=ERRORS)
    def cancel(run_id: str) -> JSONResponse:
        """Ask a running analysis to stop; it ends at the next candidate / stage boundary."""
        job = jobs.get(run_id)
        if job is None:
            return err(404, "not_found", "unknown analysis id")
        if job.done.is_set():
            return err(409, "already_finished", "analysis already finished")
        job.cancel.set()
        return JSONResponse(status_code=202, content={"id": run_id, "status": "cancelling"})

    @app.get("/v1/fonts/{font_id}/file")
    def font_file(font_id: str) -> FileResponse:
        """The font file of an indexed, openly licensed font (for browser previews)."""
        e = eng()
        for inst in sorted(e.index.instances, key=lambda i: str(i.path)):
            if Path(inst.path).name == font_id:
                if inst.license not in e.cfg.licenses.accepted:
                    raise StoreError("font licence does not allow serving the file")
                return FileResponse(inst.path, media_type="font/ttf")
        raise StoreError("unknown font")

    @app.post("/v1/compare", response_model=CompareResponse, responses=ERRORS)
    async def compare(
        design: Annotated[UploadFile, File()],
        build: Annotated[UploadFile, File()],
        dpr_design: Annotated[float | None, Form()] = None,
        dpr_build: Annotated[float | None, Form()] = None,
    ) -> CompareResponse:
        """Pair the text lines of a design and a build screenshot and list the CSS fixes ranked
        by impact.
        """
        dd, bd = await design.read(), await build.read()

        def run() -> CompareResponse:
            e, s = eng(), st()
            a = service.detect(e, s, dd)
            b = service.detect(e, s, bd)
            return service.compare(e, s, a, b, dpr_design, dpr_build)

        resp: CompareResponse = await asyncio.get_running_loop().run_in_executor(pool, run)
        return localize_compare(resp)

    return app
