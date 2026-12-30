> **Provenance.** This report is the output of an **overnight autonomous research run** (branch
> `research/deep`, 2026-12-28/29): an AI agent working unattended from a written brief, with a pre-registered
> experiment table, and no review while it ran. Treat it as a well-instrumented set of hypotheses and
> measurements, not as settled results. Every number here is on **synthetic** data (Chromium renders of
> indexed fonts); the real-web check came later (see the README results and `docs/reports/real-web-eval.md`).
> The research branch itself is not part of the published repository; the documents this report cites are
> copied next to it in `docs/research/`, so the relative links below work. Code paths such as
> `research/proto/...` or `research/work/...` point at that unpublished branch.
>
> **What came of it.** Adopted and measured in the project: the deskew fix (M7.0) and the glyph channel
> (M7.1). Still open: weight search and colour-aware weight (M7.2), multi-line consensus (SL-09), corpus
> expansion, verdict honesty (M7.3), URL/CSS context (M8).
>
> **Experiments that matter** (ids in [EXPERIMENTS.md](EXPERIMENTS.md), results in [04_results.md](04_results.md)):
>
> | experiment | question | what it led to |
> |---|---|---|
> | E0.1, E0.2 | baseline and open-set baseline of v0.1 | the numbers everything is compared with |
> | E1.4 | cost of not knowing the DPR | DPR hypotheses and the DPR guess in the API |
> | E1.6 | renderer mismatch (macOS/Windows-like text) | the rendering-profile section, and the open weight/size loss on non-Linux text |
> | E3.SL-02 | spurious deskew hurts short strings | M7.0: deskew `confident`/`off` |
> | E3.Q6, E4.1, E4.4 | per-glyph CNN as a second channel; ablation | M7.1 glyph channel |
> | E3.SL-04 | colour saturation biases weight on small text | M7.2 candidate |
> | E3.SL-05 | add the top missing Google Fonts without retraining | the corpus-expansion list |
> | E3.SL-09 | multi-line consensus | SL-09 (open) |
>
> Supporting documents: [00_baseline](00_baseline.md) · [01_problem_map](01_problem_map.md) ·
> [02_redteam](02_redteam.md) · [03_solution](03_solution.md).

---

# TypeTrace deep research: final report

Branch `research/deep`, 2026-12-28/29. Every number cites an `EXPERIMENTS.md` id or a file. "val" =
synth-val (1,000 Chromium-rendered lines of indexed families); "open set" = synth-unknown (300 lines,
30 held-out families). The synth-test split was never read. Intervals are Wilson 95%; paired deltas
use the exact McNemar test.

## 1. Executive summary

**The recommendation in five sentences:**

1. Keep TypeTrace's render → fit → verify core, and change what feeds it.
2. Clean the input by switching off the spurious deskew (the skew estimator rotates 26% of
   perfectly level lines), and add a small per-glyph CNN as
   a second retrieval-and-ranking channel. Together these lift synthetic family identification from
   86.5% to 90.3%, and small text from 59% to 76%.
3. Model the rendering environment as a fitted nuisance, not a default. In an emulation, a
   stem-dilation template chosen by lower D recovers about half of the weight loss and most of the size loss on macOS-like
   renders. That emulation used the same dilation as its generator, so it is an upper bound until
   the dilation is estimated per line.
4. Put a context and coverage layer in front of the engine: URL/CSS mode, a browser extension,
   user-owned fonts fitted on device, and descriptor-based name hints. An estimated ~59% of real
   UI-screenshot fonts are not in our 298-family index, and coverage misses outnumber misidentifications
   about 11 to 1.
5. Keep the verdict honest about that coverage gap. Recalibrate the unknown gate, and answer
   out-of-library fonts with "probably X, unverified" plus a measured closest free alternative.

**Headline numbers** (prototype = no-deskew + glyph injection + glyph rerank, added through plugins;
no `typetrace/` edits; `04_results.md`):

