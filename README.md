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
its report. v0.3.0 is the verdict-honesty engine (M7.3) on top of the v0.2.0 glyph-channel engine (M7.1).

<!-- results:start -->
**Real web pages, `real-eval2`** (v0.3 headline; 2,534 scorable rows from 387 pages, captured after the thresholds were fixed and never fitted on; page-clustered 95% intervals; paired against v0.2.0 on the same rows; [source](docs/reports/M7.3-real-eval2-confirm.md)):

| metric | v0.2.0 | v0.3.0 | paired difference |
|---|---|---|---|
| out-of-index font correctly answered `unknown` | 44.8% | 60.1% | **+15.29 [+12.50, +18.09]** pt |
| out-of-index font called `match` (false match) | 6.5% | 6.5% | +0.00 [0.00, 0.00] pt |
| in-index design top-1, near-duplicate-aware | 76.7% | 76.7% | +0.00 [0.00, 0.00] pt |
| in-index design top-1, strict | 55.9% | 58.1% | +2.15 [+0.54, +4.11] pt |
| in-index font answered `unknown` (the cost) | 26.9% | 33.6% | **+6.77 [+5.08, +8.63]** pt |
| in-index `match` | 29.1% | 28.3% | -0.82 [-1.53, -0.30] pt |
| in-index `equivalent_set` | 0.0% | 13.5% | +13.54 [+9.38, +17.83] pt |

Read these with the costs: the in-index `unknown` rate rises 6.77 pt on real pages (the answer shown is still the right design in 38% of those lines, and the right design is in the top 3 in 64%); the out-of-index false-match rate is 6.5% and unchanged, not low; and the Open Sans / Noto family of near-identical designs is the known weak spot (34 of 155 `equivalent_set` answers inside it are for fonts that are not in the index). **Yield bias:** `real-eval2` captured 71% of approved pages (408 of 575); the missing pages are mostly top-sites pages that timed out, likely bot blocking, so bot-blocking sites are under-represented.

**Out-of-index false matches, by kind** ([source](docs/reports/M7.3-false-match-breakdown.md)): raw 6.5% [4-10]; excluding rows where the engine named the same design under another name or version (for example Source Sans Pro to Source Sans 3) 1.7% [1-3]; genuinely different designs only 1.1% [0-2]. The kind of each row was assigned by reading names, not by comparing font files, so the split is a judgement. Frozen sets are not relabelled; the raw figure is the one to compare across releases.

**Verdict tiers, synthetic gate set `synth-val2`** (1,000 lines; the share of answers that name the right design, group-aware; [source](docs/reports/M7.3-gates.md)):

| tier | lines | precision | 95% interval |
|---|---|---|---|
| `match` | 558 | 0.998 | [0.990, 1.000] |
| "Likely match" | 220 | 0.927 | [0.885, 0.955] |
| "Best guess" | 96 | 0.885 | [0.806, 0.935] |

On `synth-unknown2` (fonts removed from the index) v0.3.0 answers `unknown` on 80.3% of lines with 0.0% false matches.

**Previous release, v0.2.0 (M7.1)**, for comparison. Its real-web numbers use the full capture set because v0.2.0 involved no real-web tuning ([source](docs/reports/real-web-full.md); not comparable with the `real-eval2` table):

| metric | v0.2.0 |
|---|---|
| [synthetic val2 family top-1](docs/reports/M7.1-gates.md#top-1-and-verdict-shares) | 92.4% |
| [synthetic 1-3 character top-1](docs/reports/M7.1-gates.md#top-1-and-verdict-shares) | 86.0% |
| [synthetic unknown2 false match](docs/reports/M7.1-gates.md#top-1-and-verdict-shares) | 0.0% |
| [real web in-index family top-1](docs/reports/real-web-full.md) (348 rows) | 73.6% [64-82] |
| [real web out-of-index says `unknown`](docs/reports/real-web-full.md) (695 rows) | 43.9% [39-49] |
| [real web out-of-index false match](docs/reports/real-web-full.md) (695 rows) | 1.6% [0-3] |

> From v0.3 real-web numbers come only from held-out sets (`real-eval`, `real-eval2`): the thresholds are now fitted on `real-calib`, so no full-set number is reported for v0.3.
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
  only through pre-registered plans) and `real-eval` (report only). `real-eval2` is a second, disjoint set of
  pages, frozen as gate-only and read once for the M7.3 confirmation. v0.2.0 involved no real-web tuning at all,
  so its previous-release numbers use the full set; the v0.3 numbers come from `real-eval2` only.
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
