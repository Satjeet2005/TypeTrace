# Phase 4: prototype results

Prototype = TypeTrace v0.1 + three changes from Phase 3, added through plugins without editing
`typetrace/` (`research/proto/README.md`):

1. **No spurious deskew** (E3.SL-02): the preprocess runs with the deskew threshold off on level
   input.
2. **Glyph injection** (E3.Q6): the glyph model's top-2 designs are inserted after retrieval hit 0,
   and `fusion.refine_retrieval_top = 3`, so they always reach refinement.
3. **In-engine glyph rerank** (E3.Q6): `fused += 0.02 × (lp_max − lp[group])`. λ and the scoring
   variant were tuned on synth-tune only.

Optionally: 4. **Dilation zoo** (E3.SL-10): a second fit with FT_Outline_Embolden 0.4 device px,
with selection by the lower D. It was tested only on the 120-id mac_like / clean pairs.

Runs: `research/eval/queue_p4.sh`. Comparisons: `research/proto/report_p4.sh` → `research/artifacts/proto/cmp_*.md`.
Wilson 95% intervals; paired exact McNemar. Latency is measured with 6 shards running concurrently.
That inflates every run equally, so compare latencies only between rows.

## 1. Headline: synth-val, all 1,000 lines (E4.1)

| metric | v0.1 `baseline` | no-deskew `p3_l2b1_basend` | **prototype `proto_v1`** | prototype vs v0.1 (gained / lost, p) | prototype vs no-deskew |
|---|---|---|---|---|---|
| family top-1 | 0.865 [0.842, 0.885] | 0.881 [0.859, 0.900] | **0.903 [0.883, 0.920]** | +55 / −17, p < 0.0001 | +36 / −14, p 0.0026 |
| family top-5 | 0.932 | 0.938 | **0.962** | +34 / −4, p < 0.0001 | +25 / −1, p < 0.0001 |
| weight exact | 0.753 | 0.758 | **0.770** | +38 / −21, p 0.036 | +21 / −9, p 0.043 |
| size ±1 CSS px | 0.822 | 0.839 | **0.840** | +37 / −19, p 0.022 | 8 / 7, p 1.0 |
| tracking ±0.01 em | 0.757 | 0.778 | **0.778** | +42 / −21, p 0.011 | 8 / 8, p 1.0 |
| `match` share (precision) | 0.616 (0.992) | — | **0.648 (0.994)** | | |
| `approximate`: family correct | 0.687 | — | **0.754** | | |
| false `unknown` | 0.038 | 0.030 | **0.032** | | |
| latency p50 / p95 (6 shards concurrent) | 7.43 / 31.3 s | 7.38 / 31.3 s | **8.25 / 37.2 s** | +11% / +19% | |

Top-5 caveat: injection raises the mean candidates per line from 3.89 to 4.59 (verifier). Part
of the top-5 gain is therefore mechanical: the glyph model's top-2 are always among the
candidates.

Sources: `research/artifacts/runs/{baseline,p3_l2b1_basend,proto_v1}/metrics.md`,
`research/artifacts/proto/cmp_baseline__proto_v1.md`, `cmp_p3_l2b1_basend__proto_v1.md`.
Size and tracking columns are the harness's per-line `*_ok` columns: size ±1 CSS px and
tracking ±0.01 em, on all lines. The identifiable-only gate numbers are in each `metrics.md` (prototype:
size 0.842, tracking 0.794).

**Pre-registered verdict (E4.1): KEPT.** The gain over the no-deskew baseline is +2.2 pt, at least
+1.5 with p < 0.05, and no parameter metric loses.

## 2. Slices (prototype vs v0.1, family top-1)

