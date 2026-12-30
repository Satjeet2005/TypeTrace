# Phase 1 — Problem map (final)

All numbers come from `research/artifacts/runs/<exp>/metrics.md` (harness `research/eval/run_eval.py`) or the analysis files named in each row. Experiment ids are in `research/EXPERIMENTS.md`.

## 1. Headroom decomposition (brief §9 Q1): "if X were perfect, family top-1 goes from A → B"

**Reading of the oracles:** perfect OCR (+1.3 pt) and a guaranteed candidate set (+0.3 pt) together buy only +1.6 pt of identification: with perfect text and the truth in the candidates, 12.7% of lines still fail. The identification bottleneck is the **ranking stage** (screening, objective, fusion) — not OCR, not retrieval recall. For parameters, OCR is worth +3–6 pt; knowing the file is worth +20 pt of weight (weight = file selection) but only +6 pt of size and +7 pt of tracking (residual size/tracking errors are measurement/objective limits).

Baseline (E0.1): synth-val family top-1 **0.865**, top-5 0.932, weight 0.753, size ±1 CSS 0.822, tracking ±0.01 em 0.757 (DPR given = oracle).

| X made perfect | top-1 A → B | other metrics | source |
|---|---|---|---|
| OCR text (E1.1, n=300) | 0.857 → 0.870 (+1.3, p 0.125, n.s.) | **weight 0.747 → 0.777 (p 0.023); size 0.823 → 0.873 (p 7e-4); tracking 0.760 → 0.817 (p 1e-4)** — OCR errors cost parameters more than identity | runs/oracle_text |
| candidate set (truth forced into the shortlist, + oracle text) (E1.2, n=300) | 0.870 → 0.873 over oracle text (+0.3); **cumulative vs baseline 0.857 → 0.873 (+1.6, p 0.063)** | top-5 0.930 → 0.953 (p 0.016); parameters as oracle text | runs/oracle_family |
| family **and** file (only the true file; parameter ceiling) (E1.3, n=300) | 1.000 by construction | **weight 0.747 → 0.947 (p < 1e-4)**; size ±1 0.823 → 0.887 (p 0.002); tracking 0.760 → 0.827 (p 3e-4); small text weight 0.467 → 0.800 | runs/oracle_file |
| DPR **removed** (realistic: engine guesses DPR) (E1.4, n=300) | 0.857 → 0.853 (p 1.0) | weight and tracking-in-em unchanged; device-px size unchanged (0.823); **CSS size ±1 px 0.823 → 0.217** because the engine falls back to DPR 1 on 296/300 lines (tight synthetic crops carry no image-width cue; real full screenshots do). CSS px is only as right as the DPR guess. | runs/dpr_unknown |
| degradation removed (clean twin of the 293 JPEG/downscaled items, same Chromium flag) (E1.5) | on those 293: **0.846 → 0.894 (+4.8, p 0.004)**; whole val ≈ +1.4 pt | weight 0.710 → 0.795 (p 5e-4); size 0.771 → 0.874 (p < 1e-4); tracking 0.676 → 0.819 (p < 1e-4). JPEG: top-1 +2.9 (n.s.), **size 0.701 → 0.891, tracking 0.642 → 0.832**; downscaled: top-1 0.821 → 0.885 (p 0.013), weight +12 pt | runs/cleantwin |
| renderer matched vs mismatched (E1.6, 7 emulated OS renderers) | pending | | runs/rm_* |

### Failure attribution of the 135 family-wrong val lines (`research/work/p1/attribution.md`)

| cause | lines | share of failures | ceiling gain if fixed |
|---|---|---|---|
| truth fitted but its D is worse than the winner's (objective / optimiser) | 38 | 28% | +3.8 pt |
| **screening drop**: truth family in the shortlist but never refined | 38 | 28% | +3.8 pt |
| fusion overrode a better D (truth had lower D, retrieval prior flipped it) | 29 | 21% | +2.9 pt (fusion nets +1.8 pt overall, so not free) |
| retrieval miss (truth not in the shortlist) | 28 | 21% | +2.8 pt |
| no answer | 2 | 1% | |

OCR is wrong on 16% of failing lines vs 14% of correct lines: OCR is *not* a major driver of family errors (the oracle-text run will quantify). By slice, small text (≤ 24 device px, 41% wrong) fails mostly at retrieval (16) and screening (13); 1–3-char strings fail at retrieval (14), fusion (14) and screening (12).

## 2. Weight anatomy (brief §9 Q4) — E1.7, `research/work/p1/weight_anatomy.md`

