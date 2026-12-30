# TypeTrace

[![GitHub](https://img.shields.io/badge/GitHub-Satjeet2005%2FTypeTrace-181717?logo=github)](https://github.com/Satjeet2005/TypeTrace) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**Live demo:** [huggingface.co/spaces/satjeetsingh/TypeTrace](https://huggingface.co/spaces/satjeetsingh/TypeTrace) (ZeroGPU Space; it sleeps when idle, and the first request after a sleep takes about 30-40 s; uploads up to 5 MB, rate limited; falls back to CPU when the GPU quota is used up) · **Instant demo (recorded results):** [huggingface.co/spaces/satjeetsingh/TypeTrace-gallery](https://huggingface.co/spaces/satjeetsingh/TypeTrace-gallery) (static, no engine).

> The Space runs the same engine with GPU embedding steps: on the five sample fixtures verdict, family and text match a local CPU run exactly, but weight can differ by up to about 20 units and size / tracking in the last digits (GPU floating point; see `docs/DEMO_SPACE.md`).

**Upload a screenshot of UI text, get back the font, weight, size, letter spacing and the CSS to
reproduce it, with the evidence.**

Font finders return a name. TypeTrace returns a *verified* answer: it re-renders your text with the real
font file (HarfBuzz + FreeType), optimises size, weight and tracking, and measures the pixel residual
against your screenshot. You get an overlay, a residual heatmap and per-glyph error next to the CSS, and
the engine says `unknown` instead of guessing when the font is not in its index.

![TypeTrace demo: drop a screenshot, pick the headline, watch the analysis trace, read the verified result and copy the CSS](docs/media/demo.gif)

*Screenshot in, region select, analysis trace, overlay aligned with the source, CSS out (a recorded run on the
bundled `saas-hero` fixture; the engine wait is sped up). [MP4 version](docs/media/demo.mp4).*

## How it works

```mermaid
flowchart LR
  A[Screenshot PNG/JPEG/WebP] --> B[Preprocess<br/>colour clusters, coverage map]
  B --> C[Text detection + OCR<br/>Tesseract, user text overrides]
  C --> D[Line metrics<br/>baseline, x-height, ink box]
  D --> E[Retrieval<br/>DINOv2 + LoRA, FAISS HNSW]
  D --> G[Glyph channel<br/>per-glyph CNN]
  E --> F[Render + fit<br/>HarfBuzz/FreeType, grid then Powell]
  G --> F
  F --> H[Verdict<br/>match / equivalent_set / approximate / unknown]
  H --> I[Output<br/>CSS, overlay, heatmap, per-glyph error]
  I --> J[CLI]
  I --> K[REST API + UI]
  I --> L[MCP server]
```

1. **Retrieve.** The text line is embedded (frozen DINOv2 ViT-S/14 plus a LoRA adapter) and the nearest
   *designs* come back from a FAISS index of 298 open-licence families. A glyph-level CNN adds candidates
   for short strings.
2. **Render and fit.** For every candidate the engine renders the recognised text with the real font file
   and fits size, weight, tracking and sub-pixel offset against the screenshot. Optical size and DPR are
   handled the way browsers do it. No scaling, rotation or fake bold in the fit.
3. **Verify.** The residual `D` of the best fit decides the verdict. Families with identical Latin outlines
   form one equivalence set, reported as such.
4. **Explain.** The result (one Pydantic model, shared by CLI, API and MCP) carries the CSS, the evidence
   images and the characters that would best separate the top two candidates.

## Results

All numbers below are generated from the report files by `scripts/readme_results.py`; each cell links to
its report. "v0.2.0" is the glyph-channel engine (M7.1).

<!-- results:start -->
**Synthetic, gate-only sets** (Chromium renders; each set read once per milestone; [source](docs/reports/M7.1-gates.md#top-1-and-verdict-shares)):

| metric | v0.1 | M7.0 | v0.2.0 (M7.1) |
|---|---|---|---|
| [val2 family top-1 (1,000 lines)](docs/reports/M7.1-gates.md#top-1-and-verdict-shares) | 90.4% | 90.7% | 92.4% |
| [short2 top-1, 1-3 characters (400 lines)](docs/reports/M7.1-gates.md#top-1-and-verdict-shares) | 75.7% | 81.0% | 86.0% |
| [unknown2 false match (lower is better)](docs/reports/M7.1-gates.md#top-1-and-verdict-shares) | 1.0% | 0.3% | 0.0% |
| [unknown2 correct unknown](docs/reports/M7.1-gates.md#top-1-and-verdict-shares) | 63.3% | 68.3% | 68.0% |

**Real web pages, full capture set** (61 pages with in-index fonts, 121 with out-of-index fonts; page-clustered bootstrap 95% intervals in brackets; [source](docs/reports/real-web-full.md)). Nothing was tuned on these pages:

| metric | v0.1 | M7.0 | v0.2.0 (M7.1) |
|---|---|---|---|
| [in-index family top-1](docs/reports/real-web-full.md) (348 rows) | 69.8% [62-77] | 70.7% [62-79] | 73.6% [64-82] |
| [in-index family top-5](docs/reports/real-web-full.md) (348 rows) | 87.4% [82-92] | 87.4% [82-92] | 88.2% [82-94] |
| [size within 1 CSS px](docs/reports/real-web-full.md) (348 rows) | 84.2% [78-89] | 84.2% [78-89] | 83.0% [77-89] |
| [tracking within 0.01 em](docs/reports/real-web-full.md) (348 rows) | 56.0% [48-64] | 57.2% [49-64] | 58.9% [50-67] |
| [weight exact, given the right family](docs/reports/real-web-full.md) (247 rows) | 60.3% [50-70] | 60.8% [51-71] | 59.1% [49-69] |
| [out-of-index font: says `unknown`](docs/reports/real-web-full.md) (695 rows) | 76.1% [72-80] | 43.7% [38-49] | 43.9% [39-49] |
| [out-of-index font: claims `match` (false match)](docs/reports/real-web-full.md) (695 rows) | 1.7% [0-3] | 1.7% [1-3] | 1.6% [0-3] |

Paired against v0.1 on the same pages ([source](docs/reports/real-web-full.md)): the glyph channel (M7.1) changes in-index top-1 by +3.7 pt [+0.3, +7.6] over 348 rows, and the share of out-of-index fonts answered `unknown` by -32.1 pt [-38.0, -26.5].

> From v0.3, real-web numbers are reported on the held-out `real-eval` half only, because thresholds are calibrated on `real-calib`.
<!-- results:end -->

Read the two blocks differently. The synthetic sets are Chromium renders of indexed fonts under controlled
conditions. The real-web rows are screenshots of public pages, where the page's own font is sometimes not
in the index (that is the `out-of-index` rows, where `unknown` is the right answer). They are the number
to trust for "does it work on a real page".

## How it is evaluated

* **Pre-registered gates.** Each milestone writes its plan, with the gates and the rules for choosing
  thresholds, before the evaluation sets are read (`docs/plans/`). A failed gate is reported with data and
  options, never silently lowered.
* **Gate sets are read once.** `synth-val2`, `synth-unknown2` and `synth-short2` are gate-only: reads go
  through a logged function (`docs/reports/gate-reads.md`) and a test (`tests/test_split_guard.py`) fails
  if calibration or tuning code names them. Thresholds and weights are tuned on `synth-tune` only; the
  frozen `synth-test` run is the last milestone.
* **Split audit.** Training text, tuning text and gate text come from separate vocabularies, and the 30
  held-out font families never enter the index or any training
  ([docs/reports/split-audit.md](docs/reports/split-audit.md)).
* **Ground truth is not our renderer.** Synthetic labels come from Chromium renders with an explicit
  `--font-render-hinting` flag, recorded per sample; real labels come from the page's computed styles and
  the face the browser actually loaded.
* **Real capture, evaluation only.** [`bench/capture`](bench/capture) (report: [docs/reports/B-1.md](docs/reports/B-1.md); the table above is
  generated by `python -m bench.capture summary`, see [docs/RELEASING.md](docs/RELEASING.md)) captures public pages with Playwright (robots.txt
  respected, one page per domain, a per-page sample cap, a proof that each crop shows the labelled text).
  No font file and no page content is stored in git, only the tool and a manifest of URLs and hashes.
  The pages are split 50/50 by a seeded hash of the domain, stratified by class: `real-calib` (calibration
  only through pre-registered plans) and `real-eval` (report only). v0.2.0 involved no real-web tuning at all, so its table uses the full set;
  from v0.3 the table uses `real-eval` only.
* **Honest intervals.** Real-web rates carry page-clustered bootstrap 95% intervals: rows from one page
  are not independent.

## Quick start

```bash
uv sync --extra api                        # on CPU-only machines see docs/DEVELOPING.md for torch
uv run playwright install chromium         # ground-truth renders (benchmarks only)
uv run python scripts/fetch_fonts.py       # open-licence fonts into data/fonts (pinned commit)
uv run python scripts/fetch_models.py      # DINOv2-small
uv run typetrace index build               # retrieval index (CPU, about 20 minutes)
uv run typetrace analyze shot.png --text "Pricing" --dpr 2 --out out/
uv run typetrace serve                     # REST API on :8765; MCP server: typetrace-mcp
```

The retrieval adapter and the glyph model are trained weights and are not in git; see
[docs/DEVELOPING.md](docs/DEVELOPING.md) (training) and [docs/DEMO_SPACE.md](docs/DEMO_SPACE.md) (a CPU
Docker image). Tests: `uv run pytest -m "not slow"`, `ruff`, `mypy --strict typetrace`.

## Limitations

* **Latin text only**, mostly single lines. No other scripts, no complex shaping beyond HarfBuzz for Latin.
* **Closed catalogue.** 298 open-licence families (OFL, Apache, UFL). SF Pro, Segoe, Helvetica and other
  platform or commercial fonts are not in the index; the correct output is `unknown` plus the closest open
  alternative. On real pages a large share of text is set in fonts outside the index (the out-of-index rows above); for those the right answer is `unknown`.
* **Weight is the weakest parameter on real pages.** Given the right family, the exact weight is right
  about six times in ten on real pages (table above), and light and regular text is read too heavy.
  Bold is accurate.
* **DPR 1 and hinted Linux text are hard.** Small, hinted, 1x text is low-confidence input; Chromium
  `medium`/`full` hinting is outside the gated scope.
* **Verdict wording is conservative and being reworked.** Many correct answers are labelled
  `approximate` ("Best guess"); M7.3 plans an honest "Likely match" label.
* Not for photographs of physical text, logos or custom lettering, and no video input.
* The real-web numbers come from one capture machine (Linux Chromium) and about 60 pages with in-index fonts;
  read the intervals.

## Roadmap

* **M7.2** weight search (pre-registered test first) and a fix for the real-page weight skew.
* **SL-09** multi-line consensus (line height).
* **Corpus expansion:** the top missing open-licence Google Fonts families, the 30 held-out stay held out.
* **M7.3** verdict honesty: "Likely match" when no rival is within the equivalence margin.
* **M5** benchmark suites, baselines, ablations and the single frozen `synth-test` run.
* **M8** URL/CSS mode: optional page URL or computed-style context to read the font name and CSS from the
  DOM, then render-verify with the engine; browser extension.

## Repository

`typetrace/` engine, `bench/` benchmark and real-capture tooling, `ui/` React app, `docs/` plans,
reports and decisions, `CLAUDE.md` project rules. [CHANGELOG](CHANGELOG.md) ·
[third-party notices](THIRD_PARTY.md) · [releasing](docs/RELEASING.md) · MIT licence ([LICENSE](LICENSE)).
