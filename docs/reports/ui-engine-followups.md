# UI follow-ups on the engine (2026-12-28)

## Reported intervals (size and tracking)

The previous intervals were the identifiability tolerance (+-0.5 device px), not an accuracy
claim. Measured on synth-tune they contained the truth for only **72% (size) and 37% (tracking)**
of lines (and 23% / 6% where D > 0.6).

Now: half-widths calibrated on synth-tune lines with a reliable fit (D <= match_max_d, 794 lines):
size 0.75 px of ink height, tracking 4.25 px of line width (`[identifiability]`). Containment of the
truth:

| split | size interval | tracking interval |
|---|---|---|
| synth-tune (reliable lines) | 90.7% | 90.3% |
| synth-val (read-only) | 91.3% | 89.1% |

* Lines with a poor fit (D > match_max_d, about 20%) get **no interval**: the result carries the
  warning `measurement_unreliable` and the UI says so.
* With an unknown DPR the size interval is the union over 1x, 2x, 3x.
* `tests/test_ranges.py` checks the widening, the unreliable case and the containment rate (>= 88%).

`state-short-jpeg` (22 px fitted, 11 px true): not a DPR mismatch (the fixture was rendered and
analysed at 1x). Heavy JPEG noise (q22) inflates the measured ink box (15.6 px tall for an 8 px
glyph), so the size seed is about 2x too large. A preprocessing weakness on tiny compressed text;
now flagged by `measurement_unreliable` instead of a tight range. Not fixed.

## Cancellation

`Engine.analyze(..., cancel=callable)` is polled between pipeline stages and between candidate
fits (in process) or between batches of 2 x workers candidates (process pool); a fit already
running finishes first. API: `POST /v1/analyze/{id}/cancel` (202; 409 once finished; 404 unknown);
the SSE stream ends with a `cancelled` event and `GET /v1/analyze/{id}` returns 409 `cancelled`.

## DPR control

Fonts with an `opsz` axis are re-fitted at the chosen DPR (opsz = size / DPR changes the glyph
shapes); other fonts are rescaled locally.

## Hinted input (`synth-hinted`, 200 lines, Chromium `--font-render-hinting=full`)

`advance_mode = integer` wins on **32 of 200 lines (16%)**; the `hinted_input` warning fires on
exactly those lines and the verdict is capped at `approximate`.

| css size | integer wins |
|---|---|
| <= 13 px | 17% (n = 6) |
| 14-24 px | 42-44% (n = 37) |
| 25-40 px | 16% (n = 51) |
| > 40 px | 7% (n = 106) |

By DPR: 1x 8%, 2x 20%, 3x 20%. On those lines tracking is within +-0.01 em 94% of the time (vs 79%
when linear won), so the integer fit is the right call. The other 168 lines (84%) fit linearly and
are not warned: 140 of the 200 are labelled `match` (family precision 98.6%). Recommendation: keep
the warning; it fires where integer advances really matter (small text).
Raw: `data/results/m4/hinted-calibrated.parquet`.
