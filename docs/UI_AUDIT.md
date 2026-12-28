# TypeTrace UI audit: what the engine backs, what changes, what goes

Inputs: `docs/DESIGN.md` (v4 design system) and `docs/ui/typetrace-prototype.html` (single-file prototype with routes `landing`, `upload`, `regions`, `analyse`, `result`, `candidates`, `compare`).

## Rule: project → UI

The engine's result model (`typetrace/models.py`, served by the M6 API) is the contract. Every number, label or overlay on screen must come from an API field, be computed from one in the browser, or be clearly decorative (landing page only). The visual language of DESIGN.md is kept; the prototype's hard-coded data and simulated logic are replaced.

Three tags used below:
- **KEEP**: design and behaviour stay; wire to the named API field.
- **CHANGE**: keep the component, change what it shows.
- **REMOVE**: delete from the production app (may stay in Storybook or the landing page as illustration).

---

## 1. Data the UI needs from the API

| UI need | API source | Status |
|---|---|---|
| Detected lines, boxes, OCR text, per-char confidence | `POST /v1/detect` | Planned in M6; must return per-character confidence |
| Live pipeline progress, stage timings, candidate scores over time | `GET /v1/analyze/{id}/trace` (SSE) | Planned in M6; trace must include stage events and per-candidate D per step |
| Verdict, best candidate, candidates, margin, CSS, warnings, ranges | `POST /v1/analyze` → `RegionResult` | Exists |
| Original crop, reconstruction, overlay, residual heatmap | `GET /v1/evidence/{id}/{file}` | Exists; add `original.png` and `reconstruction.png` (coverage, same crop and alignment) if not already written |
| Per-glyph error and glyph boxes | `RegionResult.evidence.per_glyph_error` | Exists; add each glyph's box in crop coordinates |
| Line metrics (baseline, x-height, cap height, stem width) for drafting guides | Add `metrics` to `RegionResult` | **Missing**: expose the M2 line metrics already computed |
| Candidate fits (weight, size, tracking, score per candidate) | `RegionResult.candidates[]` | Exists partly; each candidate needs its fitted params |
| Disambiguating characters | `RegionResult.disambiguating_chars` / `explain_ambiguity` | Exists |
| Font files for specimen rendering in the browser | `GET /v1/fonts/{id}/file` | Planned in M6 (open-licence only) |
| Licence string per font | `candidates[].license` | Exists (OFL / Apache / UFL; not only "OFL") |
| Compare pairs and fixes, pair status | `POST /v1/compare` | Planned in M6; must return per-region status `mismatch / match / content_diff / unpaired` |
| Sample screenshots with real results | Static fixtures produced by `typetrace analyze` | **Missing**: generate 4 samples (SaaS hero, button row, mobile nav, pricing table) |

---

## 2. Screen by screen

### Screen 0: Landing (`/`)
- **KEEP** the scroll story, sky, loupe, optimiser scrub and CSS finale as marketing illustration.
- **CHANGE** any precision claim the engine can't back:
  - Vernier stamp `SUBPIXEL → SPLINE · 2× DPR · ±0.001 EM` → drop the `±0.001 EM` part (tracking is resolvable to about ±0.01 em at best, and not at all on tiny text).
  - "pixel-exact" copy → "verified by reconstruction" or similar.
  - Title "Font Forensics" is fine.
- **CHANGE** the finale numbers to a real `typetrace analyze` result on the hero phrase (store as a fixture), so the landing shows a true output.
- **KEEP** the editorial strip (CLI / REST / MCP / drop screenshot): true after M6.

### Screen 1: Upload (`/upload`)
- **KEEP** drop plate, paste, validation (PNG/JPEG/WebP, 10 MB), options bar (Known text, DPR, Hinting), handoff routing (known text → analyse, else → regions).
- **CHANGE** the `< 40px` warning to use the engine's rule: warn when the detected text is too small to measure (from `/v1/detect`), not on image height.
- **CHANGE** Hinting options map to the engine prior: `Auto` (fit decides), `macOS / Win` (none/slight), `Linux` (allow integer advances). Label it "Rendered on" rather than "Hinting".
- **CHANGE** the sample index to real fixture screenshots with stored real results (no offscreen-canvas fakes).
- **REMOVE** the fake `1.2s` progress bar; show real upload/detect progress.

### Screen 2: Region select (`/regions`)
- **KEEP** canvas, rulers, select/draw tools, zoom/pan, boxes, inspector rows, inline OCR editing, wavy underline for uncertain OCR, sticky footer.
- **CHANGE** "3 style clusters" (Heading/Body/UI): the engine does not classify styles. Either cluster client-side by box height and stroke darkness and label them "Style A/B/C", or drop clustering and use one colour. Recommendation: client-side clustering by height, labelled neutrally.
- **CHANGE** OCR flag threshold uses the API's per-character confidence; highlight the low-confidence characters, not the whole line.
- **KEEP** "editing fixes the flag": the edited text is sent as known text.

### Screen 3: Analysis progress (`/analyse`)
- **KEEP** the 8-stage tracker (matches the engine pipeline exactly), leaderboard, convergence footer, error and cancelled states with error ID.
- **CHANGE** all simulated motion to trace playback from SSE: stage timings, leaderboard scores (`D` per candidate), iteration count from the trace (not a fixed `ITER X/40`).
- **CHANGE** the specimen animation: animate between the real optimiser trace states (rendered frames or param interpolation from the trace), not a scripted Inter-overtakes-Manrope story.
- **CHANGE** calipers (cap/x-height, stem, tracking ticks) to read from the new `metrics` field and the trace's params; hide any caliper with no data.
- **CHANGE** "Slow" notice to trigger on real elapsed time (> 8 s) and show the real candidate count from the trace.
- **REMOVE** the demo state tester (`Normal / Slow / Error`) from production (Storybook only).
- Note: real p50 is about 1.7 s, so the animation must be skippable and short; consider showing the trace replay after completion rather than holding the user.

