# Changelog

Format: [Keep a Changelog](https://keepachangelog.com). Versions: `v0.1` is tag `m4-baseline`;
`v0.2.0` is the release candidate on `main` after M7.1 (tag `m7-1-done`) plus the static-weight fix.
Numbers are in [docs/reports](docs/reports) (see the README results table).

## [0.2.0] - unreleased

### Added
* **Glyph channel (M7.1).** A 3.7 M-parameter per-glyph CNN with prototypes for 117k (instance, character)
  pairs; adds candidates for short strings and a fusion term. 1-3 character top-1 on `synth-short2`:
  0.757 (v0.1) to 0.860.
* **REST API and MCP server (M6)** as thin wrappers over the engine: `analyze`, `detect`, `compare`, SSE
  trace, cancel, DPR re-fit; MCP tools `analyze_typography`, `compare_typography`, `explain_ambiguity`.
  CLI, API and MCP return the same result model (tested end to end).
* **Web UI (`ui/`)**: landing, upload and region select, analysis progress, result with all verdicts,
  candidate compare, compare mode, developers page, system states, mobile read-only result.
  Types are generated from the OpenAPI schema.
* **Equivalence sets**: families with identical Latin outlines are one design and reported as a set with
  member fonts and a CSS font stack.
* **Script detection** (Tesseract OSD) per line, DPR auto-guess, low-OCR-confidence warning.
* **Evaluation infrastructure**: gate-only suites `synth-val2`, `synth-unknown2`, `synth-short2` read
  through a logged function; split guard test; verdict calibration on `synth-tune` with a simulated open
  set (leave-group-out); split audit.
* **GPU setup** isolated from the CPU environment (`scripts/setup_gpu.sh`, `scripts/run_gpu.sh`).
* `LICENSE` (MIT), `THIRD_PARTY.md`, release docs, a Dockerfile for a CPU demo (Hugging Face Space ready)
  and a static fixture-mode UI build (`npm run build:static`).

### Changed
* **Verdicts recalibrated (M7.0, M7.1), tune-only**: pooled-precision rule with a simulated open set;
  `match_max_d` 0.20, `equivalent_delta` 0.10, `tau` 5.181. False match on `synth-unknown2` 0.010 to 0.000;
  correct unknown 0.633 to 0.680.
* **Deskew** is off for screenshots and runs only on a confident skew estimate (`confident` mode).
* Retrieval refinement considers the top 3 designs (was 2).
* Static families now return the font file's OS/2 weight class as the answer's weight and CSS
  `font-weight` instead of no weight.
* CSS weight snaps to the nearest 100 for static families and stays exact for variable fonts.
* Identical analyse requests share one job instead of queueing duplicates.

### Fixed
* Deadlock on lazy store creation under concurrent first requests (re-entrant lock).
* UI: design blob URL revoked on a second pick in compare mode; duplicate dev server start.

### Known issues
* Weight on real pages is the weakest parameter (see README limitations); light and regular text is
  read too heavy. Planned: M7.2.
* Many correct answers are labelled `approximate`; wording work is planned for M7.3.
* The M4 targets (weight exact 90%, size 90%, tracking 80% on `synth-tune`) remain open; v0.1 numbers are
  in `docs/reports/M4.md`.

## [0.1.0] - tag `m4-baseline`

* Corpus of 298 open-licence Google Fonts families (30 held out), 1,484 instances, DINOv2 + LoRA + FAISS
  retrieval (Recall@10 96.6% on `synth-tune`, owner-accepted).
* HarfBuzz + FreeType renderer with Chromium parity (mean IoU 0.9765 unhinted), fit with grid and Powell,
  verdicts, CSS writer, evidence images, `typetrace analyze`.
* Fusion of retrieval and fit residual confirmed (family top-1 88.6% vs 86.7% retrieval only).
