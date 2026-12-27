"""Write provenance JSON + loss CSV for adapters trained before the training script did it.

Values come from the training logs and the commands used (recorded in docs/reports/M3.md).
Fields that were not captured at the time are marked ``null`` / "not recorded".
"""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from typetrace.index.provenance import corpus_sha256, sha256_file  # noqa: E402

RUNS = {
    "retrieval-lora-v1.pt": dict(log="/tmp/gf/train1.log", steps=4000, r=16, mlp=False, seed=7001,
                                 classes=298, labels="family", nearest="c216f2e"),
    "retrieval-lora-v2.pt": dict(log="/tmp/gf/train2.log", steps=12000, r=32, mlp=True, seed=7002,
                                 classes=275, labels="equivalence group", nearest="e1be8ab"),
    "retrieval-lora-v3.pt": dict(log="/tmp/gf/train3.log", steps=16000, r=32, mlp=True, seed=7003,
                                 classes=275, labels="equivalence group", nearest="e1be8ab"),
}  # fmt: skip
LINE = re.compile(r"^(\S+ \S+) step (\d+)/\d+ loss ([\d.]+) acc ([\d.]+)")


def main() -> None:
    for name, r in RUNS.items():
        adapter = ROOT / "data" / "models" / name
        rows, stamps = [], []
        for line in Path(str(r["log"])).read_text().splitlines():
            m = LINE.match(line.replace(",", ".", 1))
            if m:
                rows.append((int(m[2]), float(m[3]), float(m[4])))
                stamps.append(datetime.strptime(m[1][:19], "%Y-%m-%d %H:%M:%S"))
        csv = adapter.with_suffix(".loss.csv")
        csv.write_text("step,loss,acc\n" + "".join(f"{s},{lo},{a}\n" for s, lo, a in rows))
        meta = {
            "adapter_file": name,
            "adapter_sha256": sha256_file(adapter),
            "training_config": {
                "steps": r["steps"],
                "bs": 48,
                "dim": 256,
                "r": r["r"],
                "mlp": r["mlp"],
                "lr": 3e-4,
                "seed": r["seed"],
                "workers": 12,
                "labels": r["labels"],
            },
            "seed": r["seed"],
            "n_classes": r["classes"],
            "git_commit": None,
            "git_note": f"not recorded at training time; nearest earlier commit {r['nearest']}, "
            "script had uncommitted edits",
            "corpus_sha256": corpus_sha256(),
            "corpus_source_commit": "d50d12f162efc7bde4ce60f64b03949c56c9f317",
            "blocklist_strings": 0,
            "wall_seconds": int((stamps[-1] - stamps[0]).total_seconds()),
            "gpu": "NVIDIA GeForce RTX 3050 Laptop GPU",
            "torch": "2.14.1+cu130",
            "loss_csv": csv.name,
            "backfilled": True,
        }
        adapter.with_suffix(".json").write_text(json.dumps(meta, indent=2) + "\n")
        print(name, meta["wall_seconds"], "s", len(rows), "log points")


if __name__ == "__main__":
    main()
