# Recommended architecture: TypeTrace v0.2

**In one sentence:** keep the render → fit → verify core. Feed it better evidence: a clean input, a
second, glyph-level retrieval channel, and the page's own context when there is one. Then make the
verdict honest about what the index cannot contain.

Numbers cite `EXPERIMENTS.md` ids. "Prototype" means `research/proto/` (run instructions in
`research/proto/README.md`); its results are in `04_results.md`.

## 1. Diagram

```mermaid
flowchart TD
    subgraph L0["L0 · Context and coverage router (product layer, not in typetrace/)"]
        URL["URL / CSS / extension mode:<br/>computed styles + webfont URL → exact answer"]
        OWN["User-supplied font file<br/>(fit locally, never indexed)"]
        CAT["Names-only catalogue for commercial fonts<br/>(name hint, never 'verified')"]
    end
    IMG["Screenshot + optional bbox, text, DPR"] --> H
    subgraph L1["L1 · Input hygiene"]
        H["Preprocess without spurious deskew<br/><b>(E3.SL-02: +6.1 pt on affected lines)</b>"]
        C["Colour endpoints robust at ≤16 device px<br/>(E1.7 bias +13.6% ink; fix untested, SL-04)"]
        D["DPR prior from context / image width<br/>(E1.4: CSS size 0.823 → 0.217 when DPR guessed)"]
    end
    H --> C --> D --> OCR["Tesseract OCR + case/confusable hypotheses"]
    OCR --> R1["Line retrieval: DINOv2 + LoRA v4 → top-10 designs"]
    OCR --> R2["<b>Glyph retrieval (new)</b>: 3.7M CNN per OCR box,<br/>summed log-prob over the line → top designs<br/>(E3.Q6: 0.887 vs 0.847 alone)"]
    R1 --> U["Union shortlist: hit 0 + glyph top-2 forced into refinement"]
    R2 --> U
    U --> FIT["Analysis-by-synthesis fit (unchanged): screen → refine → Powell<br/>D = L1 + chamfer + (1 − SSIM)"]
    ENV["Render-environment zoo: hinting none/light, integer advances,<br/>stem dilation δ (mac weight +10.8 pt E3.SL-10, +14.2 pt E4.3; upper bounds)"] -.-> FIT
    FIT --> FUS["Ranking: D + α·(sim gap) + λ·glyph penalty<br/>(λ = 0.02 tuned on synth-tune)"]
    R2 --> FUS
    FUS --> V["Verdict: match / equivalent set / approximate / unknown<br/>+ near-duplicate sets + OOD calibration (SL-08)"]
    V --> OUT["CSS + ranges (SL-03) + overlay / heatmap / per-glyph error<br/>unknown → closest open alternative (+ catalogue name hint)"]
    URL -.-> OUT
    OWN -.-> FIT
    CAT -.-> OUT
```

## 2. The layers, and the evidence for each

| layer | change vs v0.1 | evidence | status |
|---|---|---|---|
| L0 context | Use the page when we have it: URL mode reads computed styles and the webfont URL; a browser extension does the same on any page; a user-supplied font is fitted locally | Coverage study: in-index share of real queries ~41% (28–54%); a coverage miss is ~11× more frequent than a misidentification. Estimated gains: URL/CSS mode +12.5 pp, extension +9.5 pp, user-owned fonts +15 pp of verified answers (`01_problem_map.md` §5; estimates, not measurements) | design; not prototyped (product layer, outside `typetrace/`) |
| L1 hygiene | Switch off spurious deskew (measured: off; production: a much higher threshold or a confident-angle rule; also wire `ingest.deskew_threshold_deg`, today ignored but equal to the default); robust colour endpoints at small sizes; DPR prior | E3.SL-02 (a): 260 affected lines 0.731 → 0.792 (p 0.005), whole-val 0.881; E1.7 colour bias; E1.4 DPR | deskew **prototyped**; colour and DPR untested |
| L2 retrieval | Add a glyph-level channel and inject its top-2 designs into refinement | E3.Q6: glyph-only 0.887 vs 0.847 (p 0.0005), 1–3 chars +16; complementary on 72/135 failures; robust on mac_like (0.825 vs engine 0.767; Phase 4 data, `glyph_mac_like.parquet`) | **prototyped** |
| L3 fit | Unchanged core; add a stem-dilation environment to the zoo | E3.SL-10 (engine level): min-D selection fails the clean rule. E4.3 (inside the prototype): mac weight 0.500 → 0.642, size 0.650 → 0.775, clean worst net −1/120 | **prototyped on the 120-id pairs**; promising, needs a larger clean set or a per-line estimate |
| L4 ranking | Add λ × glyph log-prob penalty to the fused score; next a conditional logit | E3.Q6 fused 0.865 → 0.887 (p 0.0005) offline; E4.4: the rerank carries the glyph gain (0.900 without injection); E3.SL-08 (a) conditional logit non-Noto +10 (p 0.021) | glyph term **prototyped**; logit offline |
| L5 verdict | Calibrated ranges; recalibrated unknown gate; OOD handling | E3.SL-03 (a): tracking containment 0.773 → 0.897 at narrower widths (KEPT), JPEG class term for tracking; E3.SL-08 (b) OOD gate 0.901 < 0.93 and (c) near-duplicate sets KILLED; E4.2: the deskew fix shifts the unknown gate (recalibrate on synth-tune) | ranges offline-validated; OOD gate open |
| L6 output | Unknown → closest open alternative plus a name hint from descriptors or a names-only catalogue | E3.SL-12r: frozen glyph descriptors name held-out designs top-5 0.753 / top-1 0.537; coverage study: names-only catalogue +33 pp top-5 (estimate) | descriptor route proxy-tested |