| slice | n | v0.1 | prototype | gained / lost | p |
|---|---|---|---|---|---|
| clean (no degradation, > 24 device px) | 655 | 0.892 | 0.925 | 29 / 7 | 0.0003 |
| **small ≤ 24 device px** | 100 | 0.590 | **0.760** | 18 / 1 | **0.0001** |
| **1–3 characters** | 144 | 0.653 | **0.757** | 20 / 5 | **0.004** |
| 4–6 characters | 233 | 0.893 | 0.931 | 13 / 4 | 0.049 |
| 7–15 characters | 342 | 0.918 | 0.942 | 14 / 6 | 0.115 |
| 16+ characters | 281 | 0.886 | 0.907 | 8 / 2 | 0.109 |
| JPEG | 137 | 0.876 | 0.876 | 6 / 6 | 1.0 |
| downscaled | 156 | 0.821 | 0.846 | 8 / 4 | 0.39 |
| display / handwriting | 125 | 0.928 | 0.928 | 2 / 2 | 1.0 |
| light / thin (w ≤ 300) | 148 | 0.845 | 0.905 | 12 / 3 | 0.035 |
| DPR 1 | 316 | 0.801 | 0.867 | 28 / 7 | 0.0005 |
| DPR 2 | 360 | 0.900 | 0.922 | 15 / 7 | 0.13 |
| DPR 3 | 324 | 0.889 | 0.917 | 12 / 3 | 0.035 |

The gains concentrate where v0.1 was weakest: small text (+17 pt) and short strings (+10.4 pt).
JPEG is unchanged: its losses are size and tracking, a search problem (E3.SL-07). Display fonts
were already at 0.928.

## 3. Ablation: which component carries the gain (E4.4)

Family top-1 on the same 1,000 val lines (`research/proto/ablate.py` → `research/artifacts/proto/ablation.md`).
The two middle arms are computed offline from stored per-candidate fused scores. They change only
the family, not the fitted parameters.