### Screen 4: Result (`/result`)
- **KEEP** layout, evidence canvas with Slider / Overlay / Difference, background swatches, zoom, keycap glyph strip, specimen header, code card with CSS / rem / Tailwind / JSON, candidates with `Compare →`, DPR strip.
- **CHANGE** evidence layers to engine images: original crop and reconstruction (and overlay/heatmap PNGs) from `/v1/evidence`. Do not re-render the reconstruction with browser text: the browser's rendering differs from the engine's and would show a fake match.
- **CHANGE** Difference mode: use the engine's residual heatmap PNG, not CSS `text-shadow` tiers on spans.
- **CHANGE** the metric plate `Match ✓ 97.4%` → the verdict label (`Match`, `Equivalent set`, `Approximate`, `Unknown`) plus `Residual` and `Margin` from the result. No percentage until calibrated confidence exists (planned, not built).
- **CHANGE** parameter confidence bars (96/94/88%) → show each value with its range when the engine provides one (`size_css_range`, `tracking_em_range`), and the "can't be resolved at this size" warning for unidentifiable values. No invented percentages.
- **CHANGE** code card DPR math: use the engine's `size_px`, `dpr` and `assumed_dpr`; changing DPR in the strip re-derives CSS from engine values (`size_px / dpr`), or re-requests if needed. Remove the `Math.round(96 / dpr)` placeholder.
- **CHANGE** keycap error thresholds (0.06 / 0.04) to values derived from the engine's per-glyph error distribution on synth-tune (store in config, return in the API).
- **CHANGE** Glyph Microscope geometry: baseline, x-height and advance lines from real metrics and glyph boxes. **REMOVE** the letter-class decorations (bowl circles, stem rails, shoulder circles) unless driven by measured data; they imply measurements the engine doesn't make.
- **CHANGE** the specimen title renders in the matched font loaded from `/v1/fonts/{id}/file` (fine as a label, not as evidence).
- **CHANGE** licence tag shows the real licence string.
- **ADD** states for every verdict:
  - `Equivalent set`: list the tied designs, link to Candidate compare.
  - `Approximate`: show "closest reproducible font" wording.
  - `Unknown`: "not in index" notice plus the closest open alternative (and later the paid-font naming fallback).
- **ADD** a warnings area driven by `warnings[]` and `rendering_profile` (hinted input, DPR assumed, values unresolvable at this size), using the `§` notice style.
- **ADD** region tabs when several lines were analysed.

### Screen 5: Candidate compare (`/compare-candidates`)
- **KEEP** proof-sheet layout, stacked/superimpose modes, decisive characters grid, ledger with runner-up switcher, keep/switch decision.
- **CHANGE** decisive characters come from `disambiguating_chars`; render them in both fonts from font files.
- **REMOVE** the hand-written foundry cues (`tighter bowl`, `no spur`, ...): the engine doesn't produce them. Optionally show each character's measured outline difference instead.
- **CHANGE** width readouts: compute from engine fits (rendered width at fitted params) rather than browser `getBoundingClientRect`, or label them "browser preview".
- **CHANGE** ledger rows and the specs table from `candidates[]` fitted params and scores.
- **KEEP** "Keep / Switch": the choice is stored client-side and changes the CSS shown; mark the result as "user-selected".

### Screen 6: Compare mode (`/compare`)
- **KEEP** dual plates, sync zoom/pan, region colour semantics, summary bar, state notices, ranked fix table, copy all, inspect → Result.
- **CHANGE** everything to `POST /v1/compare` output: region pairs, status per region, fixes ranked by the engine's impact score.
- **CHANGE** the prototype file names (`figma-export@2x.png`, `prod-build@2x.png`) to the uploaded names.
- **KEEP** manual pairing; it calls compare again with an explicit pair.
- Note: compare mode is built in M6; until then, the screen runs on a fixture.

---

## 3. Cross-cutting

- **Remove the shared mock state defaults** (`specimenText: "Ideas into reality."`, `primaryFont`, `runnerFont` unions). State holds the API result; font names are strings from the API, never a fixed union.
- **Fonts:** self-host Switzer, Commit Mono, IBM Plex Mono, Instrument Serif and specimen fonts (the app is local-first; no third-party CDN calls with user images on screen). Check each font's licence permits self-hosting (Switzer: Fontshare ITF free licence; the others are OFL).
- **Errors:** every API error maps to the error dialog with the server's error ID.
- **Benchmark nav link:** hide until M5 results exist.
- **Prototype cleanup deltas** in DESIGN.md §7.2: apply all five.
- **No engine logic in the UI:** no fitting, scoring or font matching in the browser. Browser text rendering is used only for labels and specimens, never as evidence.

---

## 4. Build order

1. API additions: `metrics`, glyph boxes, per-candidate fitted params, `original.png` and `reconstruction.png`, per-char OCR confidence, trace stage events, compare statuses.
2. Fixtures: run `typetrace analyze` on 4 sample screenshots plus the landing hero phrase; save results and evidence for Storybook and tests.
3. Port the prototype into the Vite + React + TypeScript app route by route, replacing mock data with API calls: Upload → Result → Region select → Analysis progress → Candidate compare → Compare mode → Landing.
4. Add the missing states (verdicts, warnings, multi-region, errors).
5. End-to-end tests with Playwright on the fixtures.
