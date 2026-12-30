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
* **UI fonts:** the only font files in the UI tree are Inter (OFL-1.1, `ui/public/fonts/`) and the npm
  packages `@fontsource/*` (Commit Mono, IBM Plex Mono, Instrument Serif, Inter; OFL-1.1).
  **Switzer** (Indian Type Foundry, ITF Free Font License) may not be redistributed, so its files are
  *not* in this repository, its history, or any image or bundle. The UI loads it at runtime from the
  Fontshare CSS API (`ui/index.html`) under Fontshare's terms, with a fallback stack of Inter and the
  system UI font; this applies equally to the static fixture build and the demo Space. Without network
  access the UI simply renders in the fallback.
* **Check:** `tests/test_release.py::test_tracked_font_files_are_open_licence` fails if any tracked font
  file is not on its allow-list of OFL / Apache / UFL fonts.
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
