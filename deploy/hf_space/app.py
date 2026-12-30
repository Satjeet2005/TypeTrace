"""Hugging Face Space entry point (ZeroGPU hardware, Gradio runtime): REST API plus built UI.

Runs ``python app.py``. The TypeTrace FastAPI app (unchanged ``typetrace.api.app.create_app``) is the
public application: it serves the API under ``/v1`` and the React UI at ``/``. A small Gradio Blocks app
is mounted at ``/gradio`` so that ZeroGPU's hooks (they live in the Gradio runtime) start and detect the
GPU functions.

GPU work: only the two neural steps run in ``@spaces.GPU`` functions (DINOv2 + LoRA line embedding and
glyph-CNN scoring; models are moved to CUDA inside the function). OCR, rendering, fitting and the verdict
stay on CPU. If a GPU slot cannot be had (quota, error) the same models run on CPU in-process and the
response is marked ``X-TypeTrace-Compute: cpu-fallback``; a request never fails because of ZeroGPU.
Compute modes: ``gpu``, ``cpu-fallback`` (GPU tried and failed), ``cpu`` (no GPU runtime, e.g. local).

Public-demo guards, all outside the engine:

* uploads and request bodies capped at 5 MB, images at 4096 px per side and 16 megapixels
  (validated before any GPU function is entered);
* a per-IP sliding-window rate limit (heavy endpoints stricter);
* URL / network-context mode is not available (no route; ``/v1/context*`` is blocked too);
* uploads and results live in a temp directory and are deleted after 20 minutes.
"""

from __future__ import annotations

import io
import logging
import os
import shutil
import sys
import tempfile
import threading
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)  # the engine resolves data/... and configs/... relative to the repository root
sys.path.insert(0, str(ROOT))
os.environ.setdefault("OMP_NUM_THREADS", "2")
os.environ.setdefault("GRADIO_SSR_MODE", "False")  # the SSR Node server would take port 7860
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

try:  # ZeroGPU hooks must be installed before torch is imported (workers skip it)
    if __name__ != "__mp_main__":
        import spaces
    else:
        spaces = None
except ImportError:  # local run without the Spaces runtime
    spaces = None
try:
    if __name__ != "__mp_main__":
        import gradio as gr
    else:
        gr = None
except ImportError:  # local run: no Gradio, the API and UI are served directly
    gr = None

import numpy as np  # noqa: E402
from fastapi.responses import FileResponse, JSONResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from PIL import Image  # noqa: E402

import typetrace.index.glyph as glyph_mod  # noqa: E402
from typetrace.api.app import create_app  # noqa: E402
from typetrace.output.store import RunStore, StoreError  # noqa: E402
from typetrace.pipeline import Engine  # noqa: E402

log = logging.getLogger("typetrace.space")

GPU = spaces.GPU if spaces is not None else (lambda duration=60: lambda fn: fn)
_ENGINE: Engine | None = None
_ORIG_EMBED_GLYPHS = glyph_mod.embed_glyphs


