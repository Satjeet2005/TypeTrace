"""SL-01 id lists (docs/plans/M7.2.md section 2): targets T and controls C, from the synth-tune run
`tune-v03` only. Writes data/results/m72/sl01-ids.json (+ sha256 printed)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
d = pd.read_parquet(ROOT / "data/results/m71/tune-v03.parquet")
fam = d.fam_top1.fillna(False).astype(bool)
wok = d.weight_ok.fillna(False).astype(bool)
d["static"] = ~d.font_file.str.contains(r"\[")
targets = d[fam & ~wok & d.static]
pool = d[fam & wok]
rng = np.random.default_rng(7201)
ctrl = []
for _, g in pool.groupby(pool.len_bucket.astype(str)):
    k = round(150 * len(g) / len(pool))
    ctrl += [int(x) for x in rng.choice(g.id.values, size=min(k, len(g)), replace=False)]
out = {
    "targets": sorted(int(x) for x in targets.id),
    "controls": sorted(ctrl),
    "variable_truth_errors": sorted(int(x) for x in d[fam & ~wok & ~d.static].id),
}
p = ROOT / "data/results/m72/sl01-ids.json"
p.write_text(json.dumps(out))
(ROOT / "data/results/m72/sl01-ids-all.json").write_text(
    json.dumps(out["targets"] + out["controls"])
)
print(len(out["targets"]), len(out["controls"]), hashlib.sha256(p.read_bytes()).hexdigest())
