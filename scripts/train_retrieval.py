"""Train the retrieval LoRA adapter + projection head (M3 fallback, after the gate failed frozen).

Data: on-the-fly renders from OUR renderer (never Chromium ground truth, never the tune/test
vocabularies): random pseudo-text in random corpus instances with random size/DPR/weight/tracking/
hinting and the same degradations as Synth. Loss: CosFace (normalised softmax with margin) on
family labels. Run with the CUDA torch on the path:

  PYTHONPATH=data/cache/cuda-torch uv run --no-sync python scripts/train_retrieval.py --steps 4000
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import random
import subprocess
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import torch
from torch import nn
from torch.utils.data import DataLoader, Dataset
from transformers import AutoModel

from typetrace.config import default_config
from typetrace.errors import TypeTraceError
from typetrace.fonts import FontInfo
from typetrace.index.corpus import enumerate_instances, load_corpus_config
from typetrace.index.lora import add_lora, lora_state
from typetrace.index.provenance import corpus_sha256, sha256_file
from typetrace.index.samples import PATCH, normalise_line
from typetrace.models import RenderParams
from typetrace.render import render

ROOT = Path(__file__).resolve().parents[1]
log = logging.getLogger("train")

ONSETS = ["b", "c", "d", "f", "g", "h", "j", "k", "l", "m", "n", "p", "r", "s", "t", "v", "w",
          "y", "z", "br", "ch", "cl", "cr", "dr", "fl", "gr", "pl", "pr", "sh", "sk", "sp",
          "st", "str", "th", "tr", "qu", "wh", "x", ""]  # fmt: skip
VOWELS = ["a", "e", "i", "o", "u", "ai", "ea", "ee", "io", "oo", "ou", "ie", "y"]
CODAS = ["", "", "", "n", "r", "s", "t", "l", "m", "d", "ng", "st", "nd", "ck", "rt", "x", "z", "p"]
PUNCT = list(".,:;!?-&@#%()/+'\"")
LEN_BUCKETS = [(1, 3), (4, 6), (7, 15), (16, 40)]
LEN_P = [0.0, 0.25, 0.40, 0.35]


def pseudo_word(rng: random.Random) -> str:
    return "".join(
        rng.choice(ONSETS) + rng.choice(VOWELS) + rng.choice(CODAS)
        for _ in range(rng.choice([1, 1, 2, 2, 3]))
    )


def short_token(rng: random.Random) -> str:
    """1-3 character tokens: initialisms, case pairs, digit/letter mixes, symbols."""
    up, lo, dg = "ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz", "0123456789"
    sym = "+-=#@&%$*/<>()[]|~^!?:;,._"
    kind = rng.randrange(10)
    if kind == 0:
        return "".join(rng.choice(up) for _ in range(rng.randint(1, 3)))
    if kind == 1:
        return "".join(rng.choice(lo) for _ in range(rng.randint(1, 3)))
    if kind == 2:
        return rng.choice(up) + "".join(rng.choice(lo) for _ in range(rng.randint(0, 2)))
    if kind == 3:
        return rng.choice(lo) + rng.choice(dg)
    if kind == 4:
        return rng.choice(dg) + rng.choice(up + lo + sym)
    if kind == 5:
        return rng.choice(sym)
    if kind == 6:
        return rng.choice(sym) + "".join(rng.choice(dg + lo) for _ in range(rng.randint(1, 2)))
    if kind == 7:
        c = rng.choice("cosvwxzCOSVWXZ")  # case twins
        return c * rng.randint(1, 3)
    if kind == 8:
        return "".join(rng.choice(dg) for _ in range(rng.randint(1, 3))) + rng.choice("%+$")
    return rng.choice(up + lo + dg) + rng.choice(up + lo + dg)


def number_text(rng: random.Random) -> str:
    kind = rng.randrange(6)
    if kind == 0:
        return f"{rng.randint(0, 23):02d}:{rng.randint(0, 59):02d}"
    if kind == 1:
        return f"${rng.randint(0, 9999)}.{rng.randint(0, 99):02d}"
    if kind == 2:
        return f"{rng.randint(0, 100)}%"
    if kind == 3:
        return f"#{rng.randint(0, 999999)}"
    if kind == 4:
        return f"{rng.randint(1, 31)}/{rng.randint(1, 12)}/{rng.randint(2000, 2030)}"
    return "".join(rng.choice("0123456789,.$%") for _ in range(rng.randint(1, 12)))


def pseudo_text(rng: random.Random) -> str:
    r0 = rng.random()
    if r0 < 0.26:
        return short_token(rng)
    if r0 < 0.40:
        return number_text(rng)
    lo, hi = LEN_BUCKETS[rng.choices(range(4), LEN_P)[0]]
    target = max(lo, 4) if lo == 1 else lo
    target = rng.randint(target, hi)
    words: list[str] = []
    while len(" ".join(words)) < target:
        words.append(pseudo_word(rng))
    text = " ".join(words)[:target].strip() or pseudo_word(rng)
    r = rng.random()
    if r < 0.3:
        text = text.title()
    elif r < 0.45:
        text = text.upper()
    elif r < 0.6:
        text = text[:1].upper() + text[1:]
    if rng.random() < 0.15:
        text += rng.choice(PUNCT)
    return text[:40] or "a"


def blocklist(suites: tuple[str, ...] = ("synth-tune",)) -> frozenset[str]:
    """Lower-cased strings the training text must never equal: every Synth vocabulary item
    (both splits) and every text of the listed generated suites."""
    sys.path.insert(0, str(ROOT))
    import pandas as pd

    from bench.generators import vocab

    items: set[str] = set()
    for name in ("BUTTONS", "HEADINGS", "NAV", "WORDS", "SHORT"):
        items.update(str(x).lower() for x in getattr(vocab, name))
    for suite in suites:
        p = ROOT / "data" / "datasets" / suite / "labels.parquet"
        if p.exists():
            items.update(str(t).lower() for t in pd.read_parquet(p).text)
    return frozenset(items)


class RenderSet(Dataset[tuple[torch.Tensor, int, int]]):
    """Deterministic ``(image, valid_cols, family_label)`` triples, sample ``i`` from (seed, i)."""

    def __init__(self, length: int, seed: int) -> None:
        indexed, _ = load_corpus_config()
        items = enumerate_instances(ROOT / "data" / "fonts", indexed)
        self.length, self.seed = length, seed
        self.block = blocklist()
        self.cfg = default_config()
        fam_files: dict[str, dict[Path, FontInfo]] = {}
        for inst, info in items:  # one class per equivalence group (identical Latin outlines)
            fam_files.setdefault(inst.group, {})[inst.path] = info
        self.slugs = sorted(fam_files)
        self.fonts = [list(fam_files[s].values()) for s in self.slugs]

    def __len__(self) -> int:
        return self.length

    def __getitem__(self, i: int) -> tuple[torch.Tensor, int, int]:
        rng = random.Random(f"{self.seed}-{i}")
        while True:
            label = rng.randrange(len(self.slugs))
            info = rng.choice(self.fonts[label])
            text = pseudo_text(rng)
            if text.lower() in self.block or not info.covers(text):
                continue
            wa = info.axis("wght")
            weight = rng.uniform(max(wa.min, 100), min(wa.max, 900)) if wa else None
            css = rng.randint(11, 72)
            dpr = rng.choice([1, 2, 3])
            size_px = css * dpr
            if size_px * len(text) > 5000:
                size_px = max(24, 5000 // len(text))
            params = RenderParams(
                size_px=size_px,
                weight=weight,
                tracking_px=rng.uniform(-0.05, 0.10) * size_px,
                hinting="light" if rng.random() < 0.3 else "none",
                dpr=dpr,
            )
            try:
                cov = render(text, info, params, self.cfg).coverage
                if rng.random() < 0.3:
                    cov = degrade(cov, rng)
                ln = normalise_line(cov, self.cfg)
            except TypeTraceError:
                continue
            return torch.from_numpy(ln.image), ln.valid_cols, label


def degrade(cov: np.ndarray, rng: random.Random) -> np.ndarray:  # type: ignore[type-arg]
    g = np.clip((1.0 - cov) * 255.0, 0, 255).astype(np.uint8)
    if rng.random() < 0.5:
        _ok, buf = cv2.imencode(".jpg", g, [cv2.IMWRITE_JPEG_QUALITY, rng.randint(60, 95)])
        g = cv2.imdecode(buf, cv2.IMREAD_GRAYSCALE)
    else:
        f = rng.uniform(0.5, 0.9)
        h, w = g.shape
        g = cv2.resize(
            g, (max(8, round(w * f)), max(8, round(h * f))), interpolation=cv2.INTER_AREA
        )
    return (1.0 - g.astype(np.float32) / 255.0).astype(np.float32)


class Net(nn.Module):
    def __init__(self, n_classes: int, dim: int, r: int, alpha: float, mlp: bool) -> None:
        super().__init__()
        root = ROOT / default_config().index.model_dir
        self.backbone = AutoModel.from_pretrained(root, local_files_only=True)
        self.lora = add_lora(self.backbone, r, alpha, mlp)
        self.head = nn.Linear(768, dim)
        self.classes = nn.Parameter(torch.randn(n_classes, dim) * 0.05)
        self.register_buffer("mean", torch.tensor([0.485, 0.456, 0.406]).view(1, 3, 1, 1))
        self.register_buffer("std", torch.tensor([0.229, 0.224, 0.225]).view(1, 3, 1, 1))

    def embed(self, img: torch.Tensor, valid: torch.Tensor) -> torch.Tensor:
        x = (1.0 - img).unsqueeze(1).repeat(1, 3, 1, 1)
        x = (x - self.mean) / self.std
        hs = self.backbone(pixel_values=x).last_hidden_state
        rows, cols = x.shape[2] // PATCH, x.shape[3] // PATCH
        patches = hs[:, 1:].reshape(len(x), rows, cols, -1)
        mask = (torch.arange(cols, device=x.device)[None, :] < valid[:, None]).float()
        mean = (patches * mask[:, None, :, None]).sum(dim=(1, 2)) / (
            mask.sum(1, keepdim=True) * rows
        )
        feat = self.head(torch.cat([hs[:, 0], mean], dim=1).float())
        return nn.functional.normalize(feat, dim=1)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--steps", type=int, default=4000)
    ap.add_argument("--bs", type=int, default=48)
    ap.add_argument("--dim", type=int, default=256)
    ap.add_argument("--r", type=int, default=16)
    ap.add_argument("--mlp", action="store_true", help="also adapt the MLP fc1/fc2")
    ap.add_argument("--lr", type=float, default=3e-4)
    ap.add_argument("--workers", type=int, default=10)
    ap.add_argument("--seed", type=int, default=7001)
    ap.add_argument("--out", type=Path, default=ROOT / "data" / "models" / "retrieval-lora.pt")
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    torch.manual_seed(a.seed)
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    ds = RenderSet(a.steps * a.bs, a.seed)
    net = Net(len(ds.slugs), a.dim, a.r, float(a.r), a.mlp).to(dev)
    lora_params = [p for p in net.backbone.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(
        [
            {"params": lora_params, "lr": a.lr},
            {"params": [*net.head.parameters(), net.classes], "lr": a.lr * 3},
        ],
        weight_decay=0.01,
    )
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda s: min(1.0, (s + 1) / 200) * 0.5 * (1 + math.cos(math.pi * s / a.steps))
    )
    dl = DataLoader(ds, batch_size=a.bs, num_workers=a.workers, shuffle=False, drop_last=True)
    scale, margin = 30.0, 0.2
    t0, accs, losses = time.time(), [], []
    csv = open(a.out.with_suffix(".loss.csv"), "w")  # noqa: SIM115
    csv.write("step,loss,acc\n")
    net.train()
    for step, (img, valid, label) in enumerate(dl):
        img, valid, label = img.to(dev), valid.to(dev), label.to(dev)
        with torch.autocast(dev.type, dtype=torch.bfloat16, enabled=dev.type == "cuda"):
            z = net.embed(img, valid)
        cos = z @ nn.functional.normalize(net.classes, dim=1).t()
        onehot = nn.functional.one_hot(label, cos.shape[1]).float()
        loss = nn.functional.cross_entropy(scale * (cos - margin * onehot), label)
        opt.zero_grad(set_to_none=True)
        loss.backward()
        opt.step()
        sched.step()
        losses.append(loss.item())
        accs.append((cos.argmax(1) == label).float().mean().item())
        if (step + 1) % 50 == 0:
            log.info("step %d/%d loss %.3f acc %.3f  %.1f img/s", step + 1, a.steps,
                     np.mean(losses[-50:]), np.mean(accs[-50:]), (step + 1) * a.bs / (time.time() - t0))  # fmt: skip
        if (step + 1) % 50 == 0:
            csv.write(f"{step + 1},{np.mean(losses[-50:]):.4f},{np.mean(accs[-50:]):.4f}\n")
            csv.flush()
        if (step + 1) % 2000 == 0 and step + 1 < a.steps:
            save(a, net, a.out.with_name(f"{a.out.stem}-step{step + 1}.pt"))
        if step + 1 == a.steps:
            save(a, net, a.out)
    meta = {
        "adapter_file": a.out.name,
        "adapter_sha256": sha256_file(a.out),
        "training_config": {k: str(v) if isinstance(v, Path) else v for k, v in vars(a).items()},
        "seed": a.seed,
        "n_classes": len(ds.slugs),
        "git_commit": _git("rev-parse", "HEAD"),
        "git_dirty": bool(_git("status", "--porcelain")),
        "corpus_sha256": corpus_sha256(),
        "corpus_source_commit": _corpus_commit(),
        "blocklist_strings": len(ds.block),
        "wall_seconds": round(time.time() - t0),
        "gpu": torch.cuda.get_device_name(0) if dev.type == "cuda" else "cpu",
        "torch": torch.__version__,
        "loss_csv": a.out.with_suffix(".loss.csv").name,
    }
    a.out.with_suffix(".json").write_text(json.dumps(meta, indent=2) + "\n")
    log.info("saved %s and %s", a.out, a.out.with_suffix(".json"))


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def _corpus_commit() -> str:
    import tomllib

    return str(tomllib.loads((ROOT / "configs" / "corpus.toml").read_text())["source_commit"])


def save(a: argparse.Namespace, net: Net, path: Path) -> None:
    torch.save(
        {
            "r": a.r,
            "alpha": float(a.r),
            "dim": a.dim,
            "mlp": a.mlp,
            "classes": net.classes.detach().cpu(),
            "lora": lora_state(net.backbone, a.mlp),
            "head": {k: v.cpu() for k, v in net.head.state_dict().items()},
        },
        path,
    )


if __name__ == "__main__":
    main()
