# CLAUDE.md

## Project Safety Rules

- Git: you have full authority to run git commands **without asking first**: init, status, add, commit, amend, branch, switch/checkout, merge, rebase, cherry-pick, stash, tag, reset, revert, fetch, pull and push. Follow the Git workflow section below.
- Never read the `.env` file. Instead, use `.env.example` as the reference for any environment-related activities.
- You may edit this CLAUDE.md file. See "Editing CLAUDE.md" below.

## Git workflow

- **Repo:** if no repository exists, run `git init -b main`. Keep `.gitignore` covering `.env`, `data/`, `out/`, caches and virtual environments.
- **Branches:** one branch per milestone, named like `m2-preprocess-ocr`, created from an up-to-date `main`. Small side fixes can use `fix/<topic>`.
- **Commits:** commit early and often, whenever a step is complete and `ruff`, `mypy --strict typetrace` and the fast pytest suite pass. Use Conventional Commits with the module as scope, for example `feat(render): add integer advance mode` or `docs(claude): record M1 reference profile`.
- **Never commit:** `.env` or any secret, anything under `data/` or `out/`, downloaded fonts (only the OFL fixtures in `tests/fonts/` with their licence files), or binaries over 5 MB.
- **Keeping history clean:** rebase the milestone branch onto `main` before merging. Squash fixup commits with `git commit --fixup` + `git rebase -i --autosquash`, made non-interactive with `GIT_SEQUENCE_EDITOR=true`. Interactive prompts (`rebase -i` without that, `add -p`) hang in an agent shell, so always use non-interactive forms.
- **At each gate:** merge the milestone branch into `main` with `--no-ff`, tag it (`m2-done`), and delete the merged branch.
- **History rewriting:** amend, rebase and `reset --hard` are fine on milestone branches. When pushing rewritten history, use `--force-with-lease`, never plain `--force`. Avoid rewriting `main` after it has been pushed; if you must, log it in `docs/DECISIONS.md`.
- **Remote:** if a remote is configured, push the milestone branch as you work and push `main` plus tags after each gate. If there is no remote, work locally; the owner will add one.
- **Conflicts:** resolve them yourself, re-run the full test suite, and mention any non-trivial resolution in the gate report.

## Editing CLAUDE.md

- Keep this file accurate as the project evolves: mark milestones done, record settings decided by experiments, and fix the repository layout and commands when they change.
- Commit CLAUDE.md edits separately (`docs(claude): ...`) and add a one-line reason in `docs/DECISIONS.md`.
- Invariant 8 still applies: lowering a gate or target, or widening scope into a non-goal, is proposed in the gate report first, never applied silently.

## What this project is

**TypeTrace** reverse-engineers typography from UI screenshots. Given an image of rendered text, it returns the font family, weight, size, letter spacing and line height, plus the CSS to reproduce it. Every answer is **verified by re-rendering the text with the real font file** and measuring the pixel difference against the source. It does not rely on visual similarity alone.

Existing font finders (WhatFontIs, WhatTheFont, Monotype) only return font *names*. TypeTrace's value is the **render → optimise → verify** loop, which recovers the parameters needed to reproduce the text exactly, with evidence (an overlay, a residual heatmap and per-glyph error).

Full PRD: https://claude.ai/artifact/Q5FoeyNbogQsUnnUzCwpRm (the owner can share it with you as needed). This file carries everything you need to build the engine.

## Current phase: engine logic only

**Build now:**
- The `typetrace` Python package: the engine and all core logic.
- A CLI (`typetrace ...`), used as the development and benchmark harness.
- Benchmark tooling under `bench/`.

**Do NOT build now:**
- Any frontend or web UI. No `web/` folder, React, Vite, HTML pages or demo app. The owner will provide UI documents later, and the UI phase starts then.
- The REST API and MCP server come only at milestone M6, as thin wrappers over the engine. Until then, `typetrace/` must not import FastAPI or MCP.

## Non-goals (do not drift into these)

