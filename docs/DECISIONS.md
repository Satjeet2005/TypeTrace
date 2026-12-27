# Decision log

## 2026-12-26 — Fixtures renamed and font loading touches the filesystem
- **Decision:** fixture fonts are stored as `<Family>-Variable.ttf` with `OFL-<Family>.txt` beside them. `fonts/` and `render/` read font files by path (FreeType/HarfBuzz need it).
- **Reason:** bracketed upstream names (`Inter[opsz,wght].ttf`) are awkward in URLs/CSS. Owner confirmed (2026-12-26): font-file reads in `fonts/` and `render/` are fine; invariant 3 is to be reworded accordingly (the CLAUDE.md on disk still has the old wording, so the rewording is pending). The boundary kept is "no image/result I/O outside ingest/output".
- **Alternatives:** pass font bytes in; rejected because glyph cache keys and Chromium parity use paths anyway.

## 2026-12-26 — Dependencies beyond the stack table
- **Decision:** `tabulate` (dev/bench only: `DataFrame.to_markdown` for parity tables). `playwright` is in the main dependency list because `typetrace dev parity` and `bench/` need it; `typetrace/` itself never imports it (the CLI imports `bench` lazily).
- **Reason:** report tables; the CLI is the dev harness (CLAUDE.md "CLI used as development and benchmark harness").
- **Alternatives:** hand-rolled markdown tables (rejected: more code); a separate `bench` dependency group (reasonable later, M5).

## 2026-12-26 — M1 rendering: what matches Chromium, and what does not
Measured with `typetrace dev parity --experiments` (200 samples, seed 1234, 5 fixture fonts, DPR 1/2, soft coverage IoU after phase-correlation alignment). Raw tables: `docs/reports/M1.md`.

- **Finding 1, Chromium's hinting flag decides the ground truth.** Playwright's out-of-the-box headless Chromium on Linux behaves as `--font-render-hinting=full`: advances are rounded to whole pixels, so text drifts linearly against any linear-advance renderer (verified: per-window phase-correlation shift grows ~0.2–0.5 px per character with alternating sign). Chromium with `none` or `slight` uses sub-pixel-positioned linear advances.
- **Finding 2, hinting:** ours `none` ↔ Chromium `none` = 0.9765; ours `light` (FT_LOAD_TARGET_LIGHT) ↔ Chromium `slight` = 0.9791; mismatched pairs ≈ 0.942. Hinting mode must match the source. Default stays `none` (macOS/Windows-style screenshots are unhinted and sub-pixel positioned); `light` stays a fit hypothesis in θ.
- **Finding 3, gamma / coverage mapping:** linear coverage (gamma 1.0) is best on both profiles (0.9765 / 0.9791). 0.9 and 1.1 are lower; no Skia-style contrast LUT is visible for grey-AA black-on-white. Default `gamma = 1.0`.
- **Finding 4, sub-pixel positioning:** 4 horizontal/vertical buckets (nearest ¼ px) is best (0.9765); 8 and 16 are *worse* (0.966) and 1/2 much worse (0.912/0.947). This matches Skia, which quantises glyph origins to ¼ px. Default `subpixel_buckets = 4`.
- **Finding 5, ligatures:** liga/clig are disabled when tracking ≠ 0 (CSS spec / Chromium behaviour).
- **Finding 6, optical size:** Inter's `opsz` axis follows CSS `font-size` (px, pre-DPR) in Chromium (`font-optical-sizing: auto`). `RenderParams.axes` carries an explicit override; default is `opsz = size_px` (correct at DPR 1). The analyzer must pass `opsz = size_px / dpr` once DPR is known (M4).
- **Finding 7, hinted-layout profiles are not matched.** Rounding advances to whole CSS px (`render.advance_rounding_px`, default 0 = off) lifts `full`/`medium` from ≈0.73 to ≈0.87/0.91, but not to 0.97 (glyph shapes are bytecode-hinted in those modes). Not pursued in M1.
- **Alignment protocol:** phase correlation on tight crops → re-render ours with the sub-pixel offset as θ (same as the fitter will) → best integer shift in ±2 px. The same offset knobs the fitter has; no interpolation of our output.

