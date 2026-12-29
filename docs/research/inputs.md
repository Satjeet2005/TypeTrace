# Inputs for the research session (2026-12-28)

Facts measured on the calibrated engine. Details: `docs/reports/verdict-calibration.md`, `docs/reports/ui-engine-followups.md`.

## Verdict calibration
- Rule: `unknown` iff `D + 8.0·(1 − top_sim) > 3.924`; `approximate` if a different-group rival is within 0.1 of D, or D > 0.6; `equivalent_set` only for multi-member identical-outline groups; else `match`. Retrieval-similarity term owner-approved.
- Family accuracy per verdict (synth-tune / synth-val, read-only): match 99.2% (651 lines) / 98.0% (639); equivalent_set 96.4% / 94.4%; approximate 72.1% / 69.2%; unknown 36.7% / 30.6%.
- `unknown` fires on 3.0% of in-index synth-tune lines and on 54.3% of synth-unknown (held-out families). The remaining 46% of unseen designs are labelled approximate or match, so out-of-index detection is still weak.
- **Approximate precision is only ~70%.** Treat it as "best guess", not an answer. Open question: can a better second-stage signal (per-glyph residuals, a larger rival set) lift it?
- `match_max_d`: the "precision ≥ 95%" rule degenerates (D ≤ 2.0, fails on synth-val at 92.7%), so a Wilson lower bound was used. This deviation was flagged to the owner.

## Range calibration
- Half-widths: size ±0.75 px, tracking ±4.25 px-equivalent in the identifiability config. Containment on lines with a reliable fit (D ≤ 0.6): size 90.7% / 91.3%, tracking 90.3% / 89.1% (tune / val). The earlier ranges contained the truth on only 72% (size) and 37% (tracking).
- When D > 0.6 no range is reported (`measurement_unreliable`). An unknown DPR widens the size range over DPR 1/2/3.

## JPEG ink-box inflation on small text
- `state-short-jpeg` ("Edit", 11 px, JPEG q22): the measured ink box was 15.6 px tall for ~8 px glyphs, so the size seed was ~2× too large and the fit settled at 22 px. It was not a DPR mismatch. Compression ringing inflates the thresholded ink box. Not fixed. Candidate fixes: a coverage threshold relative to peak, or seeding from stroke width.

## Hinted input (200 lines, synth-hinted, Chromium `full`)
- Integer advances win on 32/200 (16%): ~43% at 14–24 px, 7% above 40 px; by DPR 1× 8%, 2× 20%, 3× 20%.
- Tracking within ±0.01 em: 94% for integer-winning lines vs 79% for the rest.
- 140/200 lines were labelled match at 98.6% family precision. The hinted warning stays.

## Grouping gap (new)
- The M3 equivalence group is an exact SHA1 of rounded outlines. Fonts whose Latin outlines are identical but encoded with different point order or segmentation land in separate groups (e.g. IBM Plex Sans vs Plex Sans Arabic: 64/64 Latin glyphs agree in area within 0.5%, advances identical, yet separate groups). See the M6 report. Such pairs are the main source of avoidable `approximate` labels.
