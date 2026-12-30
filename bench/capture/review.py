"""Sample review: N random crops with their labels, as a contact sheet plus a markdown table."""

from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np
import pandas as pd


def review(dataset: Path, n: int = 20, seed: int = 7, scored_only: bool = False) -> Path:
    """Write ``review.png`` and ``review.md`` into ``dataset``; returns the markdown path."""
    df = pd.read_parquet(dataset / "labels.parquet")
    if scored_only:
        df = df[df.label_class != "mixed"]
    pick = df.sample(min(n, len(df)), random_state=seed).reset_index(drop=True)
    tiles, lines = [], []
    for i, r in pick.iterrows():
        img = cv2.imread(str(dataset / r["image"]))
        scale = max(1.0, 360 / img.shape[1]) if img.shape[1] < 360 else min(1.0, 360 / img.shape[1])
        img = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_NEAREST)
        h, w = img.shape[:2]
        tile = np.full((max(h, 40) + 46, 380, 3), 245, np.uint8)
        tile[4 : 4 + h, 4 : 4 + w] = img[: tile.shape[0] - 46, :376]
        face = ", ".join(f["familyName"] for f in json.loads(r["used_faces"])) or "-"
        cv2.putText(
            tile,
            f"#{i} {r['label_class']} | {face}"[:56],
            (4, tile.shape[0] - 28),
            0,
            0.42,
            (0, 0, 0),
            1,
            cv2.LINE_AA,
        )
        cv2.putText(tile, f"{r['profile']} {r['css_size']} w{r['css_weight']}"[:56], (4, tile.shape[0] - 10), 0, 0.42, (90, 90, 90), 1, cv2.LINE_AA)  # fmt: skip
        tiles.append(tile)
        lines.append(
            f"| {i} | {r['id']} | {r['text'][:40]!r} | {r['label_class']} | {r['family'] or '-'} | {face} | "
            f"{r['css_family_stack'][:40]} | {r['profile']} | {r['css_size']} / {r['css_weight']} / ls {r['css_letter_spacing']} | "
            f"{r['category']} | {r['url'].split('//')[-1][:30]} |"
        )  # fmt: skip
    cols = 3
    rows = [tiles[k : k + cols] for k in range(0, len(tiles), cols)]
    sheet_rows = []
    for row in rows:
        hmax = max(t.shape[0] for t in row)
        row = [
            np.pad(t, ((0, hmax - t.shape[0]), (0, 0), (0, 0)), constant_values=245) for t in row
        ]
        row += [np.full((hmax, 380, 3), 245, np.uint8)] * (cols - len(row))
        sheet_rows.append(np.hstack(row))
    cv2.imwrite(str(dataset / "review.png"), np.vstack(sheet_rows))
    md = dataset / "review.md"
    md.write_text(
        "| # | id | text | class | family | loaded faces (CDP) | css stack | profile | size/weight/ls | category | page |\n"
        "|---|---|---|---|---|---|---|---|---|---|---|\n" + "\n".join(lines) + "\n"
    )
    return md
