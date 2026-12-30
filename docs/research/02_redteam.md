# Phase 2: Red-team record, converged

Sources: the six red-team critiques in `research/work/p2/redteam/batch0.md` (L1, L7), `batch1.md` (L2), `batch2.md` (L3), `batch3.md` (L4), `batch4.md` (L5) and `batch5.md` (L6). Their read-only check scripts and outputs sit next to them: `batch0_checks.out.txt`, `batch1_checks/`, `batch3_checks/`, `batch4_checks/`, `batch5_checks/`.

This file consolidates, for every one of the 64 cards, the attacks, the verdict and the adjusted numbers. Section 4 lists where convergence overrides the red team and why. All "realistic" gains and p values are **ESTIMATES**. Measured facts carry the file that produced them.

## 1. Cross-cutting findings (they change many cards at once)

1. **A third of measured family failures are letter-identical near-duplicates** (batch1 §0.1, `noto.py`, `iou.py`).
   - 46 of the 135 val failures have both truth and prediction in the Noto-script / Open Sans / Khula cluster; 32 are strictly Noto → Noto. Their Latin letters render at IoU 0.998–1.000.
   - Cluster truths are 9.4% of val with top-1 0.436. The other 906 lines are already at 0.909.
   - No search, objective or reranker change can separate them. Every headroom ceiling built from the attribution table is therefore inflated.
   - Remaining non-cluster pools: screening drop 17, truth_D_worse 23 (8 of them a wrong sibling file, i.e. weight search), fusion 21, retrieval miss 26.
   - The fix is a verdict and metric change (L1B-1 / RT-0), which needs the owner's approval under invariant 8.
2. **Spurious deskew contaminates every measurement** (batch1 §0.3).
   - 26.0% of val lines are rotated before fitting, though the generator never rotates: 81.9% of 1–3-char lines.
   - It runs first, and every later val test uses the no-deskew baseline built from its run (`02_ideas.md` §4).
3. **Lines of 16+ characters are retrieval-locked** (`fusion.alpha = 100`). Family top-1 equals retrieval top-1 there, and only 6 of 281 lines differ (batch0 chk §2). Search and objective cards can claim family gains only in the 1–15-char buckets.
4. **Retrieval-family gains do not add.**
   - L1A-1, L1A-2, L1A-3, L1B-2 and L1B-3 together claim +5.7 pt from the same 61–79 lines. The pool can be fixed only partly, because screening needs the truth at R@2 and fusion needs a similarity flip.
   - Budget about +1.5 pt for the family combined (batch0 §1.1).
5. **Synthetic base rates are the opposite of real traffic** (batch1 §0.2).
   - About 22% of val truths are variable fonts, against about 80–90% of in-index real Google Fonts view mass.
   - UI-prior families are 8% of truths, against about 87% of views.
   - Any learned file-type or popularity prior must be reported per stratum and label-shift corrected. L2B-2's Occam term is the casualty.
6. **Small-caps template errors masquerade as colour bias** (batch3 X2).
   - The 49 val lines from 8 small-caps families supply 21 of 126 family-correct weight errors, 14 of 73 static errors and 13 of the 90 "too heavy" errors.
   - OCR returns capitals on 98% of them.
   - E1.1 (oracle text, n = 300, now finished) confirms that OCR errors cost parameters more than identity: top-1 +1.3 (n.s.), weight +3.0 (p 0.023), size +5.0 (p 7e-4), tracking +5.7 (p 1e-4) (`research/01_problem_map.md` §1, `runs/oracle_text`).
7. **Colour bias reaches only a minority of weight errors** (batch3 X3).
   - 58 of 98 family-correct weight errors are above 40 px. Only 15 sit among the 100 small lines.
   - True colours flip the screen pick in 18 of 73 static errors, only 2 of them at ≤ 24 px.
8. **Emulation circularity** (batch0 §1.7, batch2 §0.2).
   - gamma18 is exactly A^(1/1.8). stem_dark is a symmetric dilation. mac_like is their composition.
   - L7A-3, L7A-1 (δ), L3A-3, L3B-1, L3B-2 and L4A-4 model exactly that family, and their grids bracket its parameters. Their proxy wins are upper bounds.
   - An out-of-family emulation and real captures (L7B-1) are required.
9. **synth-unknown is in-sample for the unknown rule** (batch4 §0). `configs/default.toml` [verdict] was calibrated on synth-tune + synth-unknown, so open-set gains on held-out-30 are relative to a tuned baseline. Cards that "re-fit unknown on tune only" cannot, because tune has no out-of-index fonts.
10. **Twin and sibling rules disagree across lanes** (batch4 cross-cutting 3).
    - L5A-3 counts Inter Tight + Lakki Reddy; L5B-3 counts Lakki Reddy + Jomolhari.
    - Roboto Flex is called a twin at GSD 0.006 while Nimbus Roman at 0.0037 is not.
    - Convergence adopts **one** rule for all lanes: L1B-1's banded render-IoU, with τ per device-px band from the tune renderer noise floor (SL-08 (c)).
11. **Hidden costs.**
    - Verdict re-calibration after any coverage-map change: 16–40 min of queue (batch3 X5).
    - L7A-3's scorer grid costs 2–35× a baseline evaluation (batch0 chk §10).
    - L5B-2's screening compute is about 3× the card's figure (batch4 `time_eval.out.txt`).
    - L1A-1 needs about 15 h of build before its "45-min" test.
