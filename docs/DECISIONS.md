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
