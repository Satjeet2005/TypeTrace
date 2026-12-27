"""Adapter provenance: a ``.json`` next to each adapter ties it to its corpus and file hash."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from typetrace.errors import IndexError_
from typetrace.index.corpus import CORPUS_CONFIG_PATH


def sha256_file(path: Path) -> str:
    """SHA-256 hex digest of a file."""
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def corpus_sha256() -> str:
    """Hash of ``configs/corpus.toml`` (pins the pinned google/fonts commit and family lists)."""
    return sha256_file(CORPUS_CONFIG_PATH)


def meta_path(adapter: Path) -> Path:
    return adapter.with_suffix(".json")


def verify_adapter(adapter: Path) -> dict[str, Any]:
    """Return the adapter metadata, or raise :class:`IndexError_` if it is missing or stale.

    Checks: the metadata file exists, the adapter bytes match the recorded SHA-256, and the
    recorded corpus hash equals the current ``configs/corpus.toml``.
    """
    mp = meta_path(adapter)
    if not mp.is_file():
        raise IndexError_(f"adapter {adapter.name} has no provenance file {mp.name}")
    meta: dict[str, Any] = json.loads(mp.read_text())
    if meta.get("adapter_sha256") != sha256_file(adapter):
        raise IndexError_(f"adapter {adapter.name} does not match its recorded SHA-256")
    if meta.get("corpus_sha256") != corpus_sha256():
        raise IndexError_(
            f"adapter {adapter.name} was trained for another corpus "
            f"(recorded {str(meta.get('corpus_sha256'))[:12]}, current {corpus_sha256()[:12]})"
        )
    return meta
