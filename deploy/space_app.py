"""ASGI entry point of the demo image: the unchanged REST API plus the built UI on ``/``.

The API (``typetrace.api.app.create_app``) is not modified; this wrapper only mounts the static UI
build after the ``/v1`` routes, with a fallback to ``index.html`` for client-side routes.
"""

from __future__ import annotations

import os
from pathlib import Path

from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from typetrace.api.app import create_app

UI_DIR = Path(os.environ.get("TYPETRACE_UI_DIR", "/app/ui-dist"))

app = create_app()


class SpaFiles(StaticFiles):
    async def get_response(self, path: str, scope):  # type: ignore[no-untyped-def]
        try:
            return await super().get_response(path, scope)
        except Exception:
            return FileResponse(UI_DIR / "index.html")


if UI_DIR.is_dir():
    app.mount("/", SpaFiles(directory=UI_DIR, html=True), name="ui")
