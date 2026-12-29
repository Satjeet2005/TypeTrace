"""Run store: uploads, analysis results and evidence files on disk (``output/`` may write).

Layout under ``root``: ``uploads/<upload_id>.<ext>`` and ``runs/<run_id>/response.json`` plus
``runs/<run_id>/region-NN/<evidence files>``. Ids are content hashes, so the same input maps to
the same ids (determinism).
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from typetrace.errors import TypeTraceError

_EXT = {b"\x89PNG\r\n\x1a\n": "png", b"\xff\xd8\xff": "jpg", b"RIFF": "webp"}
EVIDENCE_FILES = frozenset(
    {
        "original.png",
        "reconstruction.png",
        "overlay.png",
        "heatmap.png",
        "trace.jsonl",
    }
)
_ID = re.compile(r"^[0-9a-f]{8,40}$")


class StoreError(TypeTraceError):
    """Bad upload (type or size) or an unknown id / file."""


def sniff_image(data: bytes) -> str:
    """File extension (``png`` / ``jpg`` / ``webp``) from magic bytes; raises on anything else."""
    for magic, ext in _EXT.items():
        if data.startswith(magic) and (ext != "webp" or data[8:12] == b"WEBP"):
            return ext
    raise StoreError("unsupported image: expected PNG, JPEG or WebP")


class RunStore:
    """Files of one API instance."""

    def __init__(self, root: Path, max_upload_bytes: int = 10 * 1024 * 1024) -> None:
        self.root = root
        self.max_upload_bytes = max_upload_bytes

    def put_upload(self, data: bytes) -> str:
        """Store an uploaded image; returns its id (SHA-1 prefix of the bytes)."""
        if len(data) > self.max_upload_bytes:
            raise StoreError(f"image larger than {self.max_upload_bytes // (1024 * 1024)} MB")
        ext = sniff_image(data)
        uid = hashlib.sha1(data).hexdigest()[:16]
        path = self.root / "uploads" / f"{uid}.{ext}"
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_bytes(data)
        return uid

    def upload_path(self, upload_id: str) -> Path:
        """Path of a stored upload."""
        if not _ID.match(upload_id):
            raise StoreError("unknown upload id")
        hits = sorted((self.root / "uploads").glob(f"{upload_id}.*"))
        if not hits:
            raise StoreError("unknown upload id")
        return hits[0]

    @staticmethod
    def run_id(*parts: str) -> str:
        """Deterministic run id from the request parts."""
        return hashlib.sha1("\x1f".join(parts).encode()).hexdigest()[:16]

    def region_dir(self, run_id: str, index: int) -> Path:
        """Directory evidence of region ``index`` is written to."""
        return self.root / "runs" / run_id / f"region-{index:02d}"

    def write_text(self, run_id: str, name: str, text: str) -> None:
        """Write ``runs/<run_id>/<name>`` (name without directories)."""
        path = self.root / "runs" / run_id / Path(name).name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def read_text(self, run_id: str, name: str) -> str | None:
        """Read ``runs/<run_id>/<name>`` or ``None`` when it does not exist."""
        if not _ID.match(run_id):
            raise StoreError("unknown run id")
        path = self.root / "runs" / run_id / Path(name).name
        return path.read_text() if path.exists() else None

    def evidence_path(self, run_id: str, region: int, name: str) -> Path:
        """Evidence file path; only the known artefact names are served."""
        if not _ID.match(run_id) or name not in EVIDENCE_FILES:
            raise StoreError("unknown evidence file")
        path = self.region_dir(run_id, region) / name
        if not path.exists():
            raise StoreError("unknown evidence file")
        return path
