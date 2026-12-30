# Third-party material

TypeTrace's own code is MIT (see `LICENSE`). This file lists what it builds on. Licence names are taken
from each package's metadata at the pinned versions in `uv.lock` and `ui/package-lock.json`; check those
files for the exact versions.

## Fonts (not redistributed)

* **Corpus:** 298 Google Fonts families (1,484 instances) from `github.com/google/fonts` at the pinned
  commit in `configs/corpus.toml`. Licence mix in the built index: OFL-1.1 (293 families), Apache-2.0 (3),
  UFL-1.0 (2). The index builder refuses any other licence and records the licence per font.
* **The font files are never committed or shipped in this repository.** `scripts/fetch_fonts.py`
  downloads them at build time; the retrieval index (`data/index`) holds embeddings and metadata only.
  Each family keeps its own licence and copyright notice in its upstream directory (`OFL.txt`,
  `LICENSE.txt`); when you build an image or a distribution that contains font files, ship those notices.
* **Test fixtures:** `tests/fonts/` bundles five small OFL fonts (Inter, JetBrains Mono, Lora, Manrope,
  Roboto) with their licence files.
* **UI fonts:** `ui/public/fonts/` holds Switzer (Fontshare / ITF Free Font License; free for personal and
  commercial use, web embedding allowed; re-check at fontshare.com before shipping) and Inter (OFL-1.1).
  The npm packages `@fontsource/*` (Commit Mono, IBM Plex Mono, Instrument Serif, Inter) are OFL-1.1.
* **Held-out families:** 30 families are excluded from the index for evaluation only; they are not
  redistributed either.

## Models

* **DINOv2 ViT-S/14** (`facebook/dinov2-small`, Apache-2.0), downloaded by `scripts/fetch_models.py`;
  frozen base of the retrieval embedding.
* **TypeTrace adapters** (LoRA retrieval adapter, glyph CNN): trained in this project on renders of the
  indexed open-licence fonts only, no web data. Released with the code under MIT; not in git (size).

## Python dependencies (runtime)

| Package | Licence |
|---|---|
| numpy | BSD-3-Clause (bundled libraries 0BSD, MIT, Zlib, CC0) |
| opencv-python-headless | Apache-2.0 (OpenCV itself; the wheel bundles FFmpeg under LGPL-2.1) |
| scikit-image, scipy, pandas | BSD-3-Clause |
| fonttools, pydantic, typer, faiss-cpu | MIT |
| uharfbuzz (HarfBuzz) | Apache-2.0 (HarfBuzz: MIT) |
| freetype-py (FreeType) | BSD (FreeType: FTL or GPLv2; used under the FreeType Licence) |
| pyarrow, playwright, pytesseract, transformers | Apache-2.0 |
| torch (CPU build) | BSD-3-Clause plus bundled Apache-2.0 components |
| fastapi, mcp, tabulate (dev) | MIT |
| uvicorn, sse-starlette | BSD-3-Clause |
| python-multipart | Apache-2.0 |

External programs: **Tesseract OCR** (Apache-2.0, with `eng` data) is called as a subprocess;
**Chromium** (BSD-3-Clause and others, via Playwright) is used only to render ground-truth data for
benchmarks, never at inference time.

## UI (npm, development and build time)

React, React DOM, React Router, TanStack Query, Radix UI (MIT); Tailwind CSS, Vite, Storybook,
openapi-typescript (MIT); TypeScript (Apache-2.0); `@playwright/test` (Apache-2.0).

## Evaluation data

The real-capture evaluation set (`bench/capture`) stores no font files and no page content in git: only
the tool, the URL list hash and a manifest of URLs, hashes and labels. Captures are used for evaluation
only and are not redistributed. Pages were captured with robots.txt respected.