## 2026-12-26 — Owner decisions after M1
- **Gate reference:** Chromium `--font-render-hinting=none` <-> ours `none` (0.9765); secondary `slight` <-> `light` (0.9791). Playwright's default profile is never a valid reference; every Chromium ground-truth render must set the flag explicitly and carry it as a label.
- **Hinted (medium/full) screenshots:** low-confidence input, not emulated. `advance_mode` in {linear, integer} is a render option; M4 fits both, and integer winning means `rendering_profile="hinted_integer_advances"`, verdict capped at `approximate`, plus a warning. `synth-hinted` is reporting-only.
- **opsz:** `size_px / dpr` derived in the renderer.
- **tabulate:** dev/bench only.

## 2026-12-26 — CLAUDE.md reconciled with the M1 build
- **Integer advances are rounded to whole CSS px (multiples of `dpr` device px), not device px.** The rewritten CLAUDE.md said device px. Measured: CSS px gives 0.85-0.91 on Chromium medium/full; device px gives 0.76-0.81 at the same settings (DPR 2 is what breaks it). Code and CLAUDE.md now agree on CSS px.
- Glyph-cache key documented as built: (font path, size, axis coords incl. weight/opsz, hinting, glyph id, sub-pixel bucket x/y).
- Layout/commands updated: `typetrace dev parity`, `bench/generators/{chromium_render,parity}.py`, `scripts/experiments/`; `RenderParams.dpr` documented.
- `KICKOFF_PROMPTS.md` was still missing from the project folder at this point (only CLAUDE.md had been replaced).