class ComputeStats:
    """Which device the neural steps ran on (``/v1/demo/compute``, ``X-TypeTrace-Compute`` header)."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.counts = {"gpu": 0, "cpu-fallback": 0, "cpu": 0}
        self.last = "none"
        self.last_error = ""

    def mark(self, mode: str, error: str = "") -> None:
        with self.lock:
            self.counts[mode] += 1
            self.last = mode
            if error:
                self.last_error = error[:300]


STATS = ComputeStats()


def peak_memory_mb() -> dict[str, float]:
    """Peak resident memory of this process and of its (finished) children, in MB."""
    import resource

    own = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    kids = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1024
    return {"peak_rss_mb": round(own), "children_peak_rss_mb": round(kids)}


def _device() -> str:
    import torch

    return "cuda" if torch.cuda.is_available() else "cpu"


def _embed_core(lines: list[Any]) -> tuple[Any, str]:
    """DINOv2 + LoRA embedding of normalised text lines; the models move to CUDA only in here."""
    import torch

    assert _ENGINE is not None
    emb = _ENGINE.embedder
    dev = _device()
    emb._model.to(dev)
    if emb._head is not None:
        emb._head.to(dev)
    emb._device = torch.device(dev)
    try:
        return type(emb).embed(emb, lines), dev
    finally:  # in a ZeroGPU worker this is a throw-away fork; in-process runs must restore the CPU state
        emb._model.to("cpu")
        if emb._head is not None:
            emb._head.to("cpu")
        emb._device = torch.device("cpu")


gpu_embed = GPU(duration=30)(_embed_core)


@GPU(duration=30)  # type: ignore[untyped-decorator]
def gpu_glyph(glyphs: Any) -> tuple[Any, str]:
    """Glyph-CNN embeddings and design log-probabilities of normalised glyph crops."""
    assert _ENGINE is not None and _ENGINE.glyph is not None
    model = _ENGINE.glyph.model
    dev = _device()
    model.to(dev)
    try:
        return _ORIG_EMBED_GLYPHS(model, glyphs, device=dev), dev
    finally:
        model.to("cpu")


def _run(gpu_fn: Any, cpu_fn: Any, arg: Any) -> Any:
    """GPU function first; any failure (quota, allocation, worker error) falls back to CPU."""
    try:
        out, dev = gpu_fn(arg)
        STATS.mark("gpu" if dev == "cuda" else "cpu")
        return out
    except Exception as exc:
        log.warning("GPU step failed (%s: %s); running on CPU", type(exc).__name__, exc)
        STATS.mark("cpu-fallback", f"{type(exc).__name__}: {exc}")
        return cpu_fn(arg)


def install_gpu_steps(engine: Engine) -> None:
    """Route the engine's embedding and glyph scoring through the GPU functions (no engine edits)."""
    global _ENGINE
    _ENGINE = engine
    cpu_embed = engine.embedder.embed
    engine.embedder.embed = lambda lines: _run(gpu_embed, cpu_embed, lines)  # type: ignore[method-assign]
    if engine.glyph is not None:
        glyph_model = engine.glyph.model

        def hybrid(model: Any, glyphs: Any, device: Any = None, bs: int = 512) -> Any:
            if model is not glyph_model or device is not None:
                return _ORIG_EMBED_GLYPHS(model, glyphs, device, bs)
            return _run(gpu_glyph, lambda g: _ORIG_EMBED_GLYPHS(model, g, None, bs), glyphs)

        glyph_mod.embed_glyphs = hybrid  # type: ignore[assignment]


@GPU(duration=30)  # type: ignore[untyped-decorator]
def gpu_selftest() -> dict[str, Any]:
    """Embed one synthetic line on the GPU and report the device (Gradio endpoint, also the probe)."""
    from typetrace.config import default_config
    from typetrace.index.samples import normalise_line

    assert _ENGINE is not None
    cov = np.zeros((40, 240), np.float32)
    cov[10:30, 20:200] = 1.0
    vec, dev = _embed_core([normalise_line(cov, default_config())])
    return {"device": dev, "dim": int(vec.shape[1]), "norm": float(np.linalg.norm(vec[0]))}


MAX_BODY = 5 * 1024 * 1024
MAX_SIDE = 4096
MAX_PIXELS = 16_000_000
KEEP_SECONDS = 20 * 60
HEAVY = ("/v1/detect", "/v1/analyze", "/v1/compare")
LIMITS = {"heavy": (10, 60.0), "light": (240, 60.0)}  # (requests, seconds) per IP
UI_DIR = ROOT / "ui-dist"


class LimitedStore(RunStore):
    """Run store that also refuses oversized images (dimensions are read from the header only)."""

    def put_upload(self, data: bytes) -> str:
        try:
            with Image.open(io.BytesIO(data)) as im:
                w, h = im.size
        except Exception as exc:
            raise StoreError("not a readable image") from exc
        if max(w, h) > MAX_SIDE or w * h > MAX_PIXELS:
            raise StoreError(
                f"image too large ({w}x{h}); the demo accepts up to {MAX_SIDE}px per side"
            )
        return super().put_upload(data)