12. **Held-out hygiene** (batch0 §1.6, batch4 §0).
    - L7A-4 indexes the held-out 30. L7A-5 renders them as a catalogue.
    - L1B-4 step B and L5A-1 would pull in held-out siblings (Rubik variants, Sofia Sans Condensed, Roboto Flex / Roboto wdth 75).
    - Some sibling pairs already straddle the line: Rubik Beastly indexed / Rubik held out; Sofia Sans indexed / Sofia Sans Condensed held out.
13. **Val forking paths.** The L1-A probes, L2B-2's ablations, L4A-1's quantile choice, L4A-2's pre-check, L4B-5's variants and L6B-4's headline config were all read on val. Go/no-go now runs on synth-tune or on val subsets with nothing tuned, and val is read once per adopted change.

## 2. Per-card record

Format: **verdict · claim → realistic (ESTIMATE) · p · cost**, then the attacks and the convergence decision.

### Lane L1

**L1A-1 GlyphNet (character-conditioned glyph embedding)**: survives, gated; it is E3.Q6, already running. Claim +1.5 → **+0.4** top-1 · p 0.25 · 30 h.
- Word pooling (0.47 → 0.61) only matches the whole-line crop (line + words: 0:0 discordant), so it shows more glyphs beat fewer glyphs. That is not evidence for glyph-level over line-level.
- Tesseract boxes in the rescaled OCR copy; user text yields no boxes (`ocr.py:212`); OCR is wrong on 20% of failing short or small lines.
- Conversion is 0.20 at ≤ 12 px and 0.57 at 12–16 px, not 0.70. Screening rescues need R@2.
- Its pool overlaps L1B-3, L1B-2, L1A-3 and L1A-2.
- The "45-min" test needs about 15 h of build; stored crops would take about 0.8 GB.
- Motivated by val probes.
- **Convergence:** SL-11. E3.Q6 keeps its pre-registered kill. The honest Q6 comparison adds a content-matched line-level control (L1B-3), so a glyph win cannot simply be content conditioning. Scored on the remaining 6 h because 15 h are sunk.

**L1A-2 exhaustive text-conditioned synthesis**: does not survive standalone; merged as an arm of L1B-3. Claim +1.0 → **+0.2** · p 0.20 · 10 h.
- Pixel-L1 ranking of 298 designs on 1–3 glyphs at tiny sizes is the brittle signal behind the rejected verification-only reranking: top-1 given in-shortlist is 0.20 at ≤ 12 px.
- Unique reach over L1B-3 is only the 3–10% of short lines whose truth is beyond the index top 30 (96.7% are inside).
- OCR-dependent seeds; it adds lookalike distractors exactly where α = 5.
- The "stored top-20" does not exist (only `retrieval_top10`).

**L1A-3 multi-resolution index**: survives, Stage 1 only. Claim +0.7 → **+0.3** · p 0.35 · 12 h.
- The search_k motivation is unfounded. The 260 lines with 1–9 families have top-1 0.935 and hold 1 of 28 misses (chk §5).
- Raising search_k moves the fusion floor on every line and confounds the test.
- Max-over-vectors gives large static families more chances; the kill uses R@10 where R@2 matters.
- Stage 2 duplicates L1B-2 and is merged there.
- **Convergence:** three-arm tune test; not shortlisted.

**L1A-4 multi-crop / multi-line pooling, active second crop**: survives as the Q7 measurement and is merged into L6B-1. Claim +0.2 → **+0.1** single-line · p 0.70 · 14 h.
- Single-line gain is about 0. The within-line slope only recovers what the whole-line crop already sees.
- Synthetic blocks overstate independence, and "pooled-3 > single" is near-certain to pass.
- **Convergence:** its long-line control (same total glyph count) is a mandatory arm of SL-09.

**L1B-1 evidence-conditional design equivalence**: survives. Claim +2.8 → **+2.0 on its own grouping, 0 on exact-hash** · p 0.60 · 10 h.
- It is a metric change, so exact-hash numbers must lead (invariant 8).
- τ is unit-mismatched: the table is at 48 px but τ comes from native-size noise floors. Use per-device-px bands.
- The Noto cluster needs canonical naming; it does not fix held-out false matches.
- It extends the rejected exact-hash-only rule but fills that gap rather than repeating it.
- **Convergence:** SL-08 (c), and it supplies the single near-duplicate rule (finding 10).

**L1B-2 v5 adapter**: survives. Claim +1.5 → **+0.7** · p 0.35 · 18 h.
- The stress set is made the way augmentation 3 makes data, so it rewards the recipe by construction.
- The control arm must be mandatory.
- Tune becomes in-sample once negatives are mined from it.
- Fusion converts retrieval gains at about 0.5.
- Merged labels re-initialise the head, so 2,000 steps is not a faithful proxy.
- CPU renders contend with the queue.
- **Convergence:** absorbs L1A-3 Stage 2; gated on SL-11.

**L1B-3 query-text-conditioned retrieval**: survives. Claim +1.0 → **+0.5** · p 0.50 · 12 h.
- The gain is mostly rank 2 → 1 (1–3-char R@2 0.750 → 0.792, R@20 flat), so it acts only through fusion.
- The new score invalidates α; the re-tune is not costed.
- Latency can reach 30 × 3 × 10 renders when variants fire.
- The headline rests on n = 48, and the β-selection lines sit inside the test.
- **Convergence:** SL-11 arm (b), on the 285 fresh tune lines, with L1A-2 as arm (c).

