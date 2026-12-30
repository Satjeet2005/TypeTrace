"""Hugging Face Space entry point (Gradio SDK runtime, no Gradio UI): REST API plus built UI.

Runs ``python app.py``. The app is built under ``__main__`` only: it wraps the unchanged
``typetrace.api.app.create_app`` with an engine loaded at start (the port opens once the index
is ready), mounts the static UI build at ``/`` and serves on 0.0.0.0:7860. Public-demo guards,
all outside the engine:

* uploads and request bodies capped at 5 MB, images at 4096 px per side and 16 megapixels;
* a per-IP sliding-window rate limit (heavy endpoints stricter);
* URL / network-context mode is not available (no route; ``/v1/context*`` is blocked too);
* uploads and results live in a temp directory and are deleted after 20 minutes.
"""

from __future__ import annotations

import io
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
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

from fastapi.responses import FileResponse, JSONResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from PIL import Image  # noqa: E402

from typetrace.api.app import create_app  # noqa: E402
from typetrace.output.store import RunStore, StoreError  # noqa: E402
from typetrace.pipeline import Engine  # noqa: E402

try:  # ZeroGPU hardware refuses to start an app that has no GPU function
    import spaces

    @spaces.GPU  # type: ignore[misc]
    def _zerogpu_marker() -> int:
        """Never called: the engine runs on CPU. Only satisfies ZeroGPU's startup check."""
        return 0

except ImportError:  # plain CPU hardware or a local run
    pass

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
    api = create_app(engine=Engine(), store=store)
    if UI_DIR.is_dir():
        api.mount("/", SpaFiles(directory=UI_DIR, html=True), name="ui")
    return Guard(api)


if __name__ == "__main__":
    # built only in the main process: the engine's worker processes (spawn) re-import this file as
    # ``__mp_main__`` and must not build a second engine
    import uvicorn

    uvicorn.run(build(), host="0.0.0.0", port=int(os.environ.get("PORT", "7860")), log_level="info")
