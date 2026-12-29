import glob
import os

import numpy as np
from fontTools.pens.areaPen import AreaPen
from fontTools.ttLib import TTFont

chars = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789&@"
res = {}
for d in sorted(glob.glob("data/fonts/*/")):
    fs = sorted(glob.glob(d + "*.ttf"))
    if not fs:
        continue
    f = [x for x in fs if "Regular" in x or "[" in x] or fs
    try:
        t = TTFont(f[0], lazy=True)
        cm = t.getBestCmap()
        gs = t.getGlyphSet()
        upm = t["head"].unitsPerEm
        v = []
        for c in chars:
            p = AreaPen(gs)
            gs[cm[ord(c)]].draw(p)
            v.append(abs(p.value) / upm**2)
        res[os.path.basename(d[:-1])] = np.array(v)
    except Exception:
        pass
res = {n: v for n, v in res.items() if v.min() > 1e-4}
k = sorted(res)
print(len(k), "families")
for i, a in enumerate(k):
    for b in k[i + 1 :]:
        r = np.abs(res[a] - res[b]) / np.maximum(res[a], 1e-6)
        if np.median(r) < 0.005 and r.max() < 0.03:
            print(a, b, round(float(np.median(r)), 5), round(float(r.max()), 4))
