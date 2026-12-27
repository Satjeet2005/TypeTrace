"""LoRA adapter + projection head for the frozen DINOv2 encoder (M3 fallback).

The adapter adds low-rank updates to the attention projections of DINOv2 and a linear head that
maps the 768-d CLS + mean-patch feature to a ``dim``-d embedding. At inference the updates are
merged into the base weights, so the model runs as a plain DINOv2 plus the head.
No third-party LoRA library is used (small, explicit, deterministic).
"""

from __future__ import annotations

from typing import Any

import torch
from torch import nn

TARGETS = ("q_proj", "k_proj", "v_proj", "o_proj")  # attention projections (transformers >= 5)


class LoRALinear(nn.Module):
    """``y = W x + b + (alpha / r) * B (A x)`` with the base ``W`` frozen."""

    def __init__(self, base: nn.Linear, r: int, alpha: float) -> None:
        super().__init__()
        self.base = base
        self.scale = alpha / r
        self.lora_a = nn.Parameter(torch.empty(r, base.in_features))
        self.lora_b = nn.Parameter(torch.zeros(base.out_features, r))
        nn.init.kaiming_uniform_(self.lora_a, a=5**0.5)
        for p in self.base.parameters():
            p.requires_grad = False

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        out: torch.Tensor = self.base(x)
        return out + (x @ self.lora_a.t() @ self.lora_b.t()) * self.scale

    def merged(self) -> nn.Linear:
        """A plain Linear with the update folded into the weight."""
        w = self.base.weight.data + (self.lora_b @ self.lora_a).data * self.scale
        lin = nn.Linear(
            self.base.in_features, self.base.out_features, bias=self.base.bias is not None
        )
        lin.weight.data.copy_(w)
        if self.base.bias is not None:
            lin.bias.data.copy_(self.base.bias.data)
        return lin


def _attn_linears(model: Any, mlp: bool = False) -> list[tuple[Any, str]]:
    out: list[tuple[Any, str]] = []
    for layer in model.encoder.layer:
        out += [(layer.attention, n) for n in TARGETS]
        if mlp:
            out += [(layer.mlp, "fc1"), (layer.mlp, "fc2")]
    return out


def add_lora(model: Any, r: int = 16, alpha: float = 16.0, mlp: bool = False) -> list[nn.Parameter]:
    """Freeze ``model`` (HF Dinov2Model) and wrap its attention linears; returns LoRA params."""
    for p in model.parameters():
        p.requires_grad = False
    params: list[nn.Parameter] = []
    for parent, name in _attn_linears(model, mlp):
        wrapped = LoRALinear(getattr(parent, name), r, alpha)
        setattr(parent, name, wrapped)
        params += [wrapped.lora_a, wrapped.lora_b]
    return params


def merge_lora(model: Any, mlp: bool = False) -> None:
    """Replace every :class:`LoRALinear` by its merged plain Linear (in place)."""
    for parent, name in _attn_linears(model, mlp):
        mod = getattr(parent, name)
        if isinstance(mod, LoRALinear):
            setattr(parent, name, mod.merged())


def lora_state(model: Any, mlp: bool = False) -> dict[str, torch.Tensor]:
    """Only the LoRA tensors, keyed by position."""
    out: dict[str, torch.Tensor] = {}
    for i, (parent, name) in enumerate(_attn_linears(model, mlp)):
        mod = getattr(parent, name)
        out[f"{i}.a"], out[f"{i}.b"] = mod.lora_a.detach().cpu(), mod.lora_b.detach().cpu()
    return out


def load_lora_state(
    model: Any, state: dict[str, torch.Tensor], r: int, alpha: float, mlp: bool = False
) -> None:
    """Wrap ``model`` with LoRA of rank ``r`` and load ``state``."""
    add_lora(model, r, alpha, mlp)
    for i, (parent, name) in enumerate(_attn_linears(model, mlp)):
        mod = getattr(parent, name)
        mod.lora_a.data.copy_(state[f"{i}.a"])
        mod.lora_b.data.copy_(state[f"{i}.b"])