**L1B-4 open latent space**: survives (step A). Claim +8 R@1 new fonts → **+4 (step B, only if a gap exists)** · p 0.35 · A 3 h / B 26 h.
- Near-twin additions (Roboto Condensed, Noto Sans, Nunito Sans) inflate the measured gap.
- Generator strings give controls a memorisation edge.
- Step B's about 1,400 families include held-out lookalikes (Rubik).
- The +8 is a literature transfer; step B needs about 1 GB of disk.
- **Convergence:** step A merged into SL-05; step B gated on it.

### Lane L2

**L2A-1 joint text × font racing (variant pool collapse)**: survives. Claim +0.5 → **+0.3** · p 0.35 · 1.5 h.
- The collapse is real (verified in code) but only when a variant is adopted, and the adoption rate is unmeasured.
- The variant-vs-rest contrast is confounded by length (4–6 chars: 8/179 vs 1/54, n.s.).
- 7 of 20 drops are near-duplicates; the 6 rank ≤ 2 truths are decorative faces with wrong text in 5 of 6.
- Variant text is chosen on deskewed observations in 82% of 1–3-char lines.
- **Convergence:** SL-02 arm (c), on adopted lines only, with no-deskew in both arms.

**L2A-2 learned posterior reranker**: survives with conditions. Claim +1.5 → **+0.8** · p 0.60 · 7 h.
- Duplicate of L2B-2.
- Independent replication without a file-type feature: 0.865 → 0.876 (+16/−5, p 0.027). With is_variable: 0.889, but variable truths go +2/−14 and static +38/−2. Projected real-world effect of the flag: about −3.4 pt.
- Weak transfer of the no-flag model: synth-hinted +1/−1, rm_* +6/−5, cleantwin +1/−4. 7 of 21 flips are Noto coin flips.
- Train/apply engine mismatch (M4-gate tune vs current val); must re-fit after deskew.
- The truth-masked "none" class mimics in-index impostors, not held-out fonts.
- **Convergence:** SL-08 (a), without file-type features.

**L2A-3 within-family profile-likelihood weight selection**: survives and is merged into L4A-2. Claim +3.5 → **+2.0** weight · p 0.50 · 7 h.
- Regressions are under-estimated: an adjacent weight beats truth after refit on 3–7% of lines, which projects to 18–30 flips, not 6–12.
- The 81% figure used a truth-centred grid.
- It overlaps colour (19 of the same 73) and deskew.
- Its "prefer lighter" tie rule double-corrects once colour is fixed.
- Latency +30–60%.
- **Convergence:** offline selection rule (P) in SL-01.

**L2A-4 fusion-aware successive halving with gated UI prior**: killed. Claim +0.5 → **+0.1** · p 0.10 · 8 h. See §3.

**L2A-5 contender duel with difference-support LLR**: killed (deferred). Claim +0.8 → **+0.2** · p 0.15 · 7 h. See §3.

**L2B-1 stop spurious deskew**: survives; run first. Claim +2.0 → **+1.2** · p 0.80 · 4 h.
- Bug verified on all 1,000 val lines.
- The 36-line within-bucket ceiling is confounded with small text (68% of ≤ 24 px lines are deskewed vs 21%). Stratified, 8.5–24 lines are recoverable.
- Every verdict threshold was calibrated on deskew-inflated D, so open-set precision can move. Re-calibration takes about 4 h in total.
- The control-line kill rule is trivial.
- **Convergence:** SL-02 (a), plus a 110-line synth-unknown guard.

**L2B-2 calibrated candidate likelihood (conditional logit with an Occam term)**: does not survive; merged into L2A-2. Claim +2.0 → **−1 (real-world)** · p 0.20 · 5 h.
- The headline is mostly the is_variable base-rate prior.
- Synth-hinted 0/−5.
- Noto +15/−4 learns which cluster member is static.
- Val has been used repeatedly; ink_h came from the label bbox.

**L2B-3 robust-extreme foreground endpoint**: survives and is merged into L4A-1. Claim +1.5 weight → **+1.0** · p 0.55 · 3 h.
- Physics verified (engine/true mass 1.458 / 1.137 / 1.043; p98 1.025 / 0.985 / 0.995).
- Small ceiling (19 of 73).
- Underpowered kill on ≤ 24 px; use ≤ 40 px weight.
- ClearType fringes, icons and underlines can inflate p98.

**L2B-4 tangent-distance objective**: killed (deferred). Claim +0.6 → **+0.2** · p 0.20 · 9 h. See §3.

**L2B-5 differentiable joint refinement**: killed. Claim +1.0 → **+0.3** · p 0.10 · 45 h. See §3.

### Lane L3

**L3A-1 ink-saturation colour estimation**: survives and is merged into L4A-1. Claim +1.2 → **+0.8** · p 0.60 · 4 h.
- The estimator was chosen on val crops (colest2).
- 81 of 126 family-correct weight errors are above 40 px, out of reach; the ≤ 24 px gain is overstated.
- The kill on 100 lines is underpowered (P(pass | +5 true) about 0.25).
- Thresholds must be recalibrated.
- Real crops: border ink, gradients, underlines.
- CLAUDE.md stage-1 wording needs a DECISIONS entry.
- **Convergence:** the estimator is chosen on tune in SL-04 step 0.

**L3A-2 exact linear forward model for resampled input**: killed as an engine card; salvaged. Claim +0.5 → **+0.1** · p 0.15 · 6 h.
- Its own data nulls the mechanism: an isotropic source-grid forward model changes nothing (0.265 → 0.274; 48 → 48/60). All of the gain comes from the true (sx, sy).
- That anisotropy is a generator artefact (`synth.py:321` rounds w and h separately). Real screenshots are resized whole, giving |sx/sy − 1| ≤ about 0.03%.
- It breaks the CLAUDE.md "no x/y scaling in the fit" bound.
- The hinting component is not a lever.
- **Convergence:**
  - Label-hygiene spin-off: an isotropic re-render of the 156 downscaled val items, as a versioned label set. The lead decides.
  - The isotropic-kernel question became part of the Q5 bake-off (L3A-2s, SL-07).

