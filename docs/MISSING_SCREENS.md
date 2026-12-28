# TypeTrace: missing screens and states (design brief)

Companion to `DESIGN.md` v4 and `UI_AUDIT.md`. Everything here uses the existing design language: Switzer UI, Commit Mono values, Instrument Serif single-word accents, hairline grids, `§ ✓ ▪ ×` marks, no status dots, no pills except primary CTAs, no left-stripe cards.

Each item lists **when it appears**, **the data it shows** (API field names from the engine's result), **layout**, **copy**, and **actions**. Example values are placeholders.

---

## A. Result screen: verdict variants

The Result screen (Screen 4) currently has only the Match state. The engine returns one of four verdicts in `verdict`. The specimen header, metric plate and primary CTA change per verdict; the evidence canvas and code card stay.

### A1. Match (exists, small changes)
- **When:** `verdict = "match"`.
- **Data:** `best.family`, `best.weight`, `best.license`, `best.score` (residual), `best.margin_to_next`.
- **Metric plate (3 columns):** `✓ Match` | `Residual 0.031` | `Margin +0.018`. No percentage.
- **CTA:** `.pill-glossy` `Copy` (code card) as now.

### A2. Equivalent set
- **When:** `verdict = "equivalent_set"`: the best design is an identical-outline group (M3 equivalence group: several families whose Latin outlines are identical, e.g. the Noto script variants), so the screenshot cannot tell them apart. Different designs that merely score close are `approximate`, not a set.
- **Data:** `best.canonical_family` (one display name per group), `best.members` (every family of the group, canonical first), licence, residual.
- **Specimen header:** the canonical name at 28 px in its own font; the member families are listed on expand ("Show the N families").
- **Metric plate:** `= Equivalent` | `Residual 0.052` | `Families 3`.
- **Explanation line (13 px, ink-secondary):** "N families draw these letters with identical outlines, so the screenshot cannot tell them apart. Any of them reproduces it."
- **Disambiguation strip:** "A sample containing" + the characters as small keycaps (`a G R t 1`) + "would separate them." Clicking the strip opens Candidate compare (Screen 5) in N-way mode (see F).
- **Code card:** CSS with the canonical family name only (a real member, so the CSS works).
- **CTA:** `.pill-glossy` `Copy` stays; secondary text link `Compare the set →`.

### A3. Approximate
- **When:** `verdict = "approximate"`: the fit is less certain: the best font's residual is above the match threshold, or a different design scores almost as well. Measured on synth-tune, the named family is right on about 72% of these lines (69% on synth-val), so the copy is a best guess, not "not in the index" (that wording is for Unknown only).
- **Data:** best candidate as in Match; `best.score` higher than the match threshold; `warnings[]` explaining why if known.
- **Specimen header:** label `CLOSEST REPRODUCIBLE` (micro-stamp) instead of `SPECIMEN MATCH`; font name as usual.
- **Metric plate:** `≈ Approximate` (amber `#B45309` mark) | `Residual 0.084` | `Margin +0.006`.
- **Explanation line:** "Best guess: <font>. The fit is less certain, so treat the family as likely rather than confirmed. This is the closest font that reproduces the screenshot."
- **Evidence canvas:** opens in Difference mode by default so the user sees where it differs.
- **Code card:** a comment line at the top of the CSS: `/* closest match, not exact */`.
- **CTA:** `Copy` stays. Secondary link (later, when the paid-font fallback exists): `Try identifying the original →`.

### A4. Unknown
- **When:** `verdict = "unknown"`: nothing in the index comes close.
- **Data:** best candidate (still returned as the closest open alternative), its residual; `warnings[]`.
- **Specimen header:** micro-stamp `NOT IN INDEX`; title "Font not *found*"; under it, a hairline row "Closest open alternative" + font name in its own face + licence tag.
- **Metric plate:** `× Unknown` (content-neutral grey mark) | `Residual 0.21` | `Index 298 families`.
- **Explanation line:** "This font isn't one of the 298 open-licence families TypeTrace knows. It may be a commercial or custom font."
- **Next steps list (hairline rows, each a text link):**
  1. "Use the closest open alternative" → shows its CSS in the code card.
  2. "Paste the page URL for an exact answer" (later, URL mode).
  3. "Identify the original with WhatFontIs" (later, paid-font fallback; only shown if a key is configured).
- **Evidence canvas:** Difference mode by default.
- **Code card:** CSS of the closest alternative with `/* closest open alternative; original font unknown */`.

---

## B. Result screen: parameters with ranges and unresolvable values

Replace the confidence bars in the Parameters block.

- **Data per parameter:** value (`weight`, `size_px` → CSS px, `letter_spacing_em`, `line_height_px`), optional range (`size_css_range`, `tracking_em_range`), optional flag `unresolvable` (from warnings).
- **Row anatomy (flush, 1px dividers):** label (13 px ink-secondary) · value (Commit Mono 13 px, tabular) · range or note (11.5 px ink-tertiary).
- **Resolved value:** `Size   48 px   ±0.5`.
- **Value with a range:** `Letter spacing   −0.029 em   −0.034 to −0.024`.
- **Ranges:** calibrated so the interval contains the true value on about 90% of reliable lines (synth-tune: size 90.7%, tracking 90.3%; synth-val read-only: 91.3% / 89.1%). With an unknown DPR the size range covers 1×, 2× and 3×. When the fit is poor (best residual above the match threshold) there is no range: the engine returns `measurement_unreliable` and the rows show "§ Measurement unreliable: the fit is poor, so this value may be well off."
- **Unresolvable value:** value shown in ink-tertiary with the range, plus a `§` marginalia line under the row: "§ Too small to measure exactly. Any value in this range looks the same."
- **Not applicable:** `Line height   —   one line only`.
- **Weight on a variable font:** show the exact axis value (`wght 612`) and the CSS value (`600`) side by side.
- Hover on any row highlights the related drafting guide on the canvas (size → cap/x-height bracket, letter spacing → tracking ticks).

---

## C. Result screen: warnings area

- **When:** `warnings[]` is non-empty or `rendering_profile` is not the default.
- **Placement:** directly under the specimen header, above the code card. Flush hairline notices, one per warning, max 3 visible, then "+2 more" text link.
- **Anatomy:** `§` mark in `#B45309`, a short bold label, one line of explanation, optional action link on the right.

| Warning | Label | Explanation | Action |
|---|---|---|---|
| DPR assumed | DPR assumed 2× | Sizes depend on the screen's pixel density. | `1× 2× 3×` control (existing DPR strip moves here) |
| Hinted input | Linux-style rendering | Letter spacing looks rounded to whole pixels, so values are approximate. | none |
| Size unresolvable | Size range only | The text is too small to measure size exactly. | none |
| Tracking unresolvable | Letter spacing range only | Too few or too small letters to measure spacing exactly. | none |
| Measurement unreliable | Measurement unreliable | The fit is poor, so size and spacing are rough guesses. | none |
| Low OCR confidence | Text may be misread | Check the text; a wrong letter changes the match. | `Edit text →` (re-runs with known text) |
| Degraded image | Compressed image | JPEG artefacts reduce accuracy. | none |
| Thin weight | Very thin strokes | Thin weights are hard to measure at small sizes. | none |

---

## D. Result screen: multiple regions

- **When:** more than one line was analysed.
- **Placement:** a flush hairline tab bar directly under the workspace header, above the evidence canvas, spanning the full width.
- **Tab anatomy:** framed index stamp (`01`), the line's text truncated to 24 characters, and a verdict mark (`✓ = ≈ ×`) at the end. Active tab uses the `.hairline-tab` underline.
- **Overflow:** horizontal scroll with fade edges; `[` and `]` keys step tabs.
- **Summary at the right end of the bar (Commit Mono 11 px):** `4 lines / 3 match / 1 approximate`.
- **Action:** `Copy all CSS` text link at the far right copies one CSS block per region, each with a comment naming the text.

---

## E. Upload and detection states

Screen 1 has file-level validation; these cover what happens after detection (`/v1/detect`).

- **No text found:** on the Region Select canvas, the existing empty-canvas prompt with copy: "No text *found*." / "Draw a box around the text you want to identify." Primary CTA: `Draw box (B)`.
- **Text too small:** inline amber notice on the Upload plate after detection: "§ The text in this image is smaller than 8 px. Results will be ranges, not exact values." Actions: `Continue anyway` (secondary) and `Choose another screenshot`.
- **Too many lines (> 40 detected):** notice on Region Select: "§ 112 lines found. Select the ones you need; analysing all takes about 3 minutes." `Analyse all` becomes a secondary action with the time estimate.
- **Non-Latin text detected:** notice: "§ This text isn't Latin script. TypeTrace currently supports Latin only." Lines flagged with `×` and unselectable.

---

## F. Candidate compare: N-way mode (for Equivalent set)

Screen 5 compares two fonts. The Equivalent set needs 3–6.

- **When:** opened from an Equivalent set result.
- **Layout:** same proof-sheet layout; the left bench stacks one line per font (same baseline origin, same size), each labelled with its name in Commit Mono 10 px uppercase and its residual.
- **Decisive characters grid:** rows = fonts, columns = the 5 disambiguating characters; each cell is the character in that font. Cells that differ most from the row above get the `#E65C00` outline.
- **Ledger (right):** list of the set with residuals; `Keep [font]` primary CTA and `Use whole set as font stack` secondary.

---

## G. Global system states

- **Engine offline / API unreachable:** full-workspace hairline notice: "× TypeTrace engine isn't running." / "Start it with `typetrace serve` and refresh." Commit Mono code line with a `Copy` text link.
- **Request failed:** existing error dialog pattern (2px amber top bar) with the server's error ID and `Retry`.
- **Loading (Result, Compare):** skeleton made of the layout's hairlines with the drafting grid visible, values replaced by `—`. No shimmering gradients.
- **Long analysis:** covered by Screen 3's slow notice; add a `Run in background` text link that returns to Upload and shows a toast when done.

---

## H. Mobile result (read-only, < 768 px)

- **Order:** specimen header and verdict → warnings → code card with `Copy` → evidence canvas in Slider mode (full width, swipe to move the divider) → parameters → candidates.
- **Removed on mobile:** region drawing, microscope, overlay opacity controls, Compare mode (show "Open on a larger screen to compare screenshots").

---

## I. Later screens (after M5/M6)

### I1. Benchmark (`/benchmark`)
- **Purpose:** public proof page for the portfolio.
- **Sections:**
  1. Headline numbers (family top-1, weight/size/spacing accuracy) against baselines (retrieval only, frontier AI models, WhatFontIs) as a flush hairline table.
  2. Accuracy by text length and by size: small multiples (line charts), one per metric.
  3. Failure gallery: grid of 12 worst cases, each showing original, reconstruction and difference, with the cause label.
  4. "Reproduce these numbers": the one command, in a code card.
  5. Method notes: datasets, frozen test set, date and version.
- **Data:** static JSON produced by `typetrace bench report`.

### I2. Developers (`/developers`)
- **Purpose:** install and integrate.
- **Sections:** CLI install and example; REST API endpoint table with example request and response; MCP setup for Claude Code and Cursor (one code card each, with `Copy`); the result JSON schema rendered as a field table (name, type, meaning).
