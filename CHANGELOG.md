# Changelog

Format: [Keep a Changelog](https://keepachangelog.com). Versions: `v0.1` is tag `m4-baseline`;
`v0.2.0` is the M7.1 glyph-channel release; `v0.3.0` is the M7.3 verdict-honesty release (tag `m7-3-done`).
Numbers are in [docs/reports](docs/reports) (see the README results table).

## [0.3.0] - unreleased

Verdict honesty: the engine says `unknown` more often when the font is not in its index, groups near-identical
designs instead of picking one, and tells you how sure it is. Retrieval, glyph channel and fit are unchanged
from v0.2.0 (the top-5 on real pages moves by +0.3 pt). Real-page numbers are on `real-eval2`, a frozen set
captured after the thresholds were fixed (see the README results and
[docs/reports/M7.3-real-eval2-confirm.md](docs/reports/M7.3-real-eval2-confirm.md)).

### Added
* **Near-duplicate equivalent sets.** Designs whose Latin outlines are nearly identical (distance <= 0.02 on
  normalised glyph renders; `scripts/near_duplicates.py`, shipped as `data/index/near_dups.json`) form one set.
  A hit is reported as `equivalent_set` with every member listed among the candidates and a CSS font stack.
  Without the file the index behaves as in v0.2.0.
* **"Likely match" and "Best guess" tiers** inside `approximate`, in the result model and the UI copy, with
  measured precision on `synth-val2`: `match` 0.998, "Likely match" 0.927, "Best guess" 0.885
  ([docs/reports/M7.3-gates.md](docs/reports/M7.3-gates.md)). "Best guess" shows every rival within
  `equivalent_delta`.
* **`real-eval2`**: 575 approved public pages on hosts disjoint from the first capture, 409 pages and 2,765
  labelled rows captured, frozen as gate-only and report-only (manifest hash, `bench/capture freeze`, split-guard
  test). Capture yield by reason and category: [docs/reports/real-eval2-yield.md](docs/reports/real-eval2-yield.md).
* **Capture stall watchdog** (`bench/capture/watchdog.py`): kills a hung capture's whole process group, records
  the page as "failed: hung" and resumes; `bench/capture/README.md`.
* Weight metrics `weight_exact` and `weight_exact_given_family` (the M7.2 reporting change) and
  `--max-pages` for owner-approved captures above 500 pages.
* A demo GIF and MP4 (`scripts/record_demo.py`), a ZeroGPU Hugging Face Space bundle and a static gallery Space.

### Changed
* **New verdict thresholds** (`configs/default.toml`, arm R2b): fitted on `synth-tune` with a simulated open set
  plus `real-calib` (the calibration half of the first capture), `match_max_d` 0.20, `equivalent_delta` 0.10,
  unknown score `D + 8 * (1 - top retrieval similarity) > 3.29`. Out-of-index fonts correctly answered
  `unknown` on `real-eval2`: 44.8% to 60.1% (+15.3 pt [+12.5, +18.1]); on `synth-unknown2` 68.0% to 80.3%.
* **Static families report their weight**: a static answer now carries the font file's OS/2 weight class in
  `params.weight` and CSS `font-weight` (it was empty and defaulted to 400).
* The UI shows the near-duplicate set members and the tier wording; fixtures regenerated with this engine.

### Known issues
* **In-index `unknown` rises 6.8 pt on real pages** (26.9% to 33.6%): the cost of the stricter unknown rule.
  The shown answer is still the right design in 38% of those lines and the right design is in the top 3 in 64%.
* **Chain claims.** The Open Sans / Noto chain (13 designs, widest pair 0.026) is read as one set: on
  `real-eval2` 34 of 155 `equivalent_set` answers inside it are for fonts that are not in the index. A
  complete-linkage rule is on the backlog.
* **Out-of-index false match is 6.5%** raw on real pages (1.7% excluding same-design renames such as Source
  Sans Pro to Source Sans 3; the rename split was assigned by reading names).
* **Real-page weight accuracy** is the weakest parameter; the M7.2 attempts were negative and are off by default.
* **DPR 1** screenshots are the hardest case for size and tracking; DPR is a user input or a guess.
* `real-eval2` captured 71% of the approved pages; bot-blocking top sites are under-represented.
* On `synth-val2` strict top-1 is 0.896 (v0.2.0: 0.924) because the display tie-break inside a near-duplicate
  set can show a sibling; near-duplicate-aware top-1 is 0.962. The pre-registered per-slice rule flagged this; the
  post-read amendment that scores near-duplicate-aware top-1 is documented in
  [docs/reports/M7.3-gates.md](docs/reports/M7.3-gates.md) and `docs/DECISIONS.md`.

## [0.2.0]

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
