"""Import real screenshots (e.g. macOS / Windows captures by the owner) into the capture format.

Folder layout::

    <folder>/labels.csv
    <folder>/<image files>          # PNG / JPEG / WebP, paths in labels.csv relative to the folder

``labels.csv`` columns (header row required):

======================  ========  =============================================================
column                  required  meaning
======================  ========  =============================================================
``image``               yes       image file, relative to the folder
``family``              yes       the font's real name (as the page / design file uses it)
``size_css``            yes       font size in CSS px
``dpr``                 yes       device pixel ratio of the screenshot (1, 2, 3, 1.5 ...)
``os``                  yes       ``macos`` / ``windows`` / ``linux`` / ``ios`` / ``android``
``weight``              no        CSS weight (400 ...)
``letter_spacing_em``   no        letter-spacing in em (default 0)
``text``                no        the text, when known (otherwise OCR is used)
``bbox``                no        ``x0,y0,x1,y1`` of the text line in image pixels; default = image
``hinting``             no        ``none`` / ``slight`` / ``full`` / ``unknown`` (default unknown)
``source``              no        free text (app, browser, page)
======================  ========  =============================================================

Images are copied into the dataset (``data-b/real/<name>/images``); the labels get the same columns
as web captures, with ``origin = "import"``.
"""

from __future__ import annotations

import csv
import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

import cv2

from bench.capture.label import Corpus, classify

REQUIRED = ("image", "family", "size_css", "dpr", "os")


class ImportError_(ValueError):
    """Bad folder or labels.csv."""


def import_folder(folder: Path, out_dir: Path, corpus: Corpus) -> list[dict[str, Any]]:
    """Copy images and write ``labels.jsonl`` under ``out_dir``; returns the rows."""
    csv_path = folder / "labels.csv"
    if not csv_path.exists():
        raise ImportError_(f"{csv_path} not found")
    images = out_dir / "images"
    images.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []
    with open(csv_path, newline="") as fh:
        reader = csv.DictReader(fh)
        missing = [c for c in REQUIRED if c not in (reader.fieldnames or [])]
        if missing:
            raise ImportError_(f"labels.csv is missing columns: {', '.join(missing)}")
        for n, r in enumerate(reader, start=2):
            src = folder / r["image"].strip()
            img = cv2.imread(str(src), cv2.IMREAD_COLOR)
            if img is None:
                raise ImportError_(f"line {n}: cannot read image {src}")
            try:
                size, dpr = float(r["size_css"]), float(r["dpr"])
            except ValueError as exc:
                raise ImportError_(f"line {n}: size_css and dpr must be numbers") from exc
            if size <= 0 or dpr <= 0:
                raise ImportError_(f"line {n}: size_css and dpr must be positive")
            h, w = img.shape[:2]
            bb = (
                [int(v) for v in r["bbox"].split(",")]
                if (r.get("bbox") or "").strip()
                else [0, 0, w, h]
            )
            if len(bb) != 4 or not (0 <= bb[0] < bb[2] <= w and 0 <= bb[1] < bb[3] <= h):
                raise ImportError_(f"line {n}: bbox {r.get('bbox')!r} outside the {w}x{h} image")
            data = src.read_bytes()
            sid = f"imp-{len(rows):04d}"
            dst = f"{sid}{src.suffix.lower()}"
            shutil.copyfile(src, images / dst)
            lab = classify(
                [{"familyName": r["family"].strip(), "isCustomFont": True, "glyphCount": 1}], corpus
            )
            weight = r.get("weight") or ""
            ls = r.get("letter_spacing_em") or ""
            text = (r.get("text") or "").strip()
            osname = r["os"].strip().lower()
            hint = (r.get("hinting") or "unknown").strip().lower()
            rows.append(
                {
                    "id": sid,
                    "image": f"images/{dst}",
                    "image_sha256": hashlib.sha256(data).hexdigest(),
                    "origin": "import",
                    "url": "",
                    "text": text,
                    "text_sha256": hashlib.sha256(text.encode()).hexdigest(),
                    "tag": "",
                    "bbox_x0": bb[0],
                    "bbox_y0": bb[1],
                    "bbox_x1": bb[2],
                    "bbox_y1": bb[3],
                    "dpr": dpr,
                    "label_class": lab.label_class,
                    "family": r["family"].strip(),
                    "family_slug": lab.slug,
                    "group": lab.group,
                    "custom_font": True,
                    "css_family_stack": r["family"].strip(),
                    "css_weight": weight,
                    "css_style": "normal",
                    "css_size": f"{size}px",
                    "css_letter_spacing": ls,
                    "css_line_height": "",
                    "css_variation": "",
                    "css_opsz": "",
                    "css_color": "",
                    "used_faces": "[]",
                    "kind": "small" if size <= 14 else ("heading" if size >= 28 else "text"),
                    "flat_bg": True,
                    "profile": f"{osname}-d{dpr:g}-{hint}",
                    "profile_dpr": dpr,
                    "profile_mobile": osname in ("ios", "android"),
                    "profile_hinting": hint,
                    "profile_viewport": "",
                    "profile_os": osname,
                    "profile_browser": r.get("source", ""),
                    "category": "import",
                    "truth_size_css": size,
                    "truth_weight": float(weight) if weight else float("nan"),
                    "truth_tracking_em": float(ls) if ls else 0.0,
                    "css_face": "",
                    "face_weight": "",
                    "synthesized": False,
                    "used_family": r["family"].strip(),
                }
            )
    with open(out_dir / "labels.jsonl", "w") as fh:
        for row in rows:
            fh.write(json.dumps(row, sort_keys=True, default=str) + "\n")
    return rows