- 49% of weight errors are on lines whose family is already wrong. Given the right family, weight exact is 85.4%.
- Family-correct weight errors are **one-sided: 90 of 98 predict too heavy**; 53% are one step, 25% two or more steps, 9% italic/upright, 13.5% are same-weight swaps inside an identical-outline group (a metric artifact of `pred_file == font_file`).
- Renderer bias (FreeType vs Chromium at the true parameters, 210 clean lines): **−0.5% ink** (≈ −0.03 of one weight step). The brief's "thin weights render lighter in FreeType" does **not** hold on Chromium-Linux data.
- **Colour estimation** (2-means puts the text colour inside anti-aliased edges) makes observed text look heavier: +13.6% ink at ≤ 16 device px (0.85 of a weight step), +7.5% at 16–24 px.
- **Search, not scoring, decides weight**: only one file per family reaches refinement; in 0 of 73 static weight errors did the true file reach refinement; replaying screening reproduces the wrong pick 72/73; a per-weight fine size fit picks the true file in 81% of those lines. With size/tracking at truth, the true weight beats ±1 step on 97% of clean lines.
- Weight–size trade-off: Spearman(weight error, size error) = −0.38 (p = 1e-4) on family-correct weight-wrong lines.
- Weight error given the right family vs device px: ≤ 16: 46%; 16–24: 20%; 24–40: 22%; 40–64: 12%; > 64: 12%. Thin/light truth: 27%.

**Answer to Q4 (provisional):** weight is mainly a *search* problem (screening keeps one file per family), secondarily a *measurement* problem (colour estimation at small sizes), not a renderer or embedding problem on this data.

## 3. Renderer mismatch (brief §9 Q2) — E1.6

Proxy renders: real Chromium renders of 120 clean hinting-none val items, re-rendered with Chromium `full` hinting, or with image-level emulations of other OS pipelines (gamma 1.8 coverage, lighter gamma, CSS text-stroke stem darkening, ClearType-style RGB sub-pixel fold, mac-like and win-like combinations). Validity limit: these are *emulations*, not real CoreText/DirectWrite captures. Paired vs the baseline on the same 120 ids (exact McNemar):

| variant | top-1 base → var | weight | size ±1 | tracking ±0.01 em |
|---|---|---|---|---|
| Chromium `full` hinting | 0.875 → 0.892 (p 0.69) | 0.775 → 0.733 (p 0.23) | 0.808 → 0.783 | **0.792 → 0.642 (p 0.0009)** |
| gamma 1.8 (heavier AA) | 0.875 → 0.867 (p 1.0) | **0.775 → 0.700 (p 0.049)** | 0.808 → 0.792 | **0.792 → 0.700 (p 0.027)** |
| **stem darkening 0.5 device px** (CSS text-stroke; macOS font-smoothing-like dilation) | **0.875 → 0.808 (p 0.039)** | **0.775 → 0.575 (p < 1e-4)** | **0.808 → 0.692 (p 0.003)** | **0.792 → 0.567 (p < 1e-4)** |
| ClearType-like RGB sub-pixel fold | 0.875 → 0.883 (p 1.0) | 0.775 → 0.767 (p 1.0) | 0.808 → 0.817 | 0.792 → 0.792 |
| **mac_like** (stem darkening 0.4 device px + gamma 1.8) | **0.875 → 0.767 (p 0.001)**; top-5 0.942 → 0.867 (p 0.012) | **0.775 → 0.500 (p < 1e-4)** | **0.808 → 0.650 (p 3e-4)** | **0.792 → 0.517 (p < 1e-4)** |
| win_like (full hinting + RGB sub-pixel fold) | 0.875 → 0.883 (p 1.0) | 0.775 → 0.708 (p 0.077) | 0.808 → 0.775 (p 0.29) | **0.792 → 0.683 (p 0.011)** |
| lighter gamma (alpha^1.45) | 0.875 → 0.908 (p 0.22) | 0.775 → 0.758 (p 0.79) | 0.808 → 0.817 | 0.792 → 0.775 |

**Answer to Q2 (proxy evidence):** the 0.865–0.886 synthetic number is *not* the real-world number for Apple-rendered screenshots. Under a macOS-like emulation (dilation + gamma) identification drops ~11 pt and weight ~28 pt; Windows-like (hinting + ClearType fringes) leaves identification intact but costs ~11 pt of tracking. Darkening (dilation) is the damaging ingredient; lightening and colour fringes are harmless. Caveat: emulations, not real CoreText/DirectWrite captures — Phase 4 should confirm with real captures if possible.

Reading so far: sub-pixel colour fringes are harmless (preprocess absorbs them); gamma and full hinting cost weight/tracking; **stem darkening (the macOS-style dilation) breaks every parameter and costs 6.7 pt of identification**. ~31% of Google Fonts views render on Apple devices (C1), so this is plausibly the largest hidden real-world error term for parameters.

## 4. Open set (E0.2) — `research/artifacts/runs/openset/metrics.md`

| metric (synth-unknown, 300 lines, 30 held-out families) | value |
|---|---|
| correct "unknown" (not in library) | 0.553 [0.497, 0.609] |
| **false `match`** | **0.053 (16 / 300)** |
| approximate / equivalent_set | 0.390 / 0.003 |
| nearest open alternative D median / p90 | 1.197 / 1.887 |