class Guard:
    """ASGI middleware: body cap, per-IP rate limit, blocked network-context routes."""

    def __init__(self, app: Any) -> None:
        self.app = app
        self.hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)
        self.lock = threading.Lock()

    def _limited(self, ip: str, kind: str) -> float:
        n, window = LIMITS[kind]
        now = time.monotonic()
        with self.lock:
            q = self.hits[(ip, kind)]
            while q and now - q[0] > window:
                q.popleft()
            if len(q) >= n:
                return window - (now - q[0])
            q.append(now)
            if len(self.hits) > 20000:  # bound memory
                self.hits.clear()
        return 0.0

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path: str = scope["path"]
        headers = {k.decode().lower(): v.decode() for k, v in scope["headers"]}
        ip = headers.get("x-forwarded-for", "").split(",")[0].strip() or (
            scope["client"][0] if scope.get("client") else "?"
        )

        async def reject(
            status: int, message: str, extra: list[tuple[bytes, bytes]] | None = None
        ) -> None:
            resp = JSONResponse(
                {"code": "demo_limit", "message": message}, status_code=status, headers=None
            )
            resp.raw_headers.extend(extra or [])
            await resp(scope, receive, send)

        if path == "/v1/demo/compute":
            with STATS.lock:
                body = {
                    "counts": dict(STATS.counts),
                    "last": STATS.last,
                    "last_error": STATS.last_error,
                    **peak_memory_mb(),
                }
            await JSONResponse(body)(scope, receive, send)
            return
        if path.startswith(HEAVY):  # tell the client which device the neural steps used
            inner = send

            async def tagged(message: dict[str, Any]) -> None:
                if message["type"] == "http.response.start":
                    message.setdefault("headers", []).append(
                        (b"x-typetrace-compute", STATS.last.encode())
                    )
                await inner(message)

            send = tagged
        if path.startswith("/gradio") and scope["method"] == "POST":
            wait = self._limited(ip, "heavy")
            if wait > 0:
                await reject(429, "rate limit reached, try again shortly")
                return
        if path.startswith("/v1/context") or path.startswith("/v1/fetch"):
            await reject(404, "URL mode is disabled on the public demo")
            return
        if path.startswith("/v1/"):
            kind = "heavy" if scope["method"] == "POST" and path.startswith(HEAVY) else "light"
            wait = self._limited(ip, kind)
            if wait > 0:
                await reject(
                    429,
                    "rate limit reached, try again shortly",
                    [(b"retry-after", str(int(wait) + 1).encode())],
                )
                return
            declared = headers.get("content-length")
            if scope["method"] in ("POST", "PUT") and declared and int(declared) > MAX_BODY:
                await reject(413, f"request larger than {MAX_BODY // (1024 * 1024)} MB")
                return
            if scope["method"] in ("POST", "PUT") and not declared:
                seen = 0
                chunks: list[dict[str, Any]] = []
                while True:
                    msg = await receive()
                    chunks.append(msg)
                    seen += len(msg.get("body", b""))
                    if seen > MAX_BODY:
                        await reject(413, f"request larger than {MAX_BODY // (1024 * 1024)} MB")
                        return
                    if not msg.get("more_body"):
                        break
                it = iter(chunks)

                async def replay() -> dict[str, Any]:
                    return next(it, {"type": "http.request", "body": b"", "more_body": False})

                await self.app(scope, replay, send)
                return
        await self.app(scope, receive, send)


def janitor(root: Path) -> None:
    while True:
        time.sleep(60)
        cutoff = time.time() - KEEP_SECONDS
        for sub in ("uploads", "runs"):
            d = root / sub
            if not d.is_dir():
                continue
            for p in d.iterdir():
                try:
                    if p.stat().st_mtime < cutoff:
                        shutil.rmtree(p) if p.is_dir() else p.unlink()
                except OSError:
                    pass


class SpaFiles(StaticFiles):
    async def get_response(self, path: str, scope: Any) -> Any:
        try:
            return await super().get_response(path, scope)
        except Exception:
            return FileResponse(UI_DIR / "index.html")


def build() -> Guard:
    tmp = Path(tempfile.mkdtemp(prefix="typetrace-"))
    store = LimitedStore(tmp, MAX_BODY)
    threading.Thread(target=janitor, args=(tmp,), daemon=True).start()
    engine = Engine()
    install_gpu_steps(engine)
    api = create_app(engine=engine, store=store)
    if gr is not None:  # the Gradio runtime hosts ZeroGPU's hooks; mounting installs them
        with gr.Blocks(title="TypeTrace engine") as blocks:
            gr.Markdown(
                "TypeTrace runs at [/](/). This page is the GPU self-test of the Space: it embeds one "
                "synthetic line with DINOv2 on the GPU and reports the device."
            )
            out = gr.JSON(label="result")
            gr.Button("GPU self-test").click(gpu_selftest, None, out, api_name="gpu_selftest")
        api = gr.mount_gradio_app(api, blocks, path="/gradio", ssr_mode=False)
    if UI_DIR.is_dir():
        api.mount("/", SpaFiles(directory=UI_DIR, html=True), name="ui")
    return Guard(api)


if __name__ == "__main__":
    # built only in the main process: the engine's worker processes (spawn) re-import this file as
    # ``__mp_main__`` and must not build a second engine
    import uvicorn

    uvicorn.run(build(), host="0.0.0.0", port=int(os.environ.get("PORT", "7860")), log_level="info")