- Video input or multi-frame evidence.
- Non-Latin scripts or complex shaping beyond what HarfBuzz gives for Latin.
- Photographs of physical text, logos or custom lettering.
- Commercial or platform fonts (SF Pro, Segoe, Helvetica, etc.). If one appears, the correct output is `unknown` plus the closest open alternative.
- Training large models from scratch. Retrieval uses frozen DINOv2, with optional LoRA only if the Recall@10 gate fails.
- A hosted, multi-tenant service.

## MVP input scope

- Static PNG, JPEG or WebP screenshots of UI text.
- Single-line Latin text first. Multi-line (for line height) is a P1 item after M4.
- Optional inputs: bounding box, known text (overrides OCR), device pixel ratio (DPR).

## Tech stack (decided; record any change in `docs/DECISIONS.md`)

| Layer | Choice |
|---|---|
| Language / env | Python 3.12, `uv`, `pyproject.toml` |
| Image processing | OpenCV (`opencv-python-headless`), NumPy, scikit-image |
| OCR | Adapter interface (`OcrBackend`); **Tesseract (`pytesseract`) is the M2 default** (passed the OCR gate, 99.50%); PaddleOCR is an optional dependency group `ocr-paddle`, installed only if Tesseract misses a gate; user text overrides both. Needs the `tesseract` binary (`apt install tesseract-ocr` or `TESSERACT_CMD`) |
| Font parsing | `fontTools` |
| Shaping | `uharfbuzz` |
| Rasterisation | `freetype-py` (no-hinting and light-hinting modes) |
| Ground-truth renders | Playwright + headless Chromium |
| Embeddings | DINOv2 ViT-S/14 via PyTorch (CPU build) / `transformers`; frozen base + **LoRA adapter and projection head** (M3: the frozen model reached only 37.8% Recall@10), weights loaded locally (`scripts/fetch_models.py`, `local_files_only`) |
| Vector search | FAISS (`faiss-cpu`, HNSW) |
| Optimisation | SciPy (`scipy.optimize`: Powell, Nelder–Mead) after a coarse grid |
| Models / schemas | Pydantic v2 |
| CLI | Typer |
| Metadata store | SQLite (stdlib `sqlite3`) |
| Results | Parquet via pandas + pyarrow |
| Tests | pytest, hypothesis; golden-image tests |
| Lint / types | ruff (lint + format), mypy (strict on `typetrace/`) |
| Dev / bench only | `tabulate` (report tables); never imported by `typetrace/` |
| M6 only | FastAPI, MCP Python SDK (FastMCP) |

**Never** use `PIL.ImageFont` for any measurement or rendering in the engine. All rendering goes through HarfBuzz + FreeType.

## Repository layout

```
typetrace/                 # engine package (pure logic)
  __init__.py
  models.py                # Pydantic result/request models shared by every surface
  errors.py                # custom exceptions
  config.py                # bounds, budgets, thresholds (loaded from configs/*.toml)
  ingest/                  # image loading, colour clustering, coverage maps
  text/                    # text detection, OCR adapters, line metrics
  fonts/                   # corpus loader, fontTools metadata, licence checks
  index/                   # sample rendering, DINOv2 embeddings, FAISS build/query
  render/                  # HarfBuzz shaping, FreeType rasteriser, glyph cache
  fit/                     # objective, grid search, Powell refinement, trace logging
  verdict/                 # scoring, thresholds, disambiguating characters
  context/                 # (M8) optional page/CSS context: pure parsing of computed-style JSON and DOM font data (parse.py, verify.py) plus the opt-in network fetcher (fetch.py), the only engine module with network access
  output/                  # CSS writer, JSON serialisation, overlay + heatmap images
  pipeline.py              # analyze() orchestration: stages 1-8
  cli.py                   # Typer app (dev + bench harness)
bench/
  generators/              # chromium_render.py (hinting flag required), parity.py, Synth / Unknown generators
  capture/                 # TypeTrace-Web capture via Playwright
  baselines/               # retrieval-only, frontier VLMs, WhatFontIs API
  run.py, report.py
configs/                   # default.toml, bench suites
scripts/
  fetch_fonts.py           # downloads the Google Fonts subset into data/fonts/
  experiments/             # measurement scripts (parity.py wraps `typetrace dev parity`)
data/                      # gitignored: fonts, indexes, datasets, results
tests/
  fonts/                   # small bundled OFL fonts + their licence files
  golden/                  # golden images
docs/
  DECISIONS.md             # dated decision log
  plans/                   # one short plan per milestone
  reports/                 # gate reports with numbers
.env.example               # variable names only (bench baselines)
```