The 16 false matches concentrate on near-identical designs: Inter Tight → Inter (same outlines, different default spacing; 3 lines), Instrument Sans → DM Sans / Mona Sans (3), Lakki Reddy → Irish Grover (3), Chathura → Abel (2), Jomolhari → Scheherazade New (2), plus singles. Some of these may be honest "same Latin design" answers that the exact-hash equivalence misses (brief §3 known gap). Real-world implication: if roughly half of real queries are out-of-index (see §5), `match` precision falls from 0.992 (in-index) to an ESTIMATED ~0.9 (0.5·0.616·0.992 / (0.5·0.616 + 0.5·0.053)).

## 5. Coverage study (brief §9 Q3) — `research/work/p1/coverage/coverage_study.md` (5 web-research lanes, each fact-checked by an independent agent; 298 sources in `research/sources.md`)

All shares below are ESTIMATES built from cited usage data (HTTP Archive / Web Almanac 2025, Fonts on the Web 2026, Web Aloha top-1,000 rendered-font study 2026, Google Fonts view stats, StatCounter, Lazyweb design-system audit); the arithmetic is in the lane files.

| quantity (scenario S1 = single-line UI screenshots, 70% web / 30% app) | estimate |
|---|---|
| queries whose font is in our index today | **41% (28–54%)** |
| coverage failure (font not in index) | **59% (46–72%)** |
| in-index misidentification as share of all queries (0.41 × 13.5%) | 5.5% (3.8–7.2%) |
| coverage failure ÷ misidentification | **~11× (6–19×)**; still ~4× if real-world in-index error were 35% |
| in-index share at which coverage would stop dominating | ≥ 88% |
| end-to-end exact verified family today | ~36% (24–46%) |
| whole font-ID market incl. logos/posters/photos (out of scope) in-index | ~25% (13–39%) |

Composition: web text ≈ 46% in index / 15% other open / 14% proprietary OS / 24% commercial-brand; app/OS text ≈ 30% / 11% / 34% / 26%. On the top-1,000 homepages (measured, n = 511) only 29% of body text is in our corpus; 39% is commercial/brand (137 of 157 such families used by a single site).
Corpus selection beats size: our index covers ~65% of Latin Google Fonts views; 13 of the top-30 Latin GF families are missing (Google Sans 11% of views, Arimo, Roboto Condensed, Oswald, Noto Sans, Raleway, Nunito Sans, Roboto Slab, Ubuntu, …). Adding the top-100 missing families → 94% of GF views (+12–14 pp of S1 queries).

Route potential (S1, overlapping, ESTIMATES): add Google Fonts +14 pp verified-exact; URL/CSS mode +12.5 pp exact names (+ DOM-exact CSS on ~31%); browser extension +9.5 pp; user-owned fonts on device +15 pp verified (legal review); names-only catalogue API +33 pp top-5 names (no proof); metric clones 3.7 pp layout-exact alternative; fingerprint protocol 0 at launch, +2–6 pp at 15–40% opt-in. Verified-exact ceiling after routes ≈ 55% (69% with user-owned fonts); the rest must be exact naming + honest measured free alternatives.

Tool landscape: no image-based tool measures size/tracking, gives calibrated confidence or verifies by re-rendering; WhatFontIs is the naming bar (vendor-reported 92% top-1 on clean words, 88% on 60k realistic scenes). VLMs remain weak namers in late 2026 (vendor-run WhatFontIs set: 12–21% top-1). About half of real renders are on Apple/Windows devices (31% of GF views on Apple, 19% Windows), so the renderer-environment question is real.

## 6. Ranked error sources by recoverable headroom

1. **Coverage** (font not in the index) — likely dominant for real queries (§5); in-index misidentification is 13.5% of in-index queries.
2. **Screening bottleneck** (one file per family refined; truth family dropped before refinement): 28% of family errors + most static weight errors.
3. **Objective/optimiser** (truth D worse): 28% of family errors; median gap 0.116 D.
4. **Fusion** overriding better D: 21% of family errors.
5. **Retrieval misses**: 21% of family errors, concentrated in small text and short strings.
6. **Colour/coverage estimation** at small sizes (weight + size bias).
7. **Open-set calibration**: 5.3% false `match` on held-out families (near-duplicates).
8. **Rendering environment** (E1.6): macOS-like darkening costs −11 pt identification and −28 pt weight on emulated renders; ~half of real renders are on Apple/Windows.
9. **Degradation** (E1.5): +4.8 pt identification on degraded lines if removed; JPEG mainly costs size/tracking (+19 pt each).
10. **DPR** (E1.4): no identification cost, but CSS size is only as good as the DPR guess (0.823 → 0.217 when the guess falls back to 1).
11. OCR (E1.1): +1.3 pt identification (n.s.), +3–6 pt parameters.
