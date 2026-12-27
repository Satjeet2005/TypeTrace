"""Frozen DINOv2 ViT-S/14 line embeddings (CLS + masked mean patch token, L2-normalised)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from typetrace.config import Config, default_config
from typetrace.errors import ModelError
from typetrace.index.samples import PATCH, NormalisedLine

Vec = NDArray[np.float32]

_MEAN = np.array([0.485, 0.456, 0.406], np.float32)
_STD = np.array([0.229, 0.224, 0.225], np.float32)
EMBED_DIM = 768


class DinoEmbedder:
    """Wraps the local DINOv2-small weights (loaded with ``local_files_only``, no network)."""

    def __init__(
        self,
        config: Config | None = None,
        model_dir: Path | None = None,
        adapter: Path | None = None,
        use_adapter: bool | None = None,
        device: str = "cpu",
    ) -> None:
        import torch
        from transformers import AutoModel

        from typetrace.index.lora import load_lora_state, merge_lora
        from typetrace.index.provenance import verify_adapter

        self._cfg = config or default_config()
        root = Path(__file__).resolve().parents[2]
        path = model_dir or root / self._cfg.index.model_dir
        if not (path / "config.json").exists():
            raise ModelError(f"DINOv2 weights not found at {path}; run scripts/fetch_models.py")
        try:
            self._model: Any = AutoModel.from_pretrained(path, local_files_only=True).eval()
        except OSError as exc:
            raise ModelError(f"cannot load DINOv2 from {path}: {exc}") from exc
        self._torch = torch
        self._device = torch.device(device)
        self._head: Any = None
        self.dim = EMBED_DIM
        self.adapter_sha256 = ""
        root_adapter = self._cfg.index.adapter
        want = use_adapter if use_adapter is not None else bool(root_adapter)
        apath = adapter or (root / root_adapter if root_adapter else None)
        if want and apath is not None:
            if not apath.exists():
                raise ModelError(f"retrieval adapter not found at {apath}")
            self.adapter_meta = verify_adapter(apath)
            self.adapter_sha256 = str(self.adapter_meta["adapter_sha256"])
            blob = torch.load(apath, map_location="cpu", weights_only=True)
            mlp = bool(blob.get("mlp", False))
            load_lora_state(self._model, blob["lora"], int(blob["r"]), float(blob["alpha"]), mlp)
            merge_lora(self._model, mlp)
            self._head = torch.nn.Linear(EMBED_DIM, int(blob["dim"]))
            self._head.load_state_dict(blob["head"])
            self._head.eval()
            self.dim = int(blob["dim"])
            self._head.to(self._device)
        self._model.to(self._device)

    def embed(self, lines: list[NormalisedLine]) -> Vec:
        """``(N, 768) float32`` unit vectors, one per line; deterministic and batch-independent."""
        if not lines:
            return np.zeros((0, self.dim), np.float32)
        torch = self._torch
        bs = self._cfg.index.batch_size
        out: list[Vec] = []
        for start in range(0, len(lines), bs):
            chunk = lines[start : start + bs]
            x = np.stack([1.0 - ln.image for ln in chunk])  # dark ink on white
            x = (x[..., None] - _MEAN) / _STD  # (B, H, W, 3)
            t = torch.from_numpy(np.ascontiguousarray(x.transpose(0, 3, 1, 2))).to(self._device)
            with torch.inference_mode():
                hs = self._model(pixel_values=t).last_hidden_state  # (B, 1+N, 384)
            rows = t.shape[2] // PATCH
            cols = t.shape[3] // PATCH
            cls = hs[:, 0]
            patches = hs[:, 1:].reshape(len(chunk), rows, cols, -1)
            mask = torch.zeros(len(chunk), 1, cols, 1, device=self._device)
            for i, ln in enumerate(chunk):
                mask[i, :, : ln.valid_cols] = 1.0
            mean = (patches * mask).sum(dim=(1, 2)) / (mask.sum(dim=(1, 2)) * rows)
            feat = torch.cat([cls, mean], dim=1)
            if self._head is not None:
                feat = self._head(feat)
            feat = feat / feat.norm(dim=1, keepdim=True).clamp_min(1e-12)
            out.append(feat.detach().cpu().numpy().astype(np.float32))
        return np.concatenate(out)
