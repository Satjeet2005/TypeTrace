"""Glyph channel: a small CNN that scores each OCR character box against every design.

Two parts, both frozen at query time:

* :func:`build_glyph_net`: a 3.7M-parameter residual CNN on 48 x 48 glyph images. It returns an
  L2-normalised 128-d embedding and a cosine-softmax head over the index's equivalence groups.
* :class:`GlyphScorer`: per-character prototypes (one embedding per index instance and character,
  built by ``typetrace index build-glyph``) plus the network. For a line it returns, per design
  (equivalence group), the summed per-glyph log-probability
  ``sum_g [log_softmax(maxcos(g, char prototypes) / tau) + head_weight * head_logprob(g)]``.

``torch`` is imported lazily; nothing here touches the network or writes files.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from typetrace.errors import IndexError_
from typetrace.index.glyph_render import CHAR_IDX, SIDE

F32 = NDArray[np.float32]
U8 = NDArray[np.uint8]
EMB_DIM = 128


def build_glyph_net(n_groups: int, n_inst: int, emb_dim: int = EMB_DIM) -> Any:
    """The glyph encoder with a group head and an instance head (``torch.nn.Module``).

    ``forward(x, yg=None, yi=None)`` takes ``(B, 1, 48, 48) float32`` in [0, 1] and returns
    ``(embedding (B, emb_dim), group logits (B, n_groups), instance logits (B, n_inst))``; the
    labels, when given, add the angular margin used in training.
    """
    import torch
    import torch.nn as nn
    import torch.nn.functional as fn

    class Block(nn.Module):
        def __init__(self, cin: int, cout: int, stride: int) -> None:
            super().__init__()
            self.c1 = nn.Conv2d(cin, cout, 3, stride, 1, bias=False)
            self.b1 = nn.BatchNorm2d(cout)
            self.c2 = nn.Conv2d(cout, cout, 3, 1, 1, bias=False)
            self.b2 = nn.BatchNorm2d(cout)
            self.sc = (
                nn.Sequential(nn.Conv2d(cin, cout, 1, stride, bias=False), nn.BatchNorm2d(cout))
                if (stride != 1 or cin != cout)
                else nn.Identity()
            )

        def forward(self, x: Any) -> Any:
            y = fn.relu(self.b1(self.c1(x)))
            y = self.b2(self.c2(y))
            return fn.relu(y + self.sc(x))

    class CosHead(nn.Module):
        def __init__(self, d: int, n: int, s: float = 24.0, m: float = 0.15) -> None:
            super().__init__()
            self.w = nn.Parameter(torch.randn(n, d) * 0.01)
            self.s, self.m = s, m

        def forward(self, e: Any, y: Any = None) -> Any:
            cos = fn.linear(e, fn.normalize(self.w, dim=1))
            if y is not None:
                cos = cos - self.m * fn.one_hot(y, cos.shape[1]).to(cos.dtype)
            return self.s * cos

    class GlyphNet(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.stem = nn.Sequential(
                nn.Conv2d(1, 32, 3, 1, 1, bias=False), nn.BatchNorm2d(32), nn.ReLU()
            )
            chans = [
                (32, 48, 2), (48, 48, 1), (48, 96, 2), (96, 96, 1),
                (96, 160, 2), (160, 160, 1), (160, 256, 1), (256, 256, 1),
            ]  # fmt: skip
            self.body = nn.Sequential(*[Block(a, b, s) for a, b, s in chans])
            self.fc = nn.Linear(256, emb_dim)
            self.bn = nn.BatchNorm1d(emb_dim)
            self.group_head = CosHead(emb_dim, n_groups)
            self.inst_head = CosHead(emb_dim, n_inst)

        def embed(self, x: Any) -> Any:
            h = self.body(self.stem(x)).mean(dim=(2, 3))
            return fn.normalize(self.bn(self.fc(h)), dim=1)

        def forward(self, x: Any, yg: Any = None, yi: Any = None) -> Any:
            e = self.embed(x)
            return e, self.group_head(e, yg), self.inst_head(e, yi)

    return GlyphNet()


def to_tensor(batch_u8: U8) -> Any:
    """``(B, 48, 48) uint8`` -> ``(B, 1, 48, 48) float32`` in [0, 1]."""
    import torch

    return torch.from_numpy(np.ascontiguousarray(batch_u8)).float().div_(255.0).unsqueeze(1)


def embed_glyphs(model: Any, glyphs: U8, device: Any = None, bs: int = 512) -> tuple[F32, F32]:
    """Embeddings ``(N, 128)`` and group log-probabilities ``(N, G)`` of normalised glyphs."""
    import torch

    es: list[F32] = []
    ls: list[F32] = []
    with torch.no_grad():
        for k in range(0, len(glyphs), bs):
            x = to_tensor(glyphs[k : k + bs])
            if device is not None:
                x = x.to(device)
            e, gz, _ = model(x)
            es.append(e.float().cpu().numpy())
            ls.append(torch.log_softmax(gz.float(), 1).cpu().numpy())
    if not es:
        return np.zeros((0, EMB_DIM), np.float32), np.zeros((0, 0), np.float32)
    return np.concatenate(es), np.concatenate(ls)


def log_softmax(x: NDArray[np.floating[Any]]) -> NDArray[np.floating[Any]]:
    """Numerically stable log-softmax over the last axis."""
    m = x.max(axis=-1, keepdims=True)
    return x - m - np.log(np.exp(x - m).sum(axis=-1, keepdims=True))


@dataclass(frozen=True)
class GlyphScores:
    """Glyph evidence for one line (``G`` = number of designs, ``n`` = glyphs scored).

    ``lp`` is the summed per-glyph log-probability per design ``(G,)``; ``per_glyph`` the same
    per glyph ``(n, G)``; ``chars`` the OCR character of each glyph ('' if unknown).
    """

    lp: F32
    per_glyph: F32
    chars: tuple[str, ...]

    @property
    def penalty(self) -> F32:
        """``max(lp) - lp`` per design, >= 0 and 0 for the glyph model's best design."""
        return np.asarray(self.lp.max() - self.lp, dtype=np.float32)