## Commands

```bash
uv sync                                   # install
uv run playwright install chromium        # once, for ground truth
uv run python scripts/fetch_fonts.py      # fonts into data/fonts/ (corpus lists: configs/corpus.toml)
uv run python scripts/fetch_models.py     # DINOv2 weights into data/models/
# on this machine torch is installed by hand, so use `uv run --no-sync ...` (see README)
uv run ruff check . && uv run ruff format --check .
uv run mypy typetrace
uv run typetrace dev parity [--experiments] [--worst-dir docs/reports/img]   # M1 Chromium parity
uv run pytest -m "not slow"               # fast suite, run after every change
uv run pytest                             # full suite
uv run typetrace analyze <image> [--bbox x0,y0,x1,y1] [--text "..."] [--dpr 2] [--out out/]
uv run typetrace index build --fonts data/fonts   # writes data/index
uv run typetrace bench m3                  # M3 retrieval gate on synth-tune
scripts/setup_gpu.sh                      # once: CUDA torch into data/cache/cuda-torch (isolated from the CPU env)
flock ~/.typetrace-gpu.lock scripts/run_gpu.sh scripts/train_retrieval.py --steps 16000 --r 32 --mlp --seed 7004 --out data/models/retrieval-lora-v4.pt   # GPU training of the adapter
flock ~/.typetrace-gpu.lock scripts/run_gpu.sh scripts/train_glyph.py ...   # glyph model (M7.1), same wrapper
uv run typetrace bench run --suite synth-tune
uv run typetrace bench report
```

## Rendering reference profile (decided after M1)

- **Primary reference:** Chromium launched with `--font-render-hinting=none`. This gives unhinted glyphs with sub-pixel positioning, which matches how macOS, Windows and design-tool exports render text. Our renderer pairs with it in hinting `none`. M1 parity: mean IoU 0.9765.
- **Secondary reference:** Chromium `--font-render-hinting=slight`, paired with our `light` hinting. M1 parity: mean IoU 0.9791. Hinting stays a fit parameter, so the engine picks whichever reproduces the input better.
- **Out of the gated scope:** Chromium `medium` and `full` hinting. Full hinting is Playwright's default on Linux, and it rounds glyph advances to whole pixels. These inputs are supported as **low-confidence input**:
  - The fit also tries `advance_mode = integer`, which rounds each glyph advance to whole **CSS** pixels, i.e. multiples of `dpr` device pixels (identical to device pixels at DPR 1). M1 experiments: IoU 0.85–0.91 with CSS-px rounding, but only 0.76–0.81 with device-px rounding at DPR 2, so CSS px is the correct unit.
  - If `integer` wins, the result sets `rendering_profile = "hinted_integer_advances"`, the verdict is capped at `approximate`, and a warning explains why.
  - Do not build a full-hinting emulator unless the owner asks.
- **Every Chromium ground-truth render** (Synth, Unknown, Web capture, parity) launches with an explicit `--font-render-hinting` flag and records it in the labels. Never rely on Playwright's default.
- Renderer defaults from M1: hinting `none`, gamma 1.0 (linear coverage), 4 sub-pixel buckets (¼ px, matching Skia).

## Pipeline (stages and contracts)