**L3A-3 coverage transfer curve from an edge statistic**: survives and is merged into L7A-3. Claim +4 weight on gamma18 → **+2** · p 0.30 · 5 h.
- The proxy is the model's own formula.
- The signal is weakest at ≤ 40 px, where all the loss is (≤ 24 px: clean 0.92 vs gamma18 1.08, overlapping).
- The MLE form fails under blur, so only the moment form is usable.
- Confounded with dilation and with colour bias.
- The kill has about 25–35% power.
- **Convergence:** SL-10 arm (ii).

**L3A-4 JPEG quantisation tables, per-class ranges, degraded_image warning**: survives and is merged into L4B-5. Claim +25 containment → **+20** · p 0.70 · 3 h.
- The gain is widening (q < 80 widths ×3.1 / ×4.35).
- D-conditioning already captures much of it (containment by D bin 1.000 → 0.821 for size), so test the class term as an increment over D.
- The parser check is trivial on synth; tune q < 80 has n = 48.
- Recalibrate after the search fix.
- Its Q5 negative results (template JPEG-encoding raises D at truth 0.128 → 0.155; dead-zone neutral; objective unbiased at truth on JPEG) are reused in SL-07.

**L3B-1 font-independent environment probe and tone linearisation**: does not survive; merged. Claim +3.5 weight on gamma18 → **+1.5** · p 0.20 · 6 h.
- The cited evidence is the ungated version. The gated version gives +2/33 on gamma18 and −1/33 on base, closing 29% of the gap, not 43% (`tone_gate.out.txt`).
- Zero effect on mac_like and stem_dark.
- Threshold chosen on val variants.
- Linearising the observation amplifies noise and touches retrieval unnecessarily.
- **Convergence:** tone estimate → SL-10 arm (ii); y-snap → L3B-3 prior; chroma flag → preprocess diagnostics.

**L3B-2 renderer zoo as shared environment nuisance**: does not survive standalone. Claim +5 weight on mac_like → **+4** · p 0.35 · 20 h.
- Circular: stem_dark is the same operation as FT_Outline_Embolden, and the grid contains mac_like's exact (0.4, 1.8).
- Playwright Firefox / WebKit on Linux validates nothing about CoreText.
- `-webkit-font-smoothing: antialiased` disables macOS dilation.
- Stage-1 environment fit resembles the rejected staged fit; blind application costs −12 pt.
- Cost about 20 h; confounded with colour bias.
- **Convergence:** kept as SL-10 arm (iii) because it costs nothing extra in the same offline D-check, judged against an out-of-family emulation.

**L3B-3 hinted-advance layout model with an always-on lattice**: survives. Claim +7 tracking → **+5** · p 0.45 · 6 h.
- The match-share claim contradicts the code: integer wins are capped at approximate (`pipeline.py:630`, `verdict.py:82`), so match share falls.
- The test does not run the proposed design (up to 180 extra renders per line).
- Most of the gain may be gate removal with the existing int-CSS mode.
- Internal inconsistency on CSS vs device ppem.
- Needs owner sign-off.
- **Convergence:** SL-06 (b), with arms A′ (acceptance ratio only, the L6A-3 K3 insight) and B (hinted advances), plus a no-harm set.

**L3B-4 LCD / ClearType-aware path**: killed as an engine card. Claim +3 weight → **+0.5** · p 0.12 · 26 h.
- The premise already looks false: the emulated RGB fold costs nothing (weight +7/−8).
- The +5.1% ink figure is one font at one size.
- DirectWrite differs from Skia LCD; stage 2 needs a models change and works on PNG only.
- **Convergence:** the premise becomes a measurement, `lcd_real` in SL-06 (a): the first real, non-emulated environment.

**L3B-5 environment-aware asymmetric weight intervals**: survives and is merged into L4B-5. Claim +20 containment → **+15** · p 0.75 · 3 h.
- Environment gating shrinks Δ exactly where in-distribution weight is worst (base ≤ 24 px reads light).
- A flat tune-calibrated per-bin width already meets the target (0.92–0.97).
- Tiny slice (n = 36); needs a models.py field.

### Lane L4

**L4A-1 extreme-quantile colour endpoints**: survives, merged (with L2B-3, L3A-1, L4B-1) and downgraded. Claim +2.0 → **+1.0** · p 0.50 · 4 h.
- Duplicate of L4B-1. Colour reaches a minority of errors. 13 "too heavy" errors are small-caps errors.
- Breakage on 739 correct lines is unmeasured.
- Extreme quantiles are fragile to real-crop distractors.
- Recalibration is mandatory; the kill test is close to a coin flip at its power.
- **Convergence:** SL-04 with a tune distractor check and one-sided test on all 252 lines ≤ 40 px.

**L4A-2 ink-mass weight ladder**: survives (the strongest card in its batch) and must beat a no-physics baseline. Claim +5.5 → **+3.0** (mass-specific about +0.5) · p 0.60 · 6 h.
- The 91.8% pre-check used label text; 14 of 73 static lines are small-caps.
- ±1 neighbours contain the truth in 79.2% (86.2% excluding small-caps families) (`dumb_neighbour.out.txt`).
- "Worst case costs compute only" is false.
- Mass scaling fails for slight hinting and resampling; extra refines fire on most lines unless limited to the top family.
- Variable-font part is capped by the objective (48%).
- **Convergence:** SL-01 with arms B and C plus offline arms P and M.