class GlyphScorer:
    """Frozen glyph network plus the character prototypes of an index.

    ``groups`` are the design (equivalence group) ids, sorted, matching the network's head.
    """

    def __init__(
        self, model_path: Path, protos_path: Path, groups: list[str], tau: float, head_weight: float
    ) -> None:
        import torch

        for p in (model_path, protos_path):
            if not p.exists():
                raise IndexError_(
                    f"glyph file {p} missing: train with scripts/train_glyph.py and run "
                    "`typetrace index build-glyph`"
                )
        ck = torch.load(model_path, map_location="cpu", weights_only=False)
        if list(ck["groups"]) != list(groups):
            raise IndexError_("glyph model was trained for a different set of designs; retrain it")
        self.model = build_glyph_net(ck["n_groups"], ck["n_inst"])
        self.model.load_state_dict(ck["state"])
        self.model.eval()
        torch.set_grad_enabled(False)
        z = np.load(protos_path)
        if list(z["groups"]) != list(groups):
            raise IndexError_("glyph prototypes were built for a different index; rebuild them")
        self.groups = list(groups)
        self.tau, self.head_weight = float(tau), float(head_weight)
        emb = z["emb"].astype(np.float32)
        pairs = z["pairs"]  # (P, 3): instance idx, char idx, design idx
        self._by_char: dict[int, tuple[F32, NDArray[np.int32]]] = {}
        for ci in range(int(pairs[:, 1].max()) + 1):
            m = pairs[:, 1] == ci
            self._by_char[ci] = (emb[m], pairs[m, 2].astype(np.int32))
        self._all = (emb, pairs[:, 2].astype(np.int32))

    def _sims(self, e: F32, ch: str) -> F32:
        """``(G,)`` max cosine of the embedding to the prototypes of ``ch`` per design."""
        ci = CHAR_IDX.get(ch)
        pe, pg = self._by_char[ci] if ci is not None and ci in self._by_char else self._all
        s = pe @ e
        out = np.full(len(self.groups), -np.inf, np.float32)
        np.maximum.at(out, pg, s)
        fin = np.isfinite(out)
        out[~fin] = s.min() if s.size else 0.0
        return out

    def score(self, glyphs: U8, chars: list[str]) -> GlyphScores | None:
        """Score normalised glyph crops ``(n, 48, 48)`` with their OCR characters, or ``None``."""
        if len(glyphs) == 0:
            return None
        assert glyphs.shape[1:] == (SIDE, SIDE)
        emb, head = embed_glyphs(self.model, glyphs)
        sims = np.stack([self._sims(emb[i], chars[i]) for i in range(len(emb))])
        per = log_softmax(sims / self.tau).astype(np.float32) + self.head_weight * head
        return GlyphScores(per.sum(0).astype(np.float32), per, tuple(chars))