## 3. Why this beats the alternatives

| alternative | why not (evidence) |
|---|---|
| **A better line embedding** (bigger ViT, more LoRA, more index strings) | Line retrieval R@10 is already 96.6% (M3). The retrieval-family ideas all draw on the same 61–79 failure lines, so their gains do not add up (red team, `02_redteam.md`). The glyph channel is different evidence: it is right on 72 of the 135 failures. |
| **End-to-end regression / a VLM** that outputs family + CSS | VLMs score 12–21% on font naming (coverage study). They produce no verification, which is TypeTrace's whole point, and invariant 7 bars them from `typetrace/`. |
| **Classification only** (WhatFontIs-style names) | It returns no parameters and no evidence. Its coverage edge comes from indexing commercial fonts, which brief §7 forbids. We take that edge through L0 (context) and L6 (names-only catalogue), not through the index. |
| **Restore the input** (denoise / upscale before fitting) | Pipeline rule 1 already forbids inventing detail. SL-07 tested degrade-the-template vs restore-the-input offline (`03_quick_tests.md`). |
| **Index commercial fonts** | Legally barred (brief §7). User-owned fonts are fitted locally and never indexed (L0). |
| **Always render a "Mac" template** | It hurts clean input: always-embolden lowers clean tracking by 7.5 pt (p 0.035, E3.SL-10). The environment has to be a fitted nuisance, not a default. |
| **Larger refinement budget only** (refine more files per family) | It covers the "screening drop" failures (28% of the 135) and the weight search (E1.7: the true static file reached refinement in 0/73 static weight errors). SL-01 was designed for this and is the highest-priority test that was not run. It belongs in v0.2 and does not conflict with any layer here. |

## 4. What the prototype implements

`research/proto/` implements L1 deskew, L2 glyph injection, L4 glyph rerank and the L3 dilation
zoo (on the 120-id pairs) without editing `typetrace/`. Everything is added through the research
plugin seams and monkeypatches:

- `glyph_topk.py`: glyph scores for any label set. It uses the engine's own Tesseract pass on the
  engine coverage map; no truth is used.
- `run_proto.py`: the shared sharded harness. It wraps `index.search_families` (injection) and
  `pipeline.fused_scores` (rerank). It loads `research.work.p3.l2b1.no_deskew` and, optionally, the
  embolden renderer.

The production change set it implies is small:

1. Switch off the spurious deskew for screenshot input. This was measured as "off"; a production
   rule (higher threshold or a confident-angle test) needs the owner's OK, because CLAUDE.md fixes
   0.5°. Then recalibrate `unknown_max_score` on synth-tune (E4.2).
2. Ship the glyph model (45 MB, ~40 ms per line on CPU) under `typetrace/index/glyph.py`, with
   its prototypes built at index time.
3. Add the injected designs to `hits` before refinement, and add `λ · glyph_penalty` in
   `verdict/fusion.py`. Config keys: `glyph.enabled`, `glyph.inject_m = 2`, `glyph.lambda = 0.02`,
   `fusion.refine_retrieval_top = 3`.

## 5. Known limits of this recommendation

- All identification numbers are synthetic (Chromium renders of indexed Google Fonts). Real-web
  accuracy (brief Q8) needs real labelled captures; none exist yet.
- The glyph model was trained on the 298 indexed families. On the open set the prototype does not
  raise false matches (0.050 vs 0.053, E4.2). Its raw similarity is a weak OOD signal (AUROC 0.790
  vs the engine's 0.915, E4.5).
- The environment zoo's selection rule passed inside the prototype on 120 lines (E4.3), but failed at engine level (E3.SL-10). It is not yet confirmed.
- The L0 coverage gains are web-research estimates with wide ranges, not measurements.
