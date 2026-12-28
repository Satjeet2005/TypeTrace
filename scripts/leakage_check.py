"""Exact string overlap between the LoRA training text pool and a Synth suite (target 0).

Replays the training text draws (same per-sample RNG as RenderSet, every drawn text, including
ones later rejected for glyph coverage: a conservative superset). Also asserts that no held-out
family is among the training fonts.

  uv run --no-sync python scripts/leakage_check.py --seed 7003 --steps 16000 --bs 48
"""

from __future__ import annotations

import argparse
import random
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from train_retrieval import ROOT, RenderSet, pseudo_text

from typetrace.index.corpus import load_corpus_config


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=7003)
    ap.add_argument("--steps", type=int, default=16000)
    ap.add_argument("--bs", type=int, default=48)
    ap.add_argument("--suite", default="synth-tune")
    a = ap.parse_args()
    ds = RenderSet(a.steps * a.bs, a.seed)
    _, holdout = load_corpus_config()
    held = {h.slug for h in holdout}
    train_groups = set(ds.slugs)
    assert not train_groups & held, "held-out family among training classes"
    paths = {p.parent.name for fonts in ds.fonts for f in fonts for p in [f.path]}
    assert not paths & held, "held-out font file used in training"
    pool: set[str] = set()
    for i in range(len(ds)):
        rng = random.Random(f"{a.seed}-{i}")
        while True:  # same draw order as RenderSet.__getitem__ (render failures ignored)
            label = rng.randrange(len(ds.slugs))
            info = rng.choice(ds.fonts[label])
            text = pseudo_text(rng)
            if text.lower() in ds.block:
                continue  # rejected by the training blocklist
            pool.add(text)
            if info.covers(text):
                break
    if a.suite == "synth-test":
        raise SystemExit("synth-test is locked (read only by the frozen run)")
    labels = pd.read_parquet(ROOT / "data" / "datasets" / a.suite / "labels.parquet")
    suite = set(labels.text)
    exact = sorted(pool & suite)
    lower = sorted({s.lower() for s in pool} & {s.lower() for s in suite})
    print(f"training pool: {len(pool)} distinct strings; {a.suite}: {len(suite)} distinct strings")
    print(f"exact overlap: {len(exact)}; case-insensitive overlap: {len(lower)}")
    print("exact:", exact)
    print("held-out families in training: 0 (asserted)")


if __name__ == "__main__":
    main()
