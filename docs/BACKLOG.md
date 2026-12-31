# Backlog and watch items

Open items, newest first. Each names the test that would settle it.

* **"Edit" (state-short-jpeg, region-00): glyph channel picks Bitcount Grid Single (truth Manrope
  600, 11 px CSS, JPEG q22).** At M7.0 the best font was IBM Plex Sans (also wrong), at M7.1
  Bitcount Grid Single. Hypothesis: the glyph model's augmentation (JPEG q 50-95, downscale
  0.5-0.95) does not cover q22 and 11 px text; clean-render training. Candidate fix:
  degradation-augmented glyph training (heavier JPEG q 15-60, downscale, blur) with the same
  budget. Pre-register as a test in M7.2 or M7.4: retrain on tune-only criteria, compare on
  synth-tune JPEG/downscaled lines (<= 6 chars slice) and this fixture; adopt only if the
  tune slice improves with no tune-wide loss.
* **IBM Plex Sans vs IBM Plex Sans Arabic naming flips** (six pricing-table fixture regions changed
  best candidate at M7.1; outline distance 0.001). Display tie-break preferring the Latin-primary
  family within near-duplicate sets: M7.3 (docs/plans/M7.3.md §2).
* **"Inbox" (mobile-nav/region-01) still wrong-unknown.** Truth: DM Sans 500, 13 px CSS at DPR 3
  (39 px device). Engine answer is right (DM Sans, weight 513, size 39.1, D 0.052, margin to next
  0.386), the glyph channel also ranks DM Sans first. Failure stage: **verdict**, not retrieval or
  fit: the line-embedding similarity of a 5-character, 39 px line is 0.55 and the unknown gate adds
  w (1 - sim) = 5.4, above tau 5.181. The glyph evidence is not used by the unknown gate. Candidate
  fixes (M7.3): a D-veto (best D <= 0.10 never `unknown` through the similarity term alone) and/or
  a glyph-based similarity term in the gate; tested tune-only on simulated-open data.
* Match share fell to 0.560 at M7.1 (cap 0.20): M7.3 revised rule.
* Optional result-model fields (`retrieval_source`, glyph evidence block): not added at M7.1.

## M7.4 diagnosis: DPR 1 real top-1 is 25%
B's web500: DPR 1 in-index top-1 is 25.0% (52 rows, 11 pages) vs 81% at DPR 2. Item: per-stage failure
attribution on those rows (OCR text wrong / retrieval top-10 misses the design / fit picks the wrong design
among retrieved / verdict hides a right answer), with page clustering, plus hinting and size distribution of
those rows. Diagnosis first, no tuning on the rows; eval-only data stays eval-only.

## UI: parity screenshot determinism
Parity screenshots (candidates, result) drift on re-run, including prototype renders (found in the v0.2.0
review: 10 candidates-parity and 17 result-parity images changed, the other parity folders were byte-identical).
Investigate determinism (font load timing, animations, data/time, antialiasing) before relying on them as baselines.

## M7.2c: decoupled colour for weight (not started)
Use the W2 foreground estimate only in the weight fit, not in the coverage map used for family identification;
calibrate the weight correction on `real-calib` under its own pre-registered plan (`REAL_CALIB_PLANS`).
Evidence (M7.2b real check, real-eval only, W2 as a whole-pipeline change): weight exact 0.556 -> 0.608, median
error +18 -> +10, mean error +49 -> +42, family top-1 +3.0 pt [0.0, +6.6], so W2 helped weight a little on real
pages and did not hurt family there, while on synth-tune it cost 4 family lines (0 gained) and fixed 14/92
targets. Light text (<=300) is untestable (4 rows, 1 page).

## Output weight formatting (after M7.3, small)
Round the reported weight to an integer; snap the CSS `font-weight` to the nearest named instance (e.g. 700) when
it lies inside the weight's identifiability range; keep the raw fitted value in the evidence block.
Motivation: the Space returned 719.9 vs 700.0 locally on `mobile-nav` (GPU float differences in the fit).

## Near-duplicate work: containment definition "truth in the candidate list"
Alternative `equivalent_delta` rule: containment counted only over lines whose truth design (or a near-duplicate) is in
the candidate list at all (excludes retrieval/fit misses that no delta can contain). Proposed 2026-12-30 during arm
R2; not used in M7.3.

## Near-duplicate chain (M7.3 report, chain row)
13 of 17 unknown2 lines answered inside the Open Sans / Noto chain are labelled `equivalent_set` (the removed design is not
indexed, so any set claim is wrong). Options: a tighter near-duplicate rule (no chaining beyond the 0.02 cut: complete linkage),
or copy "Latin glyphs identical to ..." for cross-script near-duplicates so the claim is about the Latin outlines only.