1. **Preprocess** (`ingest/`): 2-cluster k-means for foreground/background colour in the box; coverage = (pixel − bg) / (fg − bg), clipped to [0, 1], `float32`. **Deskew is off for screenshots** (UI text is axis-aligned; owner-approved 2026-12-29); it runs only when a skew angle is estimated with high confidence (threshold and confidence rule set in M7.0, `configs/default.toml`). **No upscaling, sharpening or denoising that invents detail.**
2. **Text + OCR** (`text/`): line boxes and text with per-character confidence. User-supplied text overrides OCR. Keep the top 3 OCR hypotheses for strings of 3 characters or fewer. **Case ambiguity (M4):** for strings of 6 characters or fewer whose OCR text contains case-twins (`c o s v w x z`, either case) or confusable digits/letters (`0/O`, `1/l/I`), add case/character variants to the hypotheses and let the fit choose by residual D. (M2 evidence: `zz` read as `ZZ`.)
3. **Line metrics** (`text/metrics.py`): baseline, x-height, cap height, ascender/descender, mean stroke width, ink width.
4. **Retrieval** (`index/`): normalise the line (ink box + margin, 64 px tall, padded to 560 px wide), embed with DINOv2 + the LoRA adapter (256-d), query FAISS, return the top 10 **designs**. Families whose Latin outlines are identical (e.g. the Noto Sans script variants) form one equivalence group and count as one design (`FontInstance.group`); a hit expands to every weight/instance of every member family.
5. **Render** (`render/`): `R(font, text, θ)` → coverage map. HarfBuzz shaping with kerning and standard ligatures on; FreeType raster; tracking added between clusters. θ = size_px, weight (variable-axis value or static instance), tracking_px, x/y sub-pixel offset, hinting ∈ {none, light}, advance_mode ∈ {linear, integer} and `dpr` (`RenderParams.dpr`: sets `opsz = size_px / dpr` and the integer-advance unit; `integer` only for detecting hinted Linux input; see Rendering reference profile).
6. **Fit** (`fit/`): seed, coarse grid, refine, align (see formulas). Log every evaluation to an optimiser trace (JSON lines) for later UI playback.
7. **Verdict** (`verdict/`): score = best D per candidate. Labels: `match`, `equivalent_set`, `approximate`, `unknown`. Return the 5 most telling characters that would separate the top two candidates.
8. **Output** (`output/`): Pydantic result, CSS string, overlay PNG, residual heatmap PNG, per-glyph error.

## Key formulas

- Size seed (per candidate font and weight, implemented in M4): render the recognised text at a reference size (100 px, same opsz rule, hinting `none`) and set `size0_px = 100 * observed_ink_height / rendered_ink_height`, using the **median over matched glyph boxes** (per-glyph heights) and falling back to the whole-line ink height when glyph matching fails. This works for strings with no x-height letters and absorbs overshoot automatically. If the candidate has an `opsz` axis, re-render once at `size0_px` when the opsz changes. **Secondary seed and sanity check:** `size0_x_px = xheight_px * unitsPerEm / x_units` with `x_units` = the real flat `x` outline height at the instance (fontTools at the candidate's wght/opsz; not OS/2 `sxHeight`, because Inter's real flat x-height is 0.945-1.0 of `sxHeight` depending on `opsz`). Flag a warning when the two seeds disagree by more than 8%.
- Tracking seed: `tracking0_px = (observed_ink_width − rendered_ink_width_at_zero_tracking) / (n_chars − 1)`.
- Objective: `D = λ1·L1(A_obs − A_ren) + λ2·Chamfer(edges_obs, edges_ren) + λ3·(1 − SSIM(A_obs, A_ren))`, with λ tuned on the tuning split only.
- Identifiability (owner decision, M4): tracking is unidentifiable when `0.01 * size_px * dpr * (n_chars - 1) < 0.5` device px; size is unidentifiable when a 1 CSS px change moves the ink height by < 0.5 device px. Those lines are excluded from the tracking / size gates, reported separately (error in device px), and the result carries a warning and a resolution interval instead of a precise claim (`[identifiability] tol_px`).
- Bounds (hard): size within ±15% of size0; tracking in [−0.08, +0.20] em; weight within the font's axis range; **no horizontal or vertical scaling, no rotation in the fit**.
- Search: grid over weight (every 50 on variable axes, or each static instance) × size (1% steps, ±6%) → Powell on the best 3 → phase correlation for sub-pixel alignment.
- Optical size: for fonts with an `opsz` axis, set `opsz = size_px / dpr` (CSS px, as browsers do with `font-optical-sizing: auto`), clamped to the axis range. When DPR is unknown, fit each DPR hypothesis with its own opsz. Never leave opsz to the font default.
- Budget: at most 400 renders per candidate. Cache glyph bitmaps by (font file, size, variable-axis coords incl. weight and opsz, hinting, glyph id, sub-pixel bucket x/y).
- CSS: `font-size = size_px / DPR`; `letter-spacing = tracking_px / size_px` in em (3 decimals); `line-height = baseline-to-baseline / DPR` for multi-line only; weight snaps to the nearest 100 for static families and stays exact for variable fonts. If DPR is unknown, return values for DPR 1 and 2 and set `assumed_dpr`.