| arm | family top-1 [95% CI] | gained / lost vs v0.1 | p |
|---|---|---|---|
| v0.1 | 0.865 [0.842, 0.885] | — | — |
| + no-deskew | 0.881 [0.859, 0.900] | +23 / −7 | 0.005 |
| + no-deskew + glyph rerank (no injection, offline) | 0.900 [0.880, 0.917] | +47 / −12 | < 0.0001 |
| + no-deskew + glyph injection only (penalty removed, offline; also includes `refine_retrieval_top` 2 → 3) | 0.883 [0.862, 0.901] (0.882 with the engine's tie-break on id 763) | +27 / −9 | 0.004 |
| + no-deskew + injection + rerank (**prototype**) | **0.903 [0.883, 0.920]** | +55 / −17 | < 0.0001 |

**Reading:**

- No-deskew gives +1.6 pt.
- The glyph rerank gives about +1.9 pt more.
- Injection on its own adds almost nothing (+0.2). Combined with the rerank it adds +0.3 more.
- The full prototype lifts top-5 from 0.938 (no-deskew) to 0.962.

Injection matters as a recall safeguard: it brings in candidates that the rerank can then choose.
The reranker without injection still reaches 0.900, which is 92% of the prototype's gain over
v0.1. So a cheaper production variant would keep most of the gain: glyph rerank only (~40 ms per
line for the glyph model), without the extra refinement that costs about +11% p50 latency here.

## 4. Renderer mismatch: macOS-like input (E4.3)

The same 120 val ids were rendered as `mac_like` (stem darkening 0.4 device px + gamma 1.8), with
clean twins as the no-harm control. The zoo fits each line twice, with the plain and the dilated
(0.4 device px) renderer, and keeps the lower D.

| run (mac_like, n = 120) | family top-1 | weight | size ±1 | tracking ±0.01 em |
|---|---|---|---|---|
| v0.1 `rm_mac_like` | 0.767 | 0.500 | 0.650 | 0.517 |
| prototype, no dilation `proto_mac_e0` | **0.833** (+8 / −0, p 0.008) | 0.525 | 0.717 (p 0.008) | 0.508 |
| prototype, always dilate `proto_mac_e04` | 0.817 | **0.683** (+23 / −1, p < 0.0001) | 0.783 | 0.642 |
| **prototype + zoo (min D)** `proto_mac_zoo` | 0.825 (p 0.016) | **0.642** (+17 / −0, p < 0.0001) | **0.775** (p 0.0007) | **0.608** (p 0.052) |
| (matched clean ids, v0.1) `base_clean120` | 0.875 | 0.775 | 0.808 | 0.792 |

| run (clean twins of the same ids, n = 120) | family top-1 | weight | size ±1 | tracking ±0.01 em |
|---|---|---|---|---|
| v0.1 `base_clean120` | 0.875 | 0.775 | 0.808 | 0.792 |
| prototype, no dilation `proto_clean_e0` | 0.908 | 0.775 | 0.825 | 0.792 |
| prototype, always dilate `proto_clean_e04` | 0.917 | 0.750 | 0.825 | **0.700** (7 / 18, p 0.043) |
| **prototype + zoo (min D)** `proto_clean_zoo` | 0.908 | 0.783 | 0.850 | 0.783 |

Zoo vs the prototype without dilation, paired:

- **mac_like:** weight +15 / −1 (p 0.0005), tracking +18 / −6 (p 0.023), top-1 −1 line.
- **clean:** top-1 0 / 0, weight 3 / 2, size 3 / 0, tracking 2 / 3. The worst net is −1, so it
  passes the pre-registered no-harm rule (net loss of 2 or more out of 120).

**Reading:**

1. The prototype without dilation (no-deskew + glyph) raises mac_like top-1 from 0.767 to 0.833.
   That recovers 6.6 of the 10.8 pt that v0.1 lost against clean (0.875). The gap to the
   prototype's own clean result is 7.5 pt (0.833 vs 0.908). This fits the glyph model's robustness
   (glyph-only 0.825 on mac_like vs 0.900 on the same clean ids).
2. Dilation is what fixes the parameters: weight +14.2 and size +12.5 pt over v0.1.
3. Always dilating costs 9 pt of tracking on clean input, so selection is necessary.
4. **Caveat (verifier):** the zoo's 0.4 device px dilation is exactly the stroke width the mac_like
   set was generated with (`research/eval/make_variants.py`). The mac_like gains are therefore an
   optimistic upper bound for a fixed dilation. A real system must estimate the dilation per line
   or per OS.
5. Inside the prototype, min-D selection passes the clean rule on this sample. At engine level
   (E3.SL-10, v0.1 + dilation) the same rule failed it (−2 weight, −4 tracking net). n = 120 is
   small, so **treat the zoo as promising, not confirmed**. The integration plan (M7.4) keeps the
   per-line environment estimate as the target design.
6. Renderer mismatch still costs 14 pt of weight and 17 pt of tracking against clean (0.642 vs
   0.783; 0.608 vs 0.783). The environment layer is the largest open parameter gap.

## 5. Open set: 30 held-out families, 300 lines (E4.2)

| metric | v0.1 `openset` | prototype `proto_open` |
|---|---|---|
| correct `unknown` | 0.553 [0.497, 0.609] | 0.513 [0.457, 0.569] |
| **false `match`** | **0.053 (16/300)** | **0.050 (15/300)** |
| `approximate` (closest open alternative) | 117 | 130 |
| nearest open alternative D, median / p90 | 1.197 / 1.887 | 1.180 / 1.919 |

**Pre-registered verdict: KEPT.** False matches did not rise (rule: ≤ 0.063).

Correct-unknown fell by 4 pt (lost 18 / gained 6, p 0.023). An offline counterfactual attributes
this to **no-deskew, not the glyph layer** (`research/proto/open_decomp.py` →
`research/artifacts/proto/open_decomp.json`; the replayed gate reproduces all 300 stored verdicts).
There is no real no-deskew-only open-set run; the arm-(b) run of E3.SL-02 was not completed. So we
bound the glyph layer's effect with two approximations:

| no-glyph approximation | unknown | v0.1 → approximation (deskew effect) | approximation → prototype (glyph effect) |
|---|---|---|---|
| glyph penalty removed, injected designs kept | 0.497 | lost 18 / gained 1, p 0.0001 | +8 / −3, p 0.23 |
| glyph penalty removed and injected designs dropped | 0.513 | lost 21 / gained 9, p 0.043 | 14 / 14, p 1.0 |

Under both, the glyph layer has no significant net effect on the unknown rate, and the drop
appears with the deskew fix.

No-deskew lowers D on held-out lines too, under a gate threshold (`unknown_max_score = 3.924`)
calibrated with deskew on. The fix is to recalibrate the threshold on synth-tune after the deskew
fix (milestone M7.0). This is also an example of an "obvious" bug fix that shifts a calibrated
operating point.

Glyph similarity alone is a weaker out-of-library signal than the engine's own score: AUROC 0.790
vs 0.915 (E4.5). So the glyph channel should not drive the unknown gate.

## 6. Paid-font proxy (brief §8; E3.SL-12r, E0.2)

The 30 held-out families stand in for paid fonts: names known, files unavailable at query time.
Three behaviours matter:

1. **Saying `unknown` honestly:** 0.513 correct `unknown` and 0.050 false `match` (§5).
2. **Offering a measured free alternative:** every non-unknown answer carries its D. The median D
   to the nearest open alternative is 1.18. On val, the median D is 0.086 for correctly
   identified lines and 0.061 for `match` verdicts (`proto_v1`). That D tells
   users how close the alternative is.
3. **Naming without files (fingerprint protocol):** with descriptors from the frozen glyph encoder,
   built from the held-out files in a separate gallery, the exact family is top-1 for
   **0.537 [0.480, 0.592]** of lines and top-5 for **0.753 [0.702, 0.799]**. In-index queries are
   not crowded: 0.887 → 0.887 glyph-only (`research/work/p3/l5b1/fingerprint_proxy.json`).

**Validity limits of the proxy:**

- The held-out fonts are open Google Fonts, not commercial designs.
- A real catalogue is 10⁴–10⁵ designs, not 295 (265 indexed groups + 30 proxies).
- Queries are synthetic Chromium renders.
- The descriptors come from the very files that rendered the queries.

## 7. Independent verification (E4.6)

An independent verifier agent started from `research/proto/README.md` only. It re-derived the
numbers with its own code (`research/artifacts/verify/`).

**All 7 checks PASS:**

1. Glyph-only top-1 is 0.887. The rerun output is byte-identical.
2. Regenerated `metrics.md` and `metrics.json` are identical for baseline, basend, proto_v1 and
   proto_open. Family top-1 from `pred_slug` matches on 1000/1000 rows.
3. Paired comparisons reproduce: +55 / −17 (p 8e-6) and +36 / −14 (p 0.0026).
4. The ablation table reproduces. Replaying with λ = 0 reproduces the stored winners on 1000/1000
   lines.
5. Integrity:
   - synth-test is not on disk, and every reference to it in the code is a refusal guard;
   - the glyph model trains only on the 1,484 indexed instances (265 groups), with no overlap with
     the 30 held-out families by slug, group, name or file;
   - λ = 0.02 and the scoring variant are argmaxes on synth-tune. λ = 0.1 would have been better
     on val, so there is no sign of val tuning.
6. All open-set, mac_like and clean-twin numbers reproduce, including both zoo selections (95 / 25
   dilated picks).
7. Determinism: a 12-line re-run with 2 shards instead of 6 matches proto_v1 exactly on
   `pred_group`, `pred_weight`, `pred_size_css`, `pred_tracking_em`, `d`, verdict and `cand_json`.

**Corrections the verifier asked for. All are applied in this document and in `FINAL_REPORT.md`:**

- **The dilation strength equals the mac_like generator's stroke.** The zoo dilates by 0.4 device
  px; `make_variants.py` renders mac_like with a 0.4 device px `-webkit-text-stroke`. The mac_like
  zoo gains are therefore an **optimistic upper bound** for a fixed dilation. A deployed system has
  to estimate the dilation (§4).
- **The open-set attribution was a counterfactual without a script.** It is now
  `research/proto/open_decomp.py`, and §5 reports both approximations.
- **Top-5 gains are partly mechanical.** Injection raises the candidates per line from 3.89 to
  4.59 (§1).
- **The ablation's "injection only" arm also includes `refine_retrieval_top` 2 → 3.** One line
  (id 763) is an exact D tie between notomusic and notosansbuhid. With the engine's path
  tie-break, the arm would read 0.882 instead of 0.883. The identical D also suggests a missing
  equivalence group.
- **The group count.** The index has 298 families in **265** equivalence groups. The
  fingerprint-proxy gallery is therefore 265 + 30 = 295 designs, not "328" as first written.
- **Metric semantics.** The inherited "weight exact" means within ±50 on variable fonts and does
  not require the family to be correct (`bench/m4_eval.py`).