**L4A-3 DPR posterior from lattice and geometry**: killed. Claim +20 → **+3** · p 0.20 · 8 h. See §3.

**L4A-4 tone-curve self-calibration**: killed standalone; merged. Claim +5 → **+2** · p 0.35 · 4 h.
- Circular (gamma18 is the detector's family).
- Small upside (9 lines).
- The emboldening companion duplicates the lead's embolden plugin.
- Zero effect on synth-val.
- **Convergence:** statistic s → SL-10 arm (ii).

**L4B-1 percentile colour from saturated cores, plus a degeneracy flag**: survives and is merged into L4A-1. Claim +1.5 → **+1.0** · p 0.50 · 3 h.
- Same physics and caps as L4A-1.
- p99.5 is more sensitive to ringing.
- The nuisance-contrast scorer branch reintroduces the degeneracy into D and is dropped.

**L4B-2 case-invariant templates for small caps**: survives (cheap; removes a confound). Claim +2 → **+0.8** synth (about 0.1 real) · p 0.60 · 4 h.
- With oracle text on tune, tracking is only 0.545 (n = 11).
- Corpus artefact: 8 families, 4.9% of val lines.
- Boxes fail at ≤ 16 px.
- **Convergence:** SL-02 arm (d), reusing E1.1 first.

**L4B-3 axis hypotheses (opsz; wdth)**: survives for opsz only. Claim +3 → **+1** · p 0.40 · 8 h (opsz 2 h).
- ui_prior families are screened on every query, so extra freedom can raise screening drops everywhere.
- Two guessed shares; Inter 3.x is ignored.
- Synth-val has too few axis lines to detect harm.
- The proxy wins by construction.
- **Convergence:** not shortlisted (the fvar survey needs network approval).

**L4B-4 multi-crop consensus**: survives and is merged into L6B-1. Claim +6 → **+3.5** · p 0.55 · 16 h.
- Random partners pair small lines with large ones. Size-matched small lines gain +9.8 (n = 21), not +27 (`pairs.out.txt`).
- Real crops share failure modes; automatic grouping gives about +2.5 at 1% false merges.

**L4B-5 error-propagation tracking intervals**: survives. Claim +20 → **+17** · p 0.80 · 3 h.
- The 16+ headline is cherry-picked; report the maximum per-bucket deviation.
- Not calibrated under renderer shift (mac_like 0.685, stem_dark 0.732, hint_full 0.785).
- Scored only on family-correct lines; several variants were read on val.
- **Convergence:** primary of SL-03, with L3A-4 and L3B-5 merged.

### Lane L5

**L5A-1 add the most-viewed missing Google Fonts families zero-shot**: survives. Claim +8.3 pp → **+5.5 pp** · p 0.55 · 25 h.
- The zero-shot evidence is pixel-identical twins and proves nothing about distinct designs.
- 4 of the 9 test families are siblings of indexed ones (decided by 4–5 clusters).
- Held-out siblings sit in the top-100 additions.
- The unknown threshold cannot be re-fit on tune alone.
- Arithmetic slips; Google Sans is over-weighted (page share vs view share), which cuts the S1 coverage gain from 12.0 to 8.4 pp.
- The wdth = Condensed equivalence is unverified.
- **Convergence:** SL-05 with fetched top-40 families, a signature screen against held-out families and matched controls.

**L5A-2 metric-equivalent tier**: survives, narrowed. Claim +45 size pts on the clone slice → **+15** · p 0.35 · 20 h.
- Monospace is singular.
- A position-only fit is predicted at 0.537 / 0.478, below its own kill (`layout_ident.out.txt`).
- The baseline is mis-stated.
- oracle_file cannot see non-indexed fonts (`pipeline.py:271–275`).
- Kerning differs between clone and original; impact is about +1 pp of S1.
- **Convergence:** joint estimator only; not shortlisted.

**L5A-3 "free match" verdict and layout-faithful CSS**: killed. Claim −2.0 false match → **−1.0 (relabel)** · p 0.30 · 10 h. See §3.

**L5A-4 system-font specialist**: killed. Claim +12 pp → **+3 pp** · p 0.20 · 60 h. See §3.

**L5A-5 names-only catalogue as a second retriever**: killed. Claim +2.0 → **+0.5** · p 0.25 · 16 h. See §3.

**L5B-1 Glyph Signature Descriptor (GSD)**: survives. Claim +70 proxy top-5 → **+50** · p 0.40 (technical) · 24 h.
- Stacked simulation optimism.
- G and the advance weight were tuned on the reported queries.
- Pitch-derived advances hit the 0.006 em noise floor; gallery scaling is untested.
- The missing baseline is foundry-computed v4 embedding packs.
- "Not ML" does not escape F37 / Inhouse.
- A k-NN decoder satisfies the crowd test by construction, so use a residual decoder.
- **Convergence:** SL-12 with a family-disjoint tune/val split, an embedding-pack comparator, a gallery-scaling curve and a residual decoder. On the coverage axis, p is set to 0.12 (×0.3 foundry opt-in).

**L5B-2 bring-your-own-library**: survives. Claim +78 held-out top-1 → **+55** · p 0.45 · 100 h.
- Compute about 3× understated (about 50 ms per instance).
- D-only ranking echoes the rejected verification-only ranking.
- Recall@5 around 0.9 on clean lines is plausible (today's screening loses only 38 of 1,000); degraded and small text are not.
- synth-unknown is being worn thin.
- **Convergence:** not shortlisted (owner and counsel gated); the screen_font-based 60-query test is kept for later.

**L5B-3 PaidProxy (URW base35 + twin-free held-out)**: survives as an instrument. **+2** revealed false-match pts · p 0.35 · 10 h.
- Twin rule applied inconsistently (Nimbus Roman 0.0037 from Scheherazade New).
- Underpowered (9 designs, cluster-correlated).
- A 75-line URW tune half overfits a recalibration.
- **Convergence:** SL-12 engine arm with the SL-08 twin rule and a cluster bootstrap. It owns the URW stimulus-path decision.

**L5B-4 foundry glyph atlas plus signed packs**: killed (deferred). Claim +60 → **0 near-term** · p 0.25 · 16 h. See §3.

### Lane L6

**L6A-1 context-constrained fit (URL / extension mode)**: survives if rescoped. Claim +10 top-1 → **+6** on the URL subset · p 0.45 · 100 h.
- Variant (a) can only pass.
- K2: with the declared face absent and look-alikes on screen, the best wrong family gets `match` on 12.6% of lines, above the card's 5% kill.
- On look-alike stacks D-only wins 0.863, which is the rejected verification-only reranking.
- When anchoring works, CDP gives the family by name, so the gain is close to an oracle.
- Server-side Linux CDP misses what a user's Mac or Windows machine drew.
- `typetrace/api/` is inside the package (invariant 3); URL input widens MVP scope.
- **Convergence:** on the coverage axis at +8 pp of S1 names. The K2 rule is adopted now: no pixel-only `match` in any context mode without a CDP-confirmed face.

**L6A-2 WebCap**: survives as an instrument. Claim +3 → **+0.5** · p 0.70 · 28 h.
- QA by our own renderer biases the set (use it as a flag).
- Effective n is domains.
- The kill almost surely passes.
- Recalibration cannot move top-1 by 2–4 pt.
- Linux labels leave the renderer gap unmeasured.
- About 28 h; ToS at scale.
- **Convergence:** deferred pending the owner's OK to crawl.

**L6A-3 provenance prior**: survives, narrowed. Claim +10 tracking → **+5** (moved to L3B-3) · p 0.45 · 30 h.
- K3: the loss is entirely in the 0.9 acceptance ratio. "Always try integer" adds nothing.
- The 0.778 comparison is selection-biased.
- The gamma template is circular and targets the small ingredient.
- Metadata is stripped by paste and chat apps.
- The verdict cap needs a match-rate kill.
- **Convergence:** the ratio fix moves to SL-06 (b) arm A′. The metadata residual stays as its own card at +1.

**L6A-4 cross-OS paired replay**: survives as an instrument and is merged into L7B-1. Claim +4 → **+2** · p 0.50 · 16 h.
- It needs no WebCap; the 120 E1.6 ids are already paired.
- The WebKit-on-Linux proxy is still FreeType.
- Blocked on owner hardware; headless macOS may not smooth.

**L6A-5 no-network context channels**: killed. Claim +3 pp → **+0.5** · p 0.30 · 24 h. See §3.

**L6B-1 screenshot-level multi-line consensus**: survives. Claim +3.5 → **+2** · p 0.65 · 40 h.
- Partners are independent val draws.
- False merges were measured on random pairs.
- The +2.3 clustering figure uses an assumed split.
- K4: out-of-index same-font pairs agree on the same wrong family 16.6% of the time (in index 0.8%). Consensus must never upgrade a verdict.
- **Convergence:** SL-09 with an open-set no-harm arm and the L1A-4 long-line control; scored on phase-1 cost (16 h).

**L6B-2 active evidence requests**: survives as a thin layer. Claim +2.8 → **+1.0** · p 0.55 · 32 h.
- K5: the deployment ask rate is 0.36 / 0.50 / 0.56 at π_OOD 0.3 / 0.589 / 0.72, not 22%.
- Out-of-index queries need the URL ask.
- Not additive with L6B-1.
- The disambiguating-character claim is untested and the 20-line test lacks power.
- On val, verdict == match beats the margin (0.938 vs 0.910).
- **Convergence:** SL-09 (c) with a 40 × 2 paired comparison.

**L6B-3 calibrated set answers**: survives. Claim +15 → **+10** (presentational) · p 0.75 · 24 h.
- K6: the 4-member set equals the existing candidate list's top-4 (0.904 vs 0.909).
- The unknown stratum misses target (0.632).
- Exchangeability fails (strata tuned on tune); approx-short is capped at 15.
- ECE hides over-confidence.
- **Convergence:** not shortlisted (needs a fresh tune run after SL-02).

**L6B-4 verdict calibration for the real out-of-index rate**: survives, revised. Claim +8.6 → **+6** · p 0.75 · 14 h.
- The headline config was selected on synth-unknown.
- K7: the card's own 0.95 protocol cuts the val match rate by 27.8 pt (its kill fires).
- Simulated OOD over-produces matches.
- K8: a 0.90 target gives real 0.939 at −3.1 pt.
- Thin event counts.
- Missed feature: cross-line disagreement.
- **Convergence:** SL-08 (b) at a 0.90 target.

### Lane L7

**L7A-1 render-free metric fingerprint**: survives with a control arm. Claim +3 weight → **+1.0** · p 0.30 · 18 h.
- A ±1-neighbour refine captures most of the rescue (79% adjacent).
- Pairwise outranking is not a rescue (qualifying slice 79 lines, not about 100).
- Group R@1 is below retrieval's on every subset.
- With OCR text it is right on only 3 of 10 engine family errors, at the kill line.
- δ equals the emulation, so mac_like is an upper bound.
- **Convergence:** offline arm (M) in SL-01.

**L7A-2 SAT compositor, delete the screening funnel**: killed. Claim +2.0 → **+0.5** · p 0.25 · 40 h. See §3.

**L7A-3 environment marginalisation**: survives with cost and scope fixes. Claim +6.5 top-1 on mac_like → **+3** (+8 weight) · p 0.40 · 10 h.
- About a third of the mac_like loss is in retrieval.
- Cost 2–35× per evaluation.
- The test is circular.
- The in-domain claim conflicts with DECISIONS step 4.
- Freedom can raise open-set false matches.
- **Convergence:** primary of SL-10. It absorbs L3A-3, L3B-1, L3B-2 and L4A-4, chooses the environment once, and adds an out-of-family control and an open-set guard.

**L7A-4 zero-shot via a held-out side index**: killed; merged. Claim +4.5 → **0 incremental**. Brief §7.3 forbids indexing the held-out 30, and the test would spend synth-unknown. See §3.

**L7A-5 outline inverse rendering**: killed. Claim +45 → **about +5 over the right baseline** · p 0.10. See §3.

**L7B-1 real macOS / Windows CI renders**: survives. Claim +3.4 → **+1.0** (enabler) · p 0.50 · 12 h.
- Hosted runners are VMs without Retina or user smoothing.
- Owner-dependent; invariant 6 needs amending.
- The IoU kill is uninformative.
- The gain is doubly conditional; a public repo would expose strings.
- **Convergence:** owner-device screenshots first. The local `lcd_real` measurement runs now (SL-06 (a)).

**L7B-2 gated VLM tie-breaker**: killed. Claim +0.5 → **+0.2** · p 0.15. See §3.

**L7B-3 brand-to-font knowledge graph**: killed; folded. Claim +4 pp → **+1 pp** · p 0.30. See §3.

**L7B-4 differential compare mode**: survives; measure first. Claim +25 → **+10** · p 0.40 · 16 h.
- The independence bound is wrong for a deterministic engine.
- Real pairs have differential renderer bias.
- The shared prior can hide family changes.
- **Convergence:** not shortlisted (no brief question). Condition (i) on 40 pairs first.

**L7B-5 real-world CSS priors**: survives (crawl only). Claim +5 → **+2** · p 0.45 · 12 h.
- Synth-real is circular.
- The snap simulation ignores the "inside the interval" rule.
- Homepage bias; the prior must be ablatable (invariant 8).
- **Convergence:** not shortlisted (needs the owner's OK to crawl).

## 3. Ideas killed at this stage, and why

| id | reason it dies | what survives |
|---|---|---|
| L1A-2 | Pixel-D ranking at tiny sizes is the rejected verification-only signal one stage earlier; little reach beyond L1B-3 | arm (c) of SL-11 |
| L2A-4 | 14 of 18 non-variant screening drops are Noto / Open Sans / Khula near-duplicates, so about 1 line is recoverable. More refined impostors repeat the reranking failure. Prior gating rests on synthetic base rates (UI families 8% of synth truths vs about 87% of real views) | latency-only prior gating config check, later |
| L2A-5 | The LLR must beat D by about 50 points on truth-in-pair lines (D-best right on only 37%); 11 of 39 headroom lines are Noto pairs; about 4 h of bespoke code | revisit after SL-08 using existing renders only |
| L2B-2 | Gain is the is_variable base-rate prior (variable truths +2/−14); val reused repeatedly | merged into L2A-2 without the flag |
| L2B-4 | Fixed-parameter evidence on D-selected lines; per-glyph translation freedom erases the sidebearing cues that separate spacing-only near-duplicates (Inter Tight → Inter); same risk class as the rejected M4 per-glyph alignment | deferred: tune-only, open-set guard, after SL-02 / SL-04 |
| L2B-5 | 40–50 h for a ceiling of about +0.5; gate (a) conflates search budget with optimiser quality; a custom rasteriser conflicts with the CLAUDE.md render rule; GPU determinism | offline landscape probe (b) only |
| L3A-2 (engine) | Its own data nulls the forward model; the anisotropy is a generator artefact; it breaks the "no x/y scaling" bound | label hygiene spin-off; isotropic Q5 arm in SL-07 |
| L3B-1 | The gated version closes 29%, not 43%; zero effect on Apple-like proxies; thresholds designed on val variants | tone arm in SL-10 |
| L3B-2 (standalone) | Circular validation; Linux WebKit is not CoreText; resembles the staged fit | arm (iii) of SL-10 |
| L3B-4 (engine) | Emulated LCD costs nothing; real-LCD evidence is one font at one size; 26 h | `lcd_real` measurement in SL-06 (a) |
| L4A-3 | The 62.5% used H = {1, 2, 3}, matching synth truth. With its own 9-hypothesis set accuracy is 0.228, below today's 0.322. Real sizes are mostly even, and same-size paragraphs fail its calibration gate | metadata and ask-the-user salvage in L6A-3 |
| L4A-4 (standalone) | Circular; small upside; duplicates the lead's embolden plugin | statistic in SL-10 arm (ii) |
| L5A-3 | Its own kill fired: today's output CSS reproduces ink width within ±2% on 91.2% of lines with D ≤ 1.2 (`alt_layout.out.txt`); the false-match gain is a relabel; sibling caps would demote Roboto / Inter / Noto matches; D-only ranking revives verification-only reranking | sibling flag → L6B-4; length-aware match gate (9 of 16 false matches are on ≤ 6 chars) → SL-08 (b) |
| L5A-4 | The proxy test cannot fail (two independent clones are far more different than real Times vs Times New Roman); no legal real evaluation data; weak priors; double-counts L5A-2's slice | owner-captured screenshots for a set-level rule, later |
| L5A-5 | Incremental ceiling 2.8 pt; catalogues fail on the same 1–3-char and tiny lines; the mock re-measures E1.2; API terms are owner-gated | names-only mock adapter on the roadmap |
| L5B-4 | The test cannot fail (it is the glyph cache with size snapping); the leakage bound covers about 10% of queries; the rest need server-fit, which sends user crops to the foundry; value is 0 until a foundry opts in | revisit after SL-12 naming recall is known |
| L6A-5 | Users holding the page, PDF or Figma file can already read the name; gain rests on a pure guess; PDF / SVG widen scope | clipboard HTML as an optional ContextHints input of L6A-1 |
| L7A-2 | 16+ lines are retrieval-locked; "full-similarity fusion" hurts retrieval misses; the accuracy hypothesis is a CPU config test; GPU non-determinism | config experiment (refine_top_k / screen_top_n / two files per family) if L4A-2 leaves a gap |
| L7A-4 | Indexes the held-out 30 (brief §7.3); spends synth-unknown on a retrain decision | merged into SL-05 with fetched non-held-out families |
| L7A-5 | The 0% baseline is a strawman; uses held-out files as a catalogue; the IoU kill passes by construction; production depends on killed L7A-2 | "how the alternative differs" explainer via L7A-1 metrics |
| L7B-2 | Ceiling +1.6 pt with a perfect judge; a local small VLM cannot falsify the frontier claim; non-deterministic; 2.5 GB of disk | explainer-only panel in `explain_ambiguity`; a frontier run only with the owner's money and approval |
| L7B-3 | Single-line crops carry no brand context; a v0 table already exists (Web Aloha JSON); 10k-domain ToS exposure | table folded into L6A-1 context mode |

## 4. Convergence overrides of the red team (and why)

1. **L1A-1 is scored on remaining cost** (6 h, not 30 h). About 15 h of extraction and training are already spent under E3.Q6, and sunk cost should not decide go/no-go. The gain (+0.4) and p (0.25) follow the red team.
2. **L6B-1 merged card:** gain +2.0 (L6B-1 red team), p 0.60 (between 0.65 and L4B-4's 0.55, for the K4 open-set risk), cost 16 h (L4B-4's phase-1 estimate). Phase 2's joint refit is deferred, so its 32 h are not charged to the Phase 3 decision.
3. **L6A-1 moves to the coverage axis.** The red team scored +6 top-1 on the URL subset, which is a subset metric with no stated share of queries. The product value of URL mode is naming (coverage R1: 12.5 pp of S1). The ESTIMATE +8 pp applies a ×0.65 discount for anchoring failures, page drift, consent overlays (224/511) and bot walls (118/988).
4. **L5B-1 p on the coverage axis = 0.12** (red team 0.40 technical × 0.3 ESTIMATE that a foundry opts in within a year). S1 value is 0 without opt-in (coverage study R6). The proxy-metric score keeps p 0.40.
5. **L4B-5 merged cost = 7 h**, not 3 + 3 + 3, because the three calibrations share one script and one tune pass.
6. **New card L3A-2s (Q5 bake-off)** has convergence ESTIMATES (+1.0 size ±1, p 0.3, 4 h). The ceiling is E1.5's JPEG clean-twin gain (+19 pt size ±1 on 13.7% of val). The red team's L3A-2 verdict removed the anisotropic mechanism, so only isotropic kernels are tested.
7. **L3B-2 kept as an arm** although the red team killed it standalone. It costs nothing extra inside SL-10's offline D-check, and the out-of-family control there is exactly the mechanism-mismatch check the red team asked for.
8. **L2A-1 and L4B-2 are bundled into SL-02** and L1B-1 / L6B-4 into SL-08. They share a baseline (SL-02) or a data source (stored candidate lists, SL-08). Each keeps its own pre-registered kill.
9. **One near-duplicate rule for every lane** (finding 10): L1B-1's banded render-IoU. This replaces the GSD-distance twin rule in L5B-3 and the name-based sibling rules in L5A-3 and L6B-4 for any number re-reported on open-set suites.

## 5. Decisions needed from the lead or owner before or during Phase 3

- **Held-out packs in a research-only gallery (SL-12).** Brief §8 proposes held-out-30 as the paid proxy; §7.3 bars indexing. Fallback: URW-only.
- **URW base35 stimulus path** (SL-12; later L5A-2). The files are evaluation stimuli only: never indexed, trained on or committed.
- **Fetching about 40 OFL families into `research/artifacts`** (SL-05): network use of the public google/fonts repository.
- **Metric and verdict definition changes** (L1B-1 sets; L6B-4 thresholds; L4B-5 / L3B-5 weight-range field): propose in a gate report (invariant 8).
- **CLAUDE.md conflicts:** L3B-3 (hinting-emulator rule), L4A-1 (stage-1 wording), L3A-2 (no x/y scaling; killed).
- **Owner hardware** for real macOS / Windows captures (L7B-1), and the owner's OK for any crawl (L6A-2, L7B-5, L4B-3 survey).
