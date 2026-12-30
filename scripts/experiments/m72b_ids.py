"""M7.2b id lists (docs/plans/M7.2b.md section 1), synth-tune only."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
R = ROOT / "data/results/m72"
d = pd.read_parquet(ROOT / "data/results/m71/tune-v03.parquet").set_index("id")
sl = json.loads((R / "sl01-ids.json").read_text())
T124, C150 = sl["targets"], sl["controls"]
t92 = [i for i in T124 if d.loc[i, "pred_wclass"] != d.loc[i, "true_wclass"]]
t32 = [i for i in T124 if i not in set(t92)]
fam = d.fam_top1.fillna(False).astype(bool)
wok = d.weight_ok.fillna(False).astype(bool)
pool = d[fam & wok & ~d.index.isin(C150)]
rng = np.random.default_rng(7202)
P: list[int] = []
for _, g in pool.groupby(pool.len_bucket.astype(str)):
    P += [
        int(x)
        for x in rng.choice(
            g.index.values, size=min(round(200 * len(g) / len(pool)), len(g)), replace=False
        )
    ]
used = set(T124) | set(C150) | set(P)
rest = [int(i) for i in d.index if i not in used]
Q = sorted(int(x) for x in np.random.default_rng(7203).choice(rest, size=300, replace=False))
out = {
    "t92": sorted(t92),
    "t32": sorted(t32),
    "controls": sorted(C150),
    "p200": sorted(P),
    "q300": Q,
    "variable_truth_errors": sl["variable_truth_errors"],
}
p = R / "m72b-ids.json"
p.write_text(json.dumps(out))
(R / "m72b-ids-run.json").write_text(json.dumps(sorted(set(T124) | set(C150) | set(P))))
print({k: len(v) for k, v in out.items()}, hashlib.sha256(p.read_bytes()).hexdigest())
