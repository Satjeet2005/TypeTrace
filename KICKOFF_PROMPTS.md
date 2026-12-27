# TypeTrace: agent kickoff prompts

Put `CLAUDE.md` in an empty project folder, open your coding agent (Claude Code, Cursor, etc.) there, and paste **Prompt 1**. After each gate report, review it, then paste the next prompt.

---

## Prompt 1: kickoff (M0 + M1)

```
You are starting a new project, TypeTrace. Read CLAUDE.md in full before doing anything; it is the source of truth for scope, stack, layout, invariants and milestones.

Scope of this session: milestones M0 and M1 only. Engine logic only: do not create any UI, web folder, API or MCP server.

Do this:

1. Restate in 5-8 bullets what TypeTrace does, what is out of scope right now, and the M0 and M1 gates, so I can confirm you've understood. Then continue without waiting unless something in CLAUDE.md is contradictory.

2. Write docs/plans/M0.md and docs/plans/M1.md (short: steps, files, tests).

3. M0, scaffold:
   - pyproject.toml managed by uv, Python 3.12, with the M0-M1 dependencies from the stack table (no FastAPI/MCP/PaddleOCR/torch/faiss yet; add those in their milestones).
   - The repository layout from CLAUDE.md, with empty modules and docstrings where code comes later.
   - typetrace/models.py: Pydantic v2 models for AnalyzeRequest, RenderParams (size_px, weight, tracking_px, offset_x_px, offset_y_px, hinting), Candidate, Evidence, RegionResult (fields as in the PRD result schema: region, verdict, assumed_dpr, best, candidates, disambiguating_chars, css, evidence, timing_ms).
   - typetrace/errors.py, typetrace/config.py loading configs/default.toml (bounds, budgets, thresholds as placeholders).
   - .env.example with variable names only (OPENAI_API_KEY, GEMINI_API_KEY, ANTHROPIC_API_KEY, WFI_API_KEY), .gitignore (data/, out/, .env, caches), ruff + mypy + pytest config.
   - tests/fonts/: download 4-5 small OFL fonts (Inter variable, Roboto, Lora, JetBrains Mono, Manrope) with their OFL licence files. If you can't download, tell me which files to place there.
   - Gate M0: ruff, mypy --strict on typetrace/, and pytest all pass.

4. M1, rendering foundation:
   - typetrace/fonts/: load a font file with fontTools; expose family, style, unitsPerEm, OS/2 metrics (sxHeight, sCapHeight, ascender, descender), variable axes and ranges, cmap coverage, licence detection (name ID 13/14 or licence file). Reject non OFL/Apache/UFL fonts with a clear error.
   - typetrace/render/: render(text, font, params) -> (H, W) float32 coverage map in [0, 1], plus glyph boxes. HarfBuzz shaping (kern + liga on), variable axis setting for weight, FreeType rasterisation with no-hinting and light-hinting modes, tracking added between clusters, sub-pixel x/y offsets. Size-bounded glyph cache keyed by (font path, size, weight, hinting, glyph id, subpixel bucket).
   - bench/generators/chromium_render.py: Playwright headless Chromium page that loads a local font via @font-face and renders text with given font-size, font-weight, letter-spacing at a given DPR (deviceScaleFactor), black on white, and returns the tight text crop.
   - scripts/experiments/parity.py + a CLI command `typetrace dev parity`: renders 200 random UI strings (1-40 chars, sizes 11-72 px, weights across each font's range, tracking -0.05..0.10 em, DPR 1 and 2) with both renderers, aligns them by phase correlation, and reports coverage IoU (mean, p5, min) by font, size bucket and hinting mode.
   - Investigate and record in docs/DECISIONS.md which hinting mode, gamma/coverage mapping and sub-pixel positioning best match Chromium. Make the winning settings the defaults in configs/default.toml.
   - Tests: golden images for a few fixed strings, round-trip tests that rendering is deterministic, unit tests for font metadata and licence rejection.
   - Gate M1: mean coverage IoU >= 0.97 vs Chromium on the 200-sample parity set.

5. Stop at the M1 gate. Write docs/reports/M1.md with the parity numbers (table by font, size bucket, hinting mode), the worst 5 cases as saved images in docs/reports/img/, what you changed to reach the gate, and anything that worries you. If you could not reach 0.97, do not lower the target. Report the best result, the causes you found and 2-3 options.

Rules: follow CLAUDE.md invariants and its Git workflow (you may run any git command without asking); never read .env; run the fast test suite after every step; keep me posted briefly at each sub-step.
```

---

## Prompt 2: M2 (preprocess, OCR, line metrics)

```
M1 is approved. Read CLAUDE.md again, then do milestone M2 only.

- Plan in docs/plans/M2.md first.
- typetrace/ingest/: load image, crop to bbox, 2-cluster k-means colour estimate, coverage map, optional deskew (> 0.5 deg only). No upscaling or sharpening.
- typetrace/text/: OCR adapter interface with PaddleOCR and Tesseract implementations (PaddleOCR default, Tesseract fallback, user text overrides). Return line boxes, text, per-char confidence, and top-3 hypotheses for strings of 3 chars or fewer.
- typetrace/text/metrics.py: baseline, x-height, cap height, ascender/descender, mean stroke width (distance transform), ink width.
- bench/generators/synth.py: TypeTrace-Synth generator in Chromium per CLAUDE.md (UI strings 1-40 chars, sizes 11-72 px, weights 100-900 within each font's range, tracking -0.05..+0.10 em, DPR 1/2/3, 30% with JPEG q60-95 or downscale). Launch Chromium with an explicit --font-render-hinting flag: 70% none, 30% slight; record the flag in the labels. Write labels as Parquet. Create synth-tune (1,000 samples) now using the fixture fonts; synth-test is generated later and not read.
- Also generate synth-hinted (200 samples, --font-render-hinting=full) for reporting only; it is never gated or tuned on.
- Gate M2: x-height within +-0.5 px on 95% of synth-tune lines; OCR char accuracy >= 98%.
- Stop and write docs/reports/M2.md with numbers broken down by size bucket, DPR and degradation, plus the worst cases.
```

