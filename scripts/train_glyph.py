"""Train the glyph encoder on on-the-fly FreeType renders of the indexed instances (M7.1).

Run on the GPU:  scripts/run_gpu.sh scripts/train_glyph.py --minutes 28 --out data/models/glyph-v1.pt

Trains only on indexed families (the 30 held-out families are never seen) and never reads any
benchmark image. Loss = group cross-entropy + 0.5 * instance cross-entropy, AdamW, bf16 autocast,
cosine schedule over a wall-clock budget. Writes the checkpoint, a CSV log and a JSON summary.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from typetrace.index.glyph import build_glyph_net, to_tensor  # noqa: E402
from typetrace.index.glyph_render import (  # noqa: E402
    CHARSET,
    GlyphInstance,
    GlyphRaster,
    augment,
    load_glyph_instances,
    normalize_glyph,
    sample_render,
)
from typetrace.index.store import FontIndex  # noqa: E402


def make_dataset(insts: list[GlyphInstance], n_groups: int, batch_renders: int, seed: int) -> Any:
    import torch

    by_group: list[list[GlyphInstance]] = [[] for _ in range(n_groups)]
    for it in insts:
        by_group[it.gidx].append(it)

    class GlyphStream(torch.utils.data.IterableDataset):
        def __iter__(self) -> Any:
            info = torch.utils.data.get_worker_info()
            rng = np.random.default_rng([seed, info.id if info is not None else 0])
            gr = GlyphRaster()
            while True:
                xs: list[Any] = []
                yg: list[int] = []
                yi: list[int] = []
                while len(xs) < 2 * batch_renders:
                    grp = by_group[int(rng.integers(n_groups))]
                    inst = grp[int(rng.integers(len(grp)))]
                    if not inst.chars:
                        continue
                    ch = CHARSET[inst.chars[int(rng.integers(len(inst.chars)))]]
                    size = float(np.exp(rng.uniform(np.log(6.0), np.log(110.0))))
                    hinting = "none" if rng.random() < 0.7 else "light"
                    dpr = float(rng.choice([1.0, 2.0, 3.0]))
                    wght = None
                    if inst.weight is not None:
                        lo, hi = next(
                            ((a[1], a[3]) for a in inst.axes if a[0] == "wght"),
                            (inst.weight, inst.weight),
                        )
                        wght = float(np.clip(inst.weight + rng.uniform(-20, 20), lo, hi))
                    emb = rng.uniform(0, 0.03) * size if rng.random() < 0.2 else 0.0
                    try:
                        cov = gr.render(inst, ch, size, hinting=hinting, fx=rng.random(),
                                        fy=rng.random(), wght=wght, dpr=dpr, embolden_px=emb)  # fmt: skip
                    except Exception:  # freetype raises assorted types
                        continue
                    if cov.size == 0:
                        continue
                    for _ in range(2):  # two independent degradations per raster
                        g = normalize_glyph(augment(cov, rng))
                        if g is not None:
                            xs.append(g)
                            yg.append(inst.gidx)
                            yi.append(inst.idx)
                yield (
                    torch.from_numpy(np.stack(xs)),
                    torch.tensor(yg, dtype=torch.long),
                    torch.tensor(yi, dtype=torch.long),
                )

    return GlyphStream()


def fixed_val(insts: list[GlyphInstance], n: int, seed: int) -> tuple[Any, Any, Any]:
    rng = np.random.default_rng(seed)
    gr = GlyphRaster()
    xs, yg, yi = [], [], []
    while len(xs) < n:
        inst = insts[int(rng.integers(len(insts)))]
        if not inst.chars:
            continue
        ch = CHARSET[inst.chars[int(rng.integers(len(inst.chars)))]]
        g = sample_render(gr, inst, ch, rng, degrade=True)
        if g is None:
            continue
        xs.append(g)
        yg.append(inst.gidx)
        yi.append(inst.idx)
    return np.stack(xs), np.array(yg), np.array(yi)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--minutes", type=float, default=28.0)
    ap.add_argument("--batch-renders", type=int, default=128)
    ap.add_argument("--lr", type=float, default=3e-3)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--seed", type=int, default=6001)
    ap.add_argument("--index", type=Path, default=ROOT / "data" / "index")
    ap.add_argument("--out", type=Path, default=ROOT / "data" / "models" / "glyph-v1.pt")
    args = ap.parse_args()

    import torch
    import torch.nn.functional as fn

    torch.manual_seed(args.seed)
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    insts, groups = load_glyph_instances(FontIndex(args.index))
    model = build_glyph_net(len(groups), len(insts)).to(dev)
    n_params = sum(p.numel() for p in model.parameters() if p.requires_grad)
    print(f"device {dev}; {len(insts)} instances, {len(groups)} designs; params {n_params}",
          flush=True)  # fmt: skip

    vx, vg, vi = fixed_val(insts, 4096, 999)
    vxt = to_tensor(vx).to(dev)
    vgt = torch.from_numpy(vg).to(dev)
    vit = torch.from_numpy(vi).to(dev)

    dl = torch.utils.data.DataLoader(
        make_dataset(insts, len(groups), args.batch_renders, args.seed),
        batch_size=None, num_workers=args.workers, persistent_workers=True, prefetch_factor=4,
    )  # fmt: skip
    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=5e-4)
    budget = args.minutes * 60.0
    warm = 0.03 * budget
    args.out.parent.mkdir(parents=True, exist_ok=True)
    log = args.out.with_suffix(".loss.csv")
    fh = log.open("w", newline="")
    w = csv.writer(fh)
    w.writerow(["step", "elapsed_s", "samples", "lr", "loss", "loss_group", "loss_inst",
                "train_acc_group", "val_acc_group", "val_acc_inst"])  # fmt: skip
    t0 = time.time()
    step = samples = 0
    run = {"loss": 0.0, "lg": 0.0, "li": 0.0, "acc": 0.0, "n": 0}
    model.train()
    for x, yg, yi in dl:
        el = time.time() - t0
        if el > budget:
            break
        lr = args.lr * (
            el / warm
            if el < warm
            else 0.5 * (1 + math.cos(math.pi * (el - warm) / (budget - warm)))
        )
        for pg in opt.param_groups:
            pg["lr"] = lr
        x = x.to(dev, non_blocking=True).float().div_(255.0).unsqueeze(1)
        yg, yi = yg.to(dev), yi.to(dev)
        with torch.autocast(device_type=dev.type, dtype=torch.bfloat16, enabled=dev.type == "cuda"):
            _, lgz, liz = model(x, yg, yi)
            lg = fn.cross_entropy(lgz.float(), yg)
            li = fn.cross_entropy(liz.float(), yi)
            loss = lg + 0.5 * li
        opt.zero_grad(set_to_none=True)
        loss.backward()
        opt.step()
        step += 1
        samples += x.shape[0]
        run["loss"] += float(loss.detach())
        run["lg"] += float(lg.detach())
        run["li"] += float(li.detach())
        run["acc"] += float((lgz.argmax(1) == yg).float().mean())
        run["n"] += 1
        if step % 250 == 0:
            model.eval()
            ag = ai = 0
            with (
                torch.no_grad(),
                torch.autocast(
                    device_type=dev.type, dtype=torch.bfloat16, enabled=dev.type == "cuda"
                ),
            ):
                for k in range(0, len(vxt), 1024):
                    _, gz, iz = model(vxt[k : k + 1024])
                    ag += int((gz.argmax(1) == vgt[k : k + 1024]).sum())
                    ai += int((iz.argmax(1) == vit[k : k + 1024]).sum())
            model.train()
            n = run["n"]
            row = [step, round(el, 1), samples, f"{lr:.5f}", round(run["loss"] / n, 4),
                   round(run["lg"] / n, 4), round(run["li"] / n, 4), round(run["acc"] / n, 4),
                   round(ag / len(vxt), 4), round(ai / len(vxt), 4)]  # fmt: skip
            w.writerow(row)
            fh.flush()
            print(row, flush=True)
            run = {"loss": 0.0, "lg": 0.0, "li": 0.0, "acc": 0.0, "n": 0}
    fh.close()
    torch.save({"state": model.state_dict(), "n_groups": len(groups), "n_inst": len(insts),
                "groups": groups, "steps": step, "samples": samples}, args.out)  # fmt: skip
    args.out.with_suffix(".json").write_text(json.dumps({
        "steps": step, "samples": samples, "minutes": round((time.time() - t0) / 60, 2),
        "params": n_params, "device": str(dev), "batch": 2 * args.batch_renders,
        "lr": args.lr, "seed": args.seed, "n_groups": len(groups), "n_inst": len(insts),
    }, indent=1))  # fmt: skip
    print("done", step, samples, flush=True)


if __name__ == "__main__":
    main()