## Invariants (never break these)

1. **Determinism:** same input + same config → byte-identical JSON. Seed everything, sort before iterating dicts/sets of fonts, pin FreeType/HarfBuzz versions.
2. **Units in names:** `size_px`, `tracking_em`, `tracking_px`, `line_height_px`, `bbox_px`. Coordinates are image pixels, origin top-left.
3. **Pure core:** only `ingest/` and `output/` write to the filesystem. `fonts/`, `render/` and `index/` may **read** font files and index files (read-only, cached). No other module does file I/O. Nothing in `typetrace/` uses the network, with one exception: `typetrace/context/fetch.py` may fetch a user-supplied page URL, and only when the caller opts in (API flag / CLI option, off by default). That module must: allow http(s) only; resolve the host and refuse private, loopback, link-local, multicast and reserved addresses, again after every redirect (and pin the connection to the vetted address); time out within 15 s; cap the response size; send no cookies or credentials; honour robots.txt; send an explicit user-agent. Every other module under `typetrace/context/` is pure (parsing and verification take strings and arrays). Tests cover each guard. Everything else takes and returns arrays or Pydantic models.
4. **One result model** in `typetrace/models.py`, shared by the CLI now and the API/MCP later.
5. **Licensing:** the index builder accepts only OFL-1.1, Apache-2.0 and UFL-1.0 fonts, reads the licence from the font's name table or the accompanying licence file, and stores it per font. Fonts are never committed (except the small OFL fixtures in `tests/fonts/` with their licence files).
6. **Honest evaluation:** ground truth comes from Chromium renders (with an explicit `--font-render-hinting` flag, recorded in the labels) or captured DOM styles, never from TypeTrace's own renderer. Thresholds and λ are tuned only on `synth-tune`. Exception (owner, 2026-12-30): from M7.3 the verdict thresholds may also be fitted on Agent B's page-level `real-calib` split; `real-eval` is never fitted on. Real-data reporting rule (owner, 2026-12-30): any version whose thresholds were fitted on `real-calib` reports real numbers on `real-eval` only; full-set real numbers are valid only for v0.1 to M7.1/main (v0.2.0). Every `real-calib` read is logged in `docs/reports/gate-reads.md`, and a script may read it only if listed in `REAL_CALIB_PLANS` (`tests/test_split_guard.py`). The test split is read only by `bench run --suite synth-test --frozen`, which logs every run to `docs/reports/test_runs.md`.
7. **No LLM/VLM calls inside `typetrace/`.** Frontier models appear only in `bench/baselines/`, with keys from the environment as listed in `.env.example`.
8. **Never silently lower a target.** If a gate cannot be met, stop and report with data and options.

## Coding conventions

- Type hints everywhere; `mypy --strict` must pass on `typetrace/`.
- Docstrings state units and array shapes/dtypes (for example `(H, W) float32 in [0, 1]`).
- Small, pure functions; no module-level mutable state except explicit, size-bounded caches.
- Errors: raise subclasses of `TypeTraceError` from `errors.py`; never return `None` to mean failure.
- Logging: stdlib `logging`, no prints in the package.
- Config values (bounds, budgets, thresholds, λ) live in `configs/default.toml`, never as magic numbers in code.
- Add a dependency only if the stack above lacks it, and log it in `docs/DECISIONS.md`.

## Testing