---

## Prompt 3: M3 (font corpus, index, retrieval)

```
M2 is approved. Read CLAUDE.md again, then do milestone M3 only.

- Plan in docs/plans/M3.md first.
- scripts/fetch_fonts.py: fetch the Google Fonts repo subset (Latin families). Select 300 families: include Inter, Roboto, Open Sans, Manrope, Poppins, Lato, Montserrat, Nunito, Work Sans, DM Sans, IBM Plex Sans, Source Sans 3, Lora, Merriweather, Playfair Display, JetBrains Mono, Fira Code, then fill by a reproducible rule you document. Hold out 30 further families (never indexed) for the Unknown suite. Record the family lists in configs/.
- typetrace/index/: render 8-12 UI strings per font instance at 64 px height, embed with frozen DINOv2 ViT-S/14, build a FAISS HNSW index plus SQLite metadata (family, style, weight/axes, licence, file path). `typetrace index build`.
- Query: normalise the observed line to 64 px, embed, return top-10 families, expand to all instances of each family.
- Regenerate synth-tune over the full 300-family corpus.
- Gate M3: Recall@10 >= 97% on synth-tune. Also report Recall@1/@5, by text length bucket (1-3, 4-6, 7-15, 16+) and by font category.
- If the gate fails, try (in order) more/longer index strings, multi-crop query, then LoRA fine-tuning, logging each attempt in DECISIONS.md.
- Stop and write docs/reports/M3.md.
```

---

## Prompt 4: M4 (fit, verdicts, CSS, end to end)

```
M3 is approved. Read CLAUDE.md again, then do milestone M4 only.

- Plan in docs/plans/M4.md first.
- typetrace/fit/: objective D (L1 + chamfer + (1 - SSIM)), hard bounds from CLAUDE.md, seeds from line metrics, coarse grid, Powell refinement on the best 3, phase-correlation alignment, render budget <= 400 per candidate, optimiser trace logged as JSON lines. Hinting {none, light} and advance_mode {linear, integer} are discrete fit choices; opsz = size_px / dpr for fonts with an opsz axis.
- If advance_mode=integer wins, set rendering_profile="hinted_integer_advances", cap the verdict at approximate and add a warning (see CLAUDE.md, Rendering reference profile).
- typetrace/verdict/: ranking, match / equivalent_set / approximate / unknown, disambiguating characters for the top two candidates. Thresholds tau1, tau2, m, epsilon and lambdas tuned on synth-tune only; write the tuning script and store the values in configs/default.toml.
- typetrace/output/: CSS writer (DPR handling, assumed_dpr), JSON result, overlay PNG, residual heatmap PNG, per-glyph error.
- typetrace/pipeline.py + `typetrace analyze` working end to end on any screenshot.
- Gate M4 on synth-tune: weight exact >= 90%, size within +-1 CSS px >= 90%, tracking within +-0.01 em >= 80%; p50 latency <= 3 s per line on CPU. Also report family top-1 vs the retrieval-only baseline on strings of 6 chars or fewer.
- Stop and write docs/reports/M4.md with numbers, the 10 worst cases with overlays, and a latency profile by stage.
```

---

## Prompt 5: M5 (benchmarks and baselines)

```
M4 is approved and the config is frozen. Read CLAUDE.md again, then do milestone M5 only.

- Plan in docs/plans/M5.md first.
- Generate synth-test (4,000), unknown (500, held-out families) and web (300 crops captured with Playwright from real sites, labels from getComputedStyle and the loaded font face; family scored only when the font is in the index).
- Add the WhatFontIs-Bench v2 subset (indexed Google Fonts families only) for family identification.
- Baselines in bench/baselines/: retrieval-only; 2-3 frontier vision models via API returning the same JSON schema (3 runs each, median), keys from env per .env.example; WhatFontIs API for family only. Skip any baseline whose key is missing and say so.
- Ablations: no chamfer term, no tracking seed, no hinting modes, top-3 retrieval.
- `typetrace bench run --suite synth-test --frozen` runs once and logs to docs/reports/test_runs.md.
- `typetrace bench report` regenerates all tables and charts (matplotlib PNGs) into docs/reports/.
- Gate M5: every reported number reproducible from one command.
- Stop and write docs/reports/M5.md.
```

---

## Prompt 6: M6 (API + MCP wrappers)

```
M5 is approved. Read CLAUDE.md again, then do milestone M6 only. Still no UI.

- Plan in docs/plans/M6.md first.
- surfaces: typetrace/surfaces/api.py (FastAPI: POST /v1/analyze, POST /v1/compare, GET /v1/evidence/{id}/{file}, GET /v1/fonts, GET /healthz) and typetrace/surfaces/mcp_server.py (FastMCP tools: analyze_typography, compare_typography, explain_ambiguity) over stdio and streamable HTTP. `typetrace serve [--mcp]`.
- Implement compare mode in the engine first (reference vs implementation screenshot -> ranked property differences with suggested CSS), then expose it.
- Both surfaces must return exactly the models.py result the CLI returns; add contract tests proving it.
- Add install snippets for Claude Code and Cursor to README.md.
- Gate M6: contract tests pass; a manual MCP call from Claude Code returns a valid result on a sample screenshot.
- Stop and write docs/reports/M6.md. Then wait: the UI phase starts when I share the UI documents.
```