| metric | v0.1 | prototype v0.2 | paired test |
|---|---|---|---|
| synth-val family top-1 (n = 1,000) | 0.865 [0.842, 0.885] | **0.903 [0.883, 0.920]** | +55 / −17, p < 0.0001 |
| synth-val family top-5 | 0.932 | **0.962** | +34 / −4, p < 0.0001 |
| small text ≤ 24 device px (n = 100) | 0.590 [0.492, 0.681] | **0.760 [0.668, 0.833]** | +18 / −1, p 0.0001 |
| 1–3-character strings (n = 144) | 0.653 [0.572, 0.726] | **0.757 [0.681, 0.820]** | +20 / −5, p 0.004 |
| weight exact / size ±1 CSS / tracking ±0.01 em (all lines)¹ | 0.753 / 0.822 / 0.757 | **0.770 / 0.840 / 0.778** | p 0.036 / 0.022 / 0.011 |
| `match` share (precision) | 0.616 (0.992) | **0.648 (0.994)** | |
| open-set false `match` (n = 300) | 0.053 | **0.050** | 16 → 15 lines |
| open-set correct `unknown` | 0.553 [0.497, 0.609] | 0.513 [0.457, 0.569] | lost 18 / gained 6, p 0.023 (deskew fix shifts the gate; recalibrate) |
| macOS-like render, emulated (n = 120): top-1 / weight / size | 0.767 / 0.500 / 0.650 | **0.825 / 0.642 / 0.775** (dilation zoo; dilation = generator's stroke, so an upper bound) | p 0.016 / < 0.0001 / 0.0007 |
| paid-font proxy: naming held-out designs from descriptors only (n = 300) | no route | **top-5 0.753 [0.702, 0.799]**, top-1 0.537 | E3.SL-12r |

¹ All-lines per-line metrics. The identifiable-only gate values are 0.827 / 0.782 (v0.1, E0.1)
and 0.842 / 0.794 (prototype) for size / tracking (`metrics.md` of each run).

All accuracy numbers are on synthetic Chromium renders of indexed Google Fonts families. Real-world
accuracy needs a real labelled capture set, which needs the owner's permission (Q8). The
macOS-like row is an emulation. An independent verifier re-derived every prototype number above from the stored per-line results
and found them exact. The paid-font proxy row was fact-checked against its output file but not
re-derived. A 12-line re-run was deterministic. Its corrections are applied here
(`04_results.md` §7).

## 2. Answers to the brief's §9 questions

### Q1. Where is the headroom?

Oracle decomposition on val (E1.1–E1.6, n = 300 for the oracle rows; `01_problem_map.md` §1):

| oracle (cumulative where stated) | family top-1 | parameters |
|---|---|---|
| baseline (same 300 ids) | 0.857 | weight 0.747, size 0.823, tracking 0.760 |
| + perfect OCR text (E1.1) | 0.870 (p 0.125) | weight +3.0 (p 0.023), size +5.0 (p 0.0007), tracking +5.7 (p 0.0001) |
| + truth family forced into the candidates (E1.2) | 0.873 (p 0.063); top-5 +2.3 (p 0.016) | ≈ unchanged (weight 0.777, size 0.877, tracking 0.817) |
| truth file forced (E1.3, parameter ceiling) | n/a | weight 0.947, size 0.887, tracking 0.827 |
| clean twin of every degraded line (E1.5, 293 lines) | 0.846 → 0.894 (p 0.004) | weight +8.5, size +10.3, tracking +14.3 |
| matched vs macOS-like render (E1.6, 120 ids) | 0.875 → 0.767 (p 0.001) | weight 0.775 → 0.500 |
| DPR known vs guessed (E1.4) | 0.857 → 0.853 | CSS size 0.823 → 0.217 (device-px size unchanged) |

Where the 135 val failures come from (`research/work/p1/attribution.md`):

- the truth renders with a worse D (objective or optimiser): 28%;
- the truth family is dropped at screening: 28%;
- fusion overrides a better D: 21%;
- retrieval miss: 21%.

OCR is involved in about 15% of them.

**Which single fix buys the most?**

- Inside the index on synthetic data, the most a single *measured* fix buys is the **glyph-level
  channel** (E3.Q6, +2.2 pt fused, p 0.0005). Next is the **deskew bug fix** (E3.SL-02,
  +1.6 pt whole-val, +6.1 pt on the affected lines). Combined in the prototype they give +3.8 pt
  (0.865 → 0.903, E4.1). In the ablation, the glyph rerank carries most of the glyph gain (E4.4).
- For parameters, the biggest lever is the **weight search**: the true static file reached
  refinement in 0 of 73 static-weight errors, and a per-weight fine fit picks it 81% of the time
  (E1.7). The test for it (SL-01) was not run.
- For real users, the largest headroom is **outside the index**: coverage misses are about 11×
  more frequent than misidentifications (Q3).

### Q2. Is 88.6% the right number?

No. It is the synth-tune number for Chromium-Linux renders with the true DPR given.

- On val, the same engine scores 0.865 [0.842, 0.885] (E0.1).
- We built a renderer-variant harness (`research/eval/make_variants.py`, 9 variants) that
  re-renders the same val strings with emulated macOS, Windows, gamma, hinting and sub-pixel
  settings (E1.6, 120 ids):
  - **mac_like** (stem darkening + gamma 1.8): top-1 0.875 → 0.767 (p 0.001), weight
    0.775 → 0.500, size 0.808 → 0.650, tracking 0.792 → 0.517.
  - **win_like** and **hint_full** cost 11 to 15 pt of tracking.
  - **subpixel_rgb** and **gamma_light** are harmless.
- When DPR is not given, CSS size accuracy falls from 0.823 to 0.217, because the engine guesses
  DPR 1 on 296/300 lines (E1.4).
- About half of real renders happen on Apple or Windows devices (coverage study), so the real
  number is lower than 88.6%. How much lower needs real captures (Q8). The prototype partly closes
  the gap (`04_results.md` §4).

### Q3. Coverage vs accuracy

**Coverage dominates.** For single-line UI screenshots (70% web / 30% app), an estimated 41%
(28–54%) of queries use a font that is in our index. A font missing from the index causes about
11× (6–19×) as many failures as an in-index misidentification. Coverage would stop dominating only
if 88% or more of queries were in the index (`01_problem_map.md` §5; estimates built from HTTP
Archive / Web Almanac, Google Fonts statistics and a top-1,000 rendered-font study; 298 sources in
`sources.md`).

The research priority therefore flips:

- context routes (URL/CSS, extension, user fonts);
- corpus selection: 13 of the top-30 Latin Google Fonts families are missing, and adding the
  top-100 missing families gives an estimated +12–14 pp;
- honest open-set behaviour.

All three come before more in-index accuracy.

### Q4. Is weight a family problem or a measurement problem?

Mostly neither the embedding nor the renderer: it is the **search**, plus a **colour-measurement
bias** at small sizes (E1.7).

- 49% of weight errors occur on lines where the family is also wrong. These are identity errors,
  not weight errors.
- On family-correct lines, 90 of 98 errors predict too heavy.
- The renderer's ink bias is −0.5% (about 0.03 of a weight step), which refutes brief §4.2's
  renderer hypothesis.
- k-means colour endpoints add +13.6% ink at ≤ 16 device px.
- Only one file per family is refined: the true static file reached refinement in 0 of 73
  static-weight errors.
- On macOS-like input, stroke darkening dominates (weight 0.775 → 0.500, E1.6). Dilating the
  template recovers part of it:
  - always dilating: +14.2 pt, but it hurts clean tracking (E3.SL-10);
  - min-D selection at engine level: +10.8 (E3.SL-10);
  - min-D selection inside the prototype: +14.2 (E4.3).

  All of these are upper bounds, because the dilation equals the emulation's stroke.

A physically modelled stroke measurement (SL-04 colour endpoint) was designed but not run. The
evidence says weight needs the search fix and environment modelling first.

### Q5. Degrade the template, not the input?

**Neither buys much. The real JPEG problem is search** (E3.SL-07: offline, 299 degraded
synth-tune lines; truth vs 6 neighbours and 2 wrong-family candidates under each observation
model, scored with the production renderer and objective).

- **Forward-modelling the degradation:** the file's own JPEG tables, or the resampling kernel.
  Truth-beats-all-neighbours improves by only +4 lines on JPEG (p 0.125) and +4 on downscale
  (p 0.50). Killed.
- **Restoring the input:** non-local-means denoising, cubic upsampling. +1 on JPEG and +6 on
  downscale (p 0.31).
- **Clean-twin ceiling:** +2 on JPEG but +18 on downscale (p 0.0005). So downscaled input has
  likelihood headroom that neither approach recovers.
- **JPEG:** on 17 of 22 size-wrong JPEG lines, the truth already has the lower D. The engine's size
  is too large on all 22. JPEG's size loss (E1.5: size 0.701 → 0.891 with clean twins) is a search
  and seed problem, not a likelihood problem.
- The DQT-table JPEG parser is exact (290/290). It is useful for **calibrated ranges**: a JPEG class
  term lifts tracking-range containment by +19.7 pt on q < 80 (E3.SL-03 b).

### Q6. Glyph-level vs line-level

**Yes. The glyph level wins, most clearly where the line level is weakest** (E3.Q6). A 3.7M-parameter
CNN embeds every OCR character box, is trained only on FreeType renders of the 298 indexed families,
and sums its scores over the line.

- Glyph-only top-1 is 0.887, against 0.847 for line-level DINOv2 + LoRA retrieval (+4.0, p 0.0005).
- On 1–3-character strings: 0.764 vs 0.604 (+16.0, p 0.0006).
- At ≤ 24 device px: 0.700 vs 0.600 (+10.0, p 0.064).
- Glyph top-10 is 0.979.
- Fused into the engine's ranking (λ tuned on synth-tune), it lifts top-1 from 0.865 to 0.887
  (+30 / −8, p 0.0005).
- It is right on 72 of the 135 baseline failures.
- It is more robust to the macOS-like render: glyph-only 0.825 on mac_like, vs the engine's 0.767
  (Phase 4 data, `research/artifacts/proto/glyph_mac_like.parquet`; E3.Q6 itself did not test
  renderer mismatch).

Decorative fonts: in the full prototype the display/handwriting slice is unchanged (0.928 → 0.928,
n = 125), because line-level retrieval already handles it well. The glyph gains land on small text
and short strings (`04_results.md` §2).

### Q7. More evidence per query

**Not measured.** SL-09 (multi-line consensus and an active second crop) was not run because of the
outage. Indirect evidence:

- Accuracy rises steeply with the amount of text. In v0.1, family top-1 is 0.653 for 1–3
  characters, 0.893 for 4–6 and 0.918 for 7–15, then plateaus (0.886 for 16+; `baseline`).
- The glyph model's gain comes from summing evidence over glyphs.
- More lines in the same font would add more glyphs. The glyph aggregator is the natural way to
  pool them, since it is already a sum over boxes.

We recommend designing the product to ask for a second crop or the page URL when the verdict is
`approximate` or `unknown`. That costs nothing to build ahead of the measurement. SL-09 is the
first experiment to run next.

### Q8. Synthetic-to-real gap

**The Playwright capture plan is sound, if three conditions hold:**

1. It checks `document.fonts` together with the computed `font-family` stack, to know which face
   actually loaded, because fallbacks are silent.
2. It records the browser's rendering profile (OS, hinting flag, DPR).
3. It screenshots the element, not the page.

**Its biases:**

- Chromium-Linux rendering unless it runs on real macOS or Windows hosts (Q2 says this matters).
- Popular-site and Latin-only skew.
- Heavy commercial-font share: 39% of body text on the top-1,000 homepages (coverage study). That
  makes it a good open-set and paid-font benchmark, but it tests in-index accuracy only on the
  ~29% in-corpus share.
- Fragile CSS-to-pixel mapping for `letter-spacing: normal`, `font-synthesis` and variable-axis
  defaults.

Legal requirements: robots.txt and ToS, evaluation only, no redistribution of captures or of
commercial font files.

We did not crawl, because that needs the owner's OK ("Needs user" in `STATE.md`). This run built
the emulated renderer-variant harness, which is the cheap half of the answer.

### Q9. What would a radically different system look like?

Starting from zero with today's tools, we would build **context first, a glyph-shape latent
space second, and render-verify last**:

1. **Context first.** When the pixels came from a web page, a design file or the user's own
   machine, the name and the CSS are already written down. Reading them is exact (URL/extension
   routes, §4).
2. **A per-glyph shape latent space as the identity layer.** One frozen encoder maps glyphs from
   any font file and glyphs cropped from any screenshot into the same space. A font becomes a set
   of per-character descriptors computed once from its file, by us, by a catalogue, by a foundry,
   or on the user's machine. Search then works over any gallery, including fonts whose files we
   never hold.
   - Our glyph model is a first instance: trained on 298 families, it already beats the line
     model (Q6).
   - The fingerprint proxy (E3.SL-12r, §4) tests whether it names fonts it has never seen from
     descriptors alone.
3. **Render-verify only where we hold the outlines** (open fonts, user-owned fonts on device),
   with the rendering environment (dilation, gamma, hinting, DPR) as fitted nuisance parameters.
   This is TypeTrace's existing loop, and it is the only part that can prove an answer and
   measure size and tracking.

**Paths we rejected, with evidence:**

- **Outline inverse rendering** (reconstructing glyph vectors, L7A-5): dominated by zero-shot
  enrolment of glyph prototypes from files (red team).
- **A differentiable rasteriser in the loop** (L2B-5): killed by the red team. It would cost
  40–50 h for a ceiling of about +0.5 pt. It conflicts with the HarfBuzz + FreeType render rule
  and with GPU determinism. Most failures are screening and identity failures, not optimiser
  precision (Q1 attribution).
- **A VLM as identifier**: 12–21% naming in the coverage study, no verification.

## 3. The architecture, and why it beats the alternatives

Full design with diagram: `03_solution.md`. Measured prototype: `04_results.md`.

**TypeTrace v0.2 keeps the render → fit → verify core and changes what feeds it.**

| layer | v0.2 change | evidence | state |
|---|---|---|---|
| L0 context and coverage router (product) | URL/CSS mode, extension, user-owned fonts fitted on device, names-only hints | coverage dominates (Q3) | design |
| L1 input hygiene | switch off spurious deskew (a much higher threshold, or deskew only on a confident angle); robust colour endpoints at small sizes; DPR prior | E3.SL-02 (+1.6 pt val); E1.7; E1.4 | deskew **prototyped** |
| L2 two-channel retrieval | line DINOv2 + LoRA **plus** a per-glyph CNN; glyph top-2 injected into refinement | E3.Q6; E4.4 | **prototyped** |
| L3 fit | unchanged analysis-by-synthesis; stem dilation as an environment nuisance | E3.SL-10; E4.3 | dilation prototyped; selection open |
| L4 ranking | `fused = D + α·sim gap + λ·glyph penalty`; next: conditional logit | E3.Q6; E3.SL-08 (a) non-Noto +10 (p 0.021) | glyph term **prototyped** |
| L5 verdict | calibrated ranges (physics-scaled widths + JPEG class term for tracking); OOD gate on top_sim; near-duplicate handling | E3.SL-03 (a, b); E3.SL-08 (b, c) killed as specified | offline |
| L6 output | `unknown` → closest open alternative **plus** a descriptor-based name hint ("probably X, unverified") | E3.SL-12r (top-5 0.753 on held-out designs) | proxy-tested |

**Measured prototype (L1 + L2 + L4) on synth-val:** family top-1 rises from 0.865 to 0.903
(p < 0.0001), and from 0.590 to 0.760 on ≤ 24 device px text. The other numbers are in §1 and
`04_results.md`.

**Why it beats the alternatives:**

- **Not a bigger line model.** Line retrieval is already at R@10 96.6%, and ideas in that family
  draw on the same failure lines. The glyph channel is new evidence: it is right on 72 of the 135
  failures (E3.Q6).
- **Not a VLM or end-to-end regressor.** Those score 12–21% on naming, cannot verify, and are
  barred from `typetrace/` by invariant 7.
- **Not classification-only.** It gives no parameters or evidence, and its coverage edge comes
  from indexing commercial fonts. v0.2 gets naming coverage through context and descriptors
  instead.
- **Not input restoration or template degradation.** Both were tested and buy almost nothing
  (E3.SL-07).
- **Not a default "Mac" renderer.** It hurts clean input (E3.SL-10).

**Ideas that died, and why (`02_ideas.md` §3, `02_redteam.md`, Phase 3):**

- Differentiable joint refinement: about +0.3 pt for 45 h, and in conflict with the render rule.
- Outline inverse rendering: dominated by zero-shot glyph enrolment.
- VLM tie-breaker: kept only as an explainer, never for reranking.
- DPR lattice posterior: replaced by metadata and asking the user.
- Free-match verdict: its own kill fired (width already within ±2% on 91%).
- System-font specialist, and names-only catalogue as a retriever: kept as product routes, not
  engine cards.
- In Phase 3, three arms were killed by their pre-registered rules:
  - the OOD-calibrated verdict: precision 0.901 < 0.93 (E3.SL-08 b);
  - near-duplicate sets: containment 0.859 < 0.97 (E3.SL-08 c);
  - template degradation for JPEG and downscale (E3.SL-07).
- The weight-interval rule failed on containment (0.808 < 0.88, E3.SL-03 c).

Six shortlisted tests did not run because of the usage-limit outage: SL-01, SL-04, SL-05, SL-06,
SL-09 and SL-12 in full. That is no evidence against them. SL-01 (weight search) and SL-09
(multi-line consensus) are the first experiments to run next.

## 4. Paid-font strategy

All coverage figures are estimates for scenario S1 from the coverage study (`01_problem_map.md`
§5). They overlap and do not add.

| route | what it gives | coverage estimate | legal position | status |
|---|---|---|---|---|
| URL / CSS mode ("paste the page URL") | exact family name + DOM-exact CSS for web text | +12.5 pp exact names (DOM-exact CSS on ~31%) | reads public pages the user points at; respect robots/ToS; no font files kept | design |
| Browser extension | screenshot + computed style + `document.fonts` on any page | +9.5 pp | runs in the user's browser on pages they view | design |
| User-owned fonts (Local Font Access API, OS font dirs, Adobe Fonts sync) | **verified** answers for commercial fonts the user licenses; fit runs on device, files never leave it | +15 pp verified | needs legal review of EULA terms for analysis use; no indexing or redistribution | design; **needs user decision** |
| Names-only catalogue API (WhatFontIs-class) | a name hint for commercial fonts, plainly labelled unverified | +33 pp top-5 names (no proof) | needs a paid API key and ToS review | **needs user decision** (money + keys) |
| Fingerprint protocol (per-glyph descriptors from a frozen encoder, computed by foundries / catalogues / the user's machine) | naming without outlines; foundries opt in by publishing descriptors | 0 at launch, +2–6 pp at 15–40% opt-in (estimate) | descriptors are not the font software; needs foundry agreements and a non-invertibility argument | **proxy-tested** (E3.SL-12r, below) |
| Metric-compatible clones (Arimo for Arial, Liberation, etc.) | layout-exact free alternative | 3.7 pp | open licences | ready (corpus addition) |
| Verified closest free alternative | measured D + CSS for the nearest open design | every out-of-index query | none | in v0.1 (`approximate` / `unknown`) |

**Fingerprint-protocol proxy (E3.SL-12r).** We treated the 30 held-out open families as "paid": their files are never trained on and never
indexed. With the **frozen** glyph encoder from E3.Q6, we computed per-glyph descriptors from their
files: 158 instances, 12,481 prototypes. We put them in a separate proxy gallery alongside the 265
indexed designs (298 families in 265 equivalence groups). We then named the 300 synth-unknown screenshots from their OCR glyph boxes alone.

**Results:**

- The exact held-out family is top-1 for **0.537 [0.480, 0.592]** of lines and top-5 for
  **0.753 [0.702, 0.799]** (top-10 0.840).
- Counting the Noto Sans script variants as one Latin design: 0.553 / 0.800.
- Misses are mostly near-duplicates already in the index: Inter Tight → Inter (13 of 16 lines),
  Instrument Sans → Work Sans / DM Sans, Jomolhari → Scheherazade New, Lakki Reddy → Irish Grover.
- Adding the 30 descriptor sets did not hurt in-index queries: val glyph-only top-1 stayed at 0.887,
  and no val line was taken by a proxy family.

**Validity limits:**

- The gallery has 295 designs. A real catalogue has 10⁴–10⁵, and crowding at that scale is
  untested.
- The descriptors come from the same files that rendered the queries. That is realistic for foundry
  opt-in, but optimistic for "similar-looking" fonts.
- All renders are synthetic Chromium.

The route is technically plausible as a **naming** layer: a top-5 shortlist for 3 in 4 queries,
without any outlines. It cannot verify parameters, because verification needs the outlines.

**Non-invertibility is argued, not proven.** A 128-d vector per glyph at 48 px loses the outline
detail that matters for redistribution. But a model inversion attack was not tested.

**Legal plausibility:** descriptors are derived measurements, not font software. Foundries would
still need to agree, because the descriptors are computed from their files.

**What needs the user's decision:**

1. Whether to sign up for, and pay for, a names-only catalogue API.
2. Whether to pursue user-owned-font fitting (EULA review).
3. Whether to allow a public-web capture crawl for a real evaluation set.
4. Whether to approach foundries about descriptor opt-in.

## 5. Integration plan

Staged as milestones after M6, each with an acceptance gate. Gates are measured on synth-val
(tuning on synth-tune only). The frozen synth-test run happens once, at the end of M7.3. Effort is
for one engineer with this repo's tooling.

| milestone | delivers | acceptance gate | effort | risks |
|---|---|---|---|---|
| **M7.0 hygiene** | deskew off by default for screenshots (or only when the angle estimate is confident; measured arm = off), wire `ingest.deskew_threshold_deg` through (today ignored but equal to the 0.5° default), recalibrate `unknown_max_score` on synth-tune, regression test that level lines are never rotated; changing the CLAUDE.md "deskew only if > 0.5°" rule needs the owner's OK | val top-1 ≥ 0.875 and 1–3-char slice ≥ +5 pt vs v0.1 (prototype: E3.SL-02 0.881) | 0.5 day | none known; real screenshots are level, so the fix only removes harm |
| **M7.1 glyph channel** | `typetrace/index/glyph.py` (3.7M CNN, prototypes built by `index build`), glyph scores per OCR box, injection of the top-2 designs into refinement (`fusion.refine_retrieval_top = 3`), `λ · glyph_penalty` in `verdict/fusion.py`; config keys `glyph.*` | val top-1 ≥ prototype − 1 pt; open-set false match not above v0.1 + 1 pt; p50 latency +≤ 25% | 4–6 days (training script exists: `research/work/p3/q6_glyph/train.py`) | glyph model trained on FreeType renders only; needs a real-capture check (Q8) |
| **M7.2 weight search + colour** | refine the best file per weight (static families) or a weight sweep (variable); robust colour endpoints at ≤ 16 device px (SL-01, SL-04 designs) | weight exact ≥ 0.85 on val (v0.1 0.753; file-oracle ceiling 0.947) without top-1 loss | 3–5 days + ~400 line-evals per test | latency: more refinements per line |
| **M7.3 verdict honesty** | near-duplicate equivalence sets, simulated-OOD calibration of the unknown gate, calibrated ranges (SL-08, SL-03) | open-set false match ≤ 2% at in-index match precision ≥ 0.98; range containment ≥ 0.90 per bucket | 3–4 days | depends on a near-duplicate definition that does not hide real errors |
| **M7.4 environment** | stem-dilation / tone nuisance in the fit with a per-line estimate (full SL-10), DPR prior from image width and context | mac_like weight ≥ 0.70 with clean no-harm (≤ −2/120 on every metric); DPR-unknown CSS size ≥ 0.70 | 5–8 days | emulated environments are a proxy; needs real macOS/Windows captures |
| **M8 context + coverage** (product) | URL/CSS mode and extension (computed style + `document.fonts`), corpus expansion with the top-100 missing Google Fonts families (glyph prototypes need no retraining), "closest free alternative" UI | real-capture eval (Q8) exists; S1 verified-exact share measured, not estimated | 2–3 weeks | crawl permission, legal review |

API and UI changes:

- The result model gains a `glyph` evidence block (per-glyph best design and score) and
  `retrieval_source ∈ {line, glyph, both}` per candidate.
- Equivalence sets become first-class (`equivalent_set` with members).
- A `context` input (URL or computed style) is added. When it is present, the CSS comes from the
  DOM and the render-verify loop checks it.
- The UI shows per-glyph evidence, which also answers "why this font" for short strings.

## 6. Open questions and next experiments

1. **Real-world accuracy (Q8):** every identification number here is synthetic. First experiment:
   a permissioned Playwright capture of public pages, with element screenshots, computed style and
   `document.fonts`, run on real macOS, Windows and Linux hosts.
2. **The tests that did not run** (outage): SL-01 (second file per family, weight), SL-04
   (colour endpoint), SL-06 (hinted-input environment), SL-09 (multi-line consensus, Q7), SL-05
   (corpus expansion without retraining), full SL-12. SL-01 and SL-09 have the best expected
   value.
3. **Environment selection:** min-D selection between plain and dilated templates fails the clean
   no-harm rule (E3.SL-10). A per-line dilation/tone estimate, or an OS prior from context, is the
   next try.
4. **The glyph channel on unseen designs:** how it behaves on fonts outside the 298 (open-set false
   matches, fingerprint naming). Partly measured here (`04_results.md`, E3.SL-12r); needs real
   commercial-font captures.
5. **Learned fusion:** a conditional-logit reranker over D, similarity, glyph score and length
   (SL-08 a) could replace the hand-set α/λ.
6. **Latency:** the prototype adds one refinement per line. The glyph model itself is ~40 ms per
   line on CPU.

## 7. Appendix

- All experiments: `research/EXPERIMENTS.md` (E0.x baseline, E1.x oracles, E3.x quick tests and prototype).
- Phase documents: `00_baseline.md`, `01_problem_map.md`, `02_ideas.md`, `02_redteam.md`,
  `03_quick_tests.md`, `03_solution.md`, `04_results.md`.
- Prototype and reproduction: `research/proto/README.md`; harness `research/eval/run_eval.py`.
- Sources: `research/sources.md` (298 entries from the coverage study, each lane fact-checked).