- Every module has unit tests. Mark anything over ~2 s as `@pytest.mark.slow`.
- Bundle 4–5 small OFL fonts in `tests/fonts/` (for example Inter, Roboto, Lora, JetBrains Mono, Manrope) with their licence files.
- Golden-image tests for the renderer, with an explicit tolerance.
- Round-trip tests: render with known θ → run fit → recover θ within tolerance.
- Hypothesis tests for CSS conversion and unit handling.
- Every bug fix adds a regression test.

## Milestones and gates (logic phase)

Stop at each gate. Write `docs/reports/Mx.md` (what was built, numbers, failures, next steps) and wait for the owner before the next milestone.

| Milestone | Delivers | Gate |
|---|---|---|
| M0 | Scaffold, tooling, models, config, fixtures, CI-ready test run | `ruff`, `mypy`, `pytest` all pass |
| M1 ✅ | Font loader + licence checks, HarfBuzz/FreeType renderer, glyph cache, Chromium parity harness | Met against the reference profiles: mean IoU 0.9765 (none ↔ none), 0.9791 (light ↔ slight) |
| M2 ✅ (gate redefined by owner, invariant 8) | Preprocess, OCR adapter, line metrics, Synth generator (hinting 70% `none` / 30% `slight`). Sets: `synth-tune` 1,000 samples (seed 1001), `synth-hinted` 200 (seed 3001, Chromium `full`, reporting only), 5 fixture fonts. `synth-test` is NOT created in M2: M5 generates it (4,000 samples, seed 2001, full corpus, separate string pool from the held-out 20% of the vocabulary) and it stays unread until the frozen run. x-height ground truth = height of a Chromium probe render of "x" with identical font/size/weight/opsz/DPR/hinting flag (design metric kept as `xheight_design_px`) | On `synth-tune`: (1) Chromium `none`, x-height within ±0.5 px on ≥ 95% of measurable lines: 96.69%, met; (2) pooled `none` + `slight`, within ±1 px on ≥ 95%: 98.49%, met; (3) OCR char accuracy ≥ 98%: 99.50%, met. `slight`-only (85.71% at ±0.5 px) and `synth-hinted` are reported, not gated. Redefined because x-height is now only a secondary seed; the remaining misses are pixel-step quantisation. See `docs/reports/M2.md` |
| M3 ✅ (see `docs/reports/M3.md`) | Google Fonts subset (300 families selected, 298 indexed after licence screening; 30 held out), index builder (30 index strings per instance, 1,484 instances), DINOv2 + LoRA + FAISS HNSW retrieval, `scripts/train_retrieval.py` | Recall@10 ≥ 97% on `synth-tune` (regenerated over the corpus); family = equivalence group of identical Latin outlines. Result with the leak-free v4 adapter: R@10 96.60% (0.4 point under the gate, owner-accepted with a 96.0% floor), R@1 87.80%, R@5 94.90%; strict per-family 84.5 / 92.4 / 93.7%. v3 reached 97.20% but its training text overlapped `synth-tune`. Retrieval is frozen for M4 |
| M4 ◐ baseline v0.1 (tag `m4-baseline`; gate NOT met, targets stay open; see `docs/reports/M4.md`) | Objective, fit (including `advance_mode` and opsz handling), verdicts with the hinted-input cap, CSS writer, evidence images, `typetrace analyze` end to end | On `synth-tune`: weight exact ≥ 90%, size ±1 px ≥ 90%, tracking ±0.01 em ≥ 80%. `synth-hinted` reported separately, not gated. **Seed-coverage check:** on `synth-tune` the true size must fall inside the fit's size bounds (±15% of size0) for ≥ 99.5% of lines using the ink-height-ratio seed; if it fails, widen bounds only for lines flagged low-confidence and report it. **Known weak spot for the worst-case review:** Lora at DPR 3 and sizes ≤ 16 px. **Result (baseline v0.1, synth-tune, 1,000 lines):** weight 76.0% (goal 90), size 83.6% (goal 90), tracking 79.1% (goal 80), seed coverage 99.70% (met, in-sample), p50 1.83 s. Fusion confirmed (family top-1 88.6% vs 86.7% retrieval-only, p = 0.016). Verdict thresholds are still placeholders; `synth-hinted` and the worst-case review are not run |
| M5 (moved last, runs on v0.3) | Benchmark suites (Synth, Web, Unknown), baselines, ablations, the single frozen `synth-test` run, report | Results reproducible from one command |
| M6 ✅ (tag `m6-done`, see `docs/reports/M6.md`) | REST API (FastAPI) + MCP server (`analyze_typography`, `compare_typography`, `explain_ambiguity`) as thin wrappers; UI built on top | CLI, API and MCP return the same `models.py` result (`tests/test_api_e2e.py::test_cli_api_and_mcp_return_the_same_result`) |
| M7.0 hygiene ✅ (tag `m7-0-done`; 5 of 6 gates met, the 1-3 char gate waived by the owner as mis-specified; `docs/reports/M7.0.md`) | Deskew `confident`/`off`/`legacy`, split audit, gate-only sets `synth-val2` (seed 6001) and `synth-unknown2` (seed 6002), tune-only verdict calibration with a simulated open set (leave-group-out) | On the gate sets: top-1 ≥ 0.875 and 1-3 char slice ≥ v0.1 + 5 pt; open-set correct-unknown ≥ clean v0.1 − 1 pt; false match ≤ clean v0.1; match precision ≥ 0.98; no significant per-slice drop. **Gate sets are read once per milestone via `gate_read` (log: `docs/reports/gate-reads.md`); calibration, tuning and research scripts never read them (`tests/test_split_guard.py`).** `synth-val`/`synth-unknown` are diagnostic only. Gates of later M7 milestones refer to `synth-val2` / `synth-unknown2` |
| M7.1 glyph channel ✅ (tag `m7-1-done`; G1-G7 met, `docs/reports/M7.1.md`: val2 top-1 0.924, short2 1-3 chars 0.757 → 0.860, false match 0.000; match share fell to 0.560, M7.3 revisits the rule) | Port `research/work/p3/q6_glyph` | Gates G1-G7 in the plan, on the gate-only sets `synth-val2`, `synth-unknown2` and `synth-short2` (400 lines of 1-3 characters). G1 carry-forward: combined v0.1 → M7.1 change on 1-3 characters ≥ +5 pt, McNemar p < 0.05 (M7.0 alone already gives +5.2 pt, p = 0.002). Re-check the 7-15 char tracking watch item; latency p50/p95 re-measured on an idle machine |
| M7.2 weight search ✗ closed, negative (2026-12-30; `docs/reports/M7.2-sl01.md`, `docs/reports/M7.2b.md`) | SL-01 (second-best / weight-neighbour refinement) and M7.2b (W1 margin-triggered weight search, W2 extreme-ink foreground endpoint, W1+W2) each pre-registered | No arm passed its pre-registered rules on synth-tune, no gate read. All knobs stay in the tree, off by default (`search.refine_extra`, `search.weight_search_margin`, `ingest.fg_mode`). Kept: static-answer weight fix, metrics `weight_exact` (primary, 100-scale), `weight_exact_given_family`, legacy file-exact (M7.1 val2 baseline 0.831 / 0.857 / 0.773). Weight on real pages stays a known weak spot; next attempt is backlog M7.2c |
| M7.3 verdict honesty ✅ (tag `m7-3-done`, 2026-12-31; `docs/reports/M7.3-gates.md`, `docs/reports/M7.3-real-eval2-confirm.md`) | Arm R2b: `unknown_sim_weight` 8.0, `unknown_max_score` 3.2898, `match_max_d` 0.20, `equivalent_delta` 0.10; near-duplicate sets (`data/index/near_dups.json`, built by `scripts/near_duplicates.py`), "Likely match" / "Best guess" tiers with measured precision | Synth gates met on val2/unknown2 (correct `unknown` 0.680 → 0.803, false match 0.000, match precision 0.998; strict top-1 0.924 → 0.896 only through the display tie-break, near-duplicate-aware top-1 0.962 unchanged). real-eval2 confirmation (once): near-duplicate-aware top-1 76.7% unchanged, out-of-index correct `unknown` 44.8 → 60.1% (+15.3 pt), false match increase 0.00. Known: in-index `unknown` +6.8 pt on real pages, Open Sans / Noto chain, out-of-index false match 6.5% |
| M7.x after that | SL-09 multi-line consensus test; corpus expansion (top-100 missing open-licence Google Fonts families, the 30 held-out stay held out); real-capture eval set (Playwright, ≤500 public pages, robots.txt/ToS respected, evaluation only, no font files kept, nothing redistributed; real numbers reported next to synthetic ones); M7.3 verdict honesty (done, see the M7.3 row) | Per milestone plan |
| M8 (later) | URL/CSS mode and browser extension | Deferred: paid catalogue API, foundry opt-in, user-owned-font fitting |