## 2026-12-27 — M2 decisions
- **Dataset sizes (owner):** `synth-tune` 1,000 (seed 1001), `synth-hinted` 200 (seed 3001), 5 fixture fonts. `synth-test` (4,000, seed 2001, full corpus) is generated in M5 from the held-out 20% of the string vocabulary (`sha1(item) % 5 == 0`), so test strings never appear in tune.
- **OCR (owner):** Tesseract default behind `OcrBackend`; PaddleOCR only as optional group `ocr-paddle` (declared, not installed: Tesseract met the gate at 99.50%). Added dependency `pytesseract`. No system Tesseract/sudo on the dev machine: Debian 5.3.4 packages extracted to `~/.local/tesseract` + wrapper `~/.local/bin/tesseract`.
- **x-height ground truth = real outline extents, not OS/2 `sxHeight`** (fontTools at the sample's wght/opsz). Inter's real flat x-height is 0.945-1.0 of `sxHeight`. CLAUDE.md size-seed formula corrected for M4. OS/2 values kept in labels as `*_os2_px_gt`.
- **Measurable x-height = text contains `x v w y`.** Selected on `synth-tune` from per-letter edge noise (`scripts/experiments/edge_noise_by_letter.py`): these letters have median top error 0.00 px in all five fonts; round letters overshoot font-specifically (0.2-6%), Lora `i`/`u` serifs read 1.6-2% high, so they are not measured (reported `unmeasurable`, cap-height fallback). Coverage: 39.8% of lines.
- **Open (owner):** how to gate x-height across hinting profiles (pooled 89.45% vs `none` 97.06%); see `docs/reports/M2.md`. The merge/tag of M2 does not mean this decision is made.
- **CLAUDE.md edits this session (reason):** OCR stack row and M2 row record the owner's decisions and the gate result; size-seed formula corrected by measurement.
- **Bug found by tests:** hOCR line bbox regex `bboxes?` matched `bboxe`; fixed to `bbox(?:es)?` (character boxes were unaffected).

## 2026-12-27 — M2 review decisions (owner)
- **x-height ground truth = Chromium probe.** For every sample, render "x" alone with identical font, size, weight, opsz, DPR and `--font-render-hinting` flag and take its ink height (sub-pixel, from its row-maximum profile; code independent of the line-metric estimator). Design metric from outlines is kept as `xheight_design_px`. Reason: `slight` hinting snaps x-height to the pixel grid (probe vs design differs by up to about 1 px), so the design value is not the truth for those pixels. Probe vs design: `none` median 0.1% apart, `slight` 0.7%.
- **Gate = pooled (`none` + `slight`) at ±0.5 px, >= 95% of measurable lines.** Re-run result: 93.22% pooled (`none` 96.69%, `slight` 85.71%): NOT met. Tolerance not loosened; branch `fix/m2-xheight-labels` not merged and `m2-done` not re-tagged.
- **Lines with no `x v w y`:** stay "unmeasurable" with cap-height fallback. No round-letter estimates in M2.
- **Size seed (replaces the x-height-based one, M4):** per-candidate ink-height ratio at a 100 px reference render (median per-glyph heights, whole-line fallback); outline x-height seed kept as secondary and as a sanity check (warn at > 8% disagreement). Reason: works without x-height letters and absorbs overshoot.
- **Case ambiguity (M4):** strings of <= 6 chars with case-twins (`c o s v w x z`) or `0/O`, `1/l/I` get case/character variants added to the OCR hypotheses; the fit chooses by residual D.
- **Tesseract setup documented** in `README.md`; `TESSERACT_CMD` added to `.env.example` as optional.
- **CLAUDE.md edits (reason):** size-seed formula, case-ambiguity note, M2 row with the re-run numbers.

## 2026-12-27 — M2 gate redefined (owner-approved change under invariant 8)
- Decision: M2 x-height gate becomes (1) `none` ±0.5 px ≥ 95% (96.69%), (2) pooled ±1 px ≥ 95% (98.49%), (3) OCR ≥ 98% (99.50%). `slight`-only and `synth-hinted` reported, not gated. Option (a) (estimator rework) declined.
- Reason: x-height is only a secondary seed/sanity check now (primary seed: ink-height ratio); 14 of 27 misses are within 0.03 px of the tolerance.
- M4 carry-forward: seed-coverage check (true size within ±15% of size0 on ≥ 99.5% of synth-tune lines; widen bounds only for low-confidence lines if it fails); Lora at DPR 3 and ≤ 16 px logged as known weak spot.

## 2026-12-27 — M3 decisions
- **Corpus selection rule** (`scripts/fetch_fonts.py`, pinned google/fonts commit in `configs/corpus.toml`): eligible = OFL/Apache-2.0/UFL, `latin` subset, has a `normal` style, TTF total <= 6 MB (must-includes exempt), not an icon/symbol family. The owner's 17 families are always in; the rest fill category quotas (sans 130, serif 80, mono 25, display 35, handwriting 30) ordered by `sha1("typetrace-corpus-v1:" + name)`; the next 13/8/3/3/3 per category in the same order are the 30 held-out families. Alternatives: popularity ranking (no offline popularity source in the repo), alphabetical (biases to "A" fonts). Sizes come from the GitHub tree API because a treeless clone downloads every blob on `ls-tree -l`.
- **Licence screening drops two families** (`jsMath-cmbx10`, `jsMath-cmmi10`: no recognisable licence in name table or licence file; invariant 5). The index therefore holds 298 of the 300 selected families (1,484 instances, 14,833 vectors). They are TeX math fonts and irrelevant for UI text; replacing them is a one-line change to the selection rule if wanted.
- **Dependencies added** (stack lists them already): torch (CPU build from the PyTorch CPU index, pinned in `[tool.uv.sources]`), transformers, faiss-cpu, huggingface_hub (via transformers; used only by `scripts/fetch_models.py`). On this machine `uv` downloads the torch wheel at ~100 KB/s while `curl` gets ~3 MB/s, so torch is installed with `uv pip install data/cache/wheels/torch-*.whl` and commands run with `uv run --no-sync`; a plain `uv sync` would try to replace it.
- **Model weights are fetched by `scripts/fetch_models.py`** into `data/models/dinov2-small`; `typetrace/` loads them with `local_files_only=True` (invariant 3: no network in the package).
- **Index writes live in `typetrace/output/index_store.py`** (invariant 3: only `ingest/` and `output/` write). `index/` builds in memory and reads index files.
- **Representation:** line crop to the ink box plus 8% margin, resized to 64 px tall (+3 white rows top/bottom = 70 = 5 patches), padded to 560 px (40 patches); feature = CLS + masked mean patch token (768-d), L2-normalised; HNSW inner product (M=32, efC=200, efSearch=128); family score = best cosine over its vectors; top-10 families expanded to all instances. 10 index strings (lengths 2-26) per instance; weights every 100 inside the wght range; italics are separate instances.
- **M3 fallback attempts (in the prescribed order), measured on synth-tune (1,000 samples, 298 families):**
  1. Frozen DINOv2, 10 strings: Recall@1/5/10 = 0.146 / 0.294 / 0.378.
  2. More index strings: halving the strings per instance (10 -> 5) costs only 3.1 points (0.378 -> 0.347); extrapolating to 20 strings gives at most a few points. Not built (would not close a 59-point gap).
  3. Multi-crop: no gain expected for the same reason; the gap is in the feature, not the coverage of strings (leave-one-string-out on the index alone: 0.56 with different text, 0.70 with the same text, query instance excluded).
  4. LDA projection of frozen features (class = family, trained on index vectors, `diag` experiment, not shipped): 0.434-0.451.
  5. LoRA + projection head fine-tune (next; trained on our own renders of pseudo-text, never on Chromium ground truth or the tune/test vocabularies).
- **M3 result (2026-12-27):** Recall@10 97.20% (R@1 87.4%, R@5 94.6%) on synth-tune with the v3 adapter, 30 index strings, equivalence-group metric. Choices behind it: (a) **equivalence groups** for families with identical Latin outlines (43 families in 10 groups) because no image can separate them; (b) **LoRA** (rank 32 on attention and MLP) plus a 256-d head, trained on our own renders with CosFace, after the frozen model reached 37.8% (fallback 1 and 2 gave at most a few points); (c) index strings 10 -> 30 (+0.8 point over 10); (d) multi-crop/margin TTA gave nothing and is not used. Alternatives not tried: larger encoder (ViT-B), text-conditioned re-rank by rendering the OCR text in each candidate (would help short strings, costs latency; candidate for M4 if short strings stay weak).
- **Config default:** `index.adapter = data/models/retrieval-lora-v3.pt`, `index.n_strings = 30`. The adapter file is regenerated by `scripts/train_retrieval.py` (seed 7003, 16,000 steps) and is not committed.
- **CLAUDE.md edit (M3):** M3 row marked done with numbers, stage 4 now describes designs/equivalence groups and the LoRA adapter, stack row for embeddings updated, commands for models, index and training added. Reason: record what the gate needed.

## 2026-12-27 — M3 follow-ups (owner-approved)
- **Equivalence grouping approved by the owner** (10 groups / 43 families, exact SHA-1 of integer-rounded Latin outlines of `aegRHxyQ&g1`, no tolerance). Reports give grouped and strict per-family recall.
- **v4 adapter replaces v3 (owner pre-decision: adopt if grouped R@10 >= 96.0%).** Reason: v3's training text overlapped `synth-tune` in 87 strings (leak). v4 uses a blocklist (0 overlap). Numbers: v3 (leaked) grouped R@1/5/10 = 0.874 / 0.945 / 0.972, strict 0.838 / 0.915 / 0.945; v4 (clean) 0.878 / 0.949 / 0.966, strict 0.845 / 0.924 / 0.937 (CPU/CPU). This is an **owner-approved acceptance of a 0.4-point miss of the 97% M3 gate.** Retrieval is frozen for the rest of M4 (no more adapter training).
- **Adapter provenance enforced:** JSON next to each adapter (config, seed, git commit, corpus SHA-256, adapter SHA-256); `index build`/`DinoEmbedder` refuse mismatches; the index records the adapter SHA. Adapters > 5 MB stay under `data/`.
- **GPU install as a uv dependency group** (`--no-group cpu --group gpu`), not an extra: extras with two torch indexes did not resolve. Plain `uv sync` stays CPU.
- **Root cause of the 18 s index-build exit:** projection output required grad (`.numpy()` error) hidden by a log filter; fixed with `detach()` and a test.
- **Alignment deviation (M4):** sub-pixel alignment uses an intensity-centroid shift plus a second render with the pen offset set to the residual, not phase correlation. Phase correlation was measured on synthetic shifts and was wrong by up to 0.5 px (sometimes the wrong sign) on thin glyph images.
- **M4 search options kept configurable:** adaptive K and the common-UI prior stay on; `search.halving` / `search.piecewise` (off by default) are measured in the M4 diagnostic pass.
- CLAUDE.md M3 row: v4 numbers and freeze (see M3 follow-ups entry above).

## 2026-12-27 — M4 diagnostic findings and owner decisions (steps 1-2 of the fit improvement plan)
- **Search strategy:** the first-words window stays; `search.halving` and `search.piecewise` stay off. Measured on 100 diagnostic lines (p50/p95): baseline 1.10/5.6 s, halving 1.20/5.2, piecewise 1.38/6.7, both 1.22/5.6; on 16+ chars piecewise was slower (3.35 s p50) and less accurate (top-1 0.68 vs 0.79).
- **Fused family ranking kept on** (owner): final score = fit D + alpha(len bucket) * (top retrieval similarity - design similarity), designs not retrieved use the K-th similarity; the retrieval top-2 designs are always refined. alpha = 5 / 3 / 2 / 100 for 1-3 / 4-6 / 7-15 / 16+ characters, calibrated on 395 synth-tune lines that are not in the diagnostic sample. Run a family top-1 0.773 -> 0.847 (retrieval-only 0.810); never below retrieval-only in any bucket (16+ ties it, because alpha = 100 means retrieval order there). Cost: p50 1.26 -> 1.42 s, p95 5.6 -> 6.5 s.
- **Tracking dip on 1-3 characters (0.622 -> 0.568, run a) is composition noise, not a fit regression:** on the 44 lines whose family is correct in both steps tracking accuracy is identical (0.841 / 0.841; run b 0.867 / 0.867, n = 45). The lines newly rescued by fusion are harder ones.
- **Run d (truth font only), 300 lines:** weight 0.950, size 0.907, tracking 0.750 (truth family only: 0.857 / 0.903 / 0.747). Parameter recovery is limited by the fit even with the right font. Optimiser-vs-objective split on the 82 failing lines of the truth-file run: 34 optimiser misses (D_true < D_found; median gap 0.125), 48 objective misses (D_true >= D_found; the found parameters score better than the truth: median -0.08). Objective misses dominate at <= 40 device px, optimiser misses at 40-64 px.
- **Identifiability (owner decision).** Tracking is *unidentifiable* when a 0.01 em step changes the total line width by < 0.5 device px: `0.01 * size_px * dpr * (n_chars - 1) < 0.5`. Size is unidentifiable when a 1 CSS px step changes the ink height by < 0.5 device px (`ink_h / size_css < 0.5`). Such lines are excluded from the tracking / size gates and reported separately with their error in device px; the result carries a warning ("letter spacing cannot be resolved at this size") and a resolution interval (`tracking_em_range`, `size_css_range`, +-0.5 device px). Share of synth-tune (1,000 lines): tracking 5.1% unidentifiable (31.2% of the 1-3 character lines, 0.4% of 4-6, none above), size 0.9%; by DPR (tracking) 10.3% / 3.6% / 1.7% for DPR 1 / 2 / 3. Threshold in `configs/default.toml [identifiability] tol_px`.
- **Stroke-width tolerance for the staged fit** (measured on the 400 calibration lines: |ln(rendered/observed stroke ratio)| at the true weight): median 0.04, 95% 0.26, 99% 0.50 for ink height >= 20 device px, so `stroke_tol_ln = 0.5`, applied only for ink >= 20 px.
- CLAUDE.md: identifiability rule added to Key formulas (owner decision above).