Order: M6 → M7.0 → M7.1 → M7.2 → M7.3 (done, v0.3.0) → **M7.2c (next, `docs/plans/M7.2c.md`: weight colour arms, decided on `real-calib`, hygiene gate on `synth-val2`, confirmation on `real-eval2`, one read per milestone)** → (SL-09, corpus expansion, output weight formatting, DPR-1 diagnosis M7.4) → M5 frozen run on v0.3.

**Releases:** v0.2.0 (`fb94a39`, M7.1 engine) and v0.3.0 (M7.3 engine: near-duplicate sets, `Likely match` / `Best guess` tiers, verdict thresholds R2b). Real-web numbers for v0.3.0 come from `real-eval` and `real-eval2` only (thresholds were fitted on `real-calib`); the README real-web figures are generated by `scripts/readme_results.py`. `real-eval2` has been read once (M7.3 confirmation, `docs/reports/gate-reads.md`). The branch `research/deep` is reference only; never merge it wholesale.

The UI phase started after M6.

**UI phase (in progress, `ui/`):** visuals come from `docs/DESIGN.md`, per-screen KEEP/CHANGE/REMOVE from `docs/UI_AUDIT.md`, missing states from `docs/MISSING_SCREENS.md`, prototype in `docs/ui/typetrace-prototype.html`. **Rule "project → UI":** the `models.py` result served by the API is the contract; every value on screen comes from an API field (or is decorative on the landing page only). No engine logic in the UI and no browser-rendered evidence. Types are generated from the OpenAPI schema (`npm run gen:api` in `ui/`).

## Parallel agents

A second agent (Agent B) works in the worktree `~/Desktop/typetrace-b` on branch `track-b/real-data`: the real-capture eval set, corpus-expansion preparation (candidate list and licence check only) and M8 URL/CSS mode. Agent A is the agent that owns the engine milestones. Rules:

- **Agent A alone** reads gate sets, changes calibration, `configs/*.toml`, `CLAUDE.md` and `docs/DECISIONS.md`, and merges to `main`. Agent B proposes such changes in its reports and never edits them.
- **GPU:** wrap every GPU job in `flock ~/.typetrace-gpu.lock <cmd>` (for example `flock ~/.typetrace-gpu.lock scripts/run_gpu.sh scripts/train_glyph.py ...`), so jobs from both agents never overlap.
- **Ports:** 8765 (API) and 5173 (Vite) belong to Agent A. Agent B uses other ports and never stops a process it did not start.
- **No branch switches under a running job:** never switch branches or merge in a working tree that has a running job; do merges in a temporary worktree (as for cherry-picks) or wait for the job to finish.
- **Review before merge:** when B reports done, A reviews its branch, rebased on `main`, like a PR (diff, tests, ruff, mypy, invariants, data discipline) before merging.
- **Corpus expansion** is integrated by A as its own milestone after M7.3, using B's vetted list. The 30 held-out families stay held out.

## How to work

- Start each milestone with a short plan in `docs/plans/Mx.md`: steps, files and how you'll test it. Then build in small steps and run the fast test suite after each one.
- Log non-obvious choices in `docs/DECISIONS.md`: date, decision, reason, alternatives.
- Prefer measuring over guessing: when unsure about a rendering detail (gamma, hinting, sub-pixel positioning), write a small experiment script under `scripts/experiments/` and record the result.
- Commit as you go and merge at each gate (see Git workflow); no need to ask first.
- If something in this file conflicts with what you find in practice, stop and explain. Do not quietly work around it.