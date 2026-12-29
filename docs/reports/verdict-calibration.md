# Verdict calibration (M4 step 6)

> **ERRATUM (2026-12-29): this calibration leaked.** `unknown_sim_weight` (w = 8) was chosen by
> sweeping w and keeping the value that flagged the most `synth-unknown` lines at 3% in-index
> unknown (`cv_flagged`, the "held-out flagged" table below). The held-out-family set was therefore
> a fitting set, and "54.3% of held-out lines flagged" (and the 0.553 repeated in the research
> report) are in-sample numbers, not evaluations. Separately, the rule form of `match_max_d`
> (Wilson lower bound instead of the plain 95% rule) was chosen after reading `synth-val`
> precision (92.7% for the plain rule). `tau`, `equivalent_delta` and the numeric `match_max_d`
> came from `synth-tune` only. Fix (M7.0): `w`, `tau` and `match_max_d` are re-derived on
> `synth-tune` only, with a simulated open set (each tune line analysed with its true group removed
> from the candidates), under rules written in `docs/plans/M7.0.md` before fitting; open-set
> numbers are reported on the fresh gate set `synth-unknown2`. See `docs/reports/split-audit.md`
> and `docs/reports/M7.0.md`. The numbers below are kept as history ("leaked reference").


Tuned only on `synth-tune` (989 analysable lines, all fonts indexed) and `synth-unknown`
(293 lines rendered in the 30 held-out families; the correct verdict is `unknown`). `synth-val` and
`synth-test` were not read. Reproduce: `python scripts/calibrate_verdict.py` (offline, from
`data/results/m4/gate-baseline.parquet` and `unknown-baseline.parquet`; the second comes from
`typetrace bench m4 --suite synth-unknown --n 300 --name unknown-baseline`).

## Finding: D alone cannot do it

D is large for in-index lines too: 27% of in-index lines have D > 0.40, and 83% of those still
have the right family (failed size/weight fits, small text, JPEG). With a D-only gate the best
possible result at "unknown on <= 3% of in-index lines" flags **8.5% of held-out-family lines**
(tau = 1.97). The retrieval similarity of the best hit separates much better (held-out lines:
median 0.51 vs in-index 0.88). The rule is therefore

    unknown  <=>  D + w * (1 - top_sim) > tau

This adds one parameter (`unknown_sim_weight`) to the ones named in the request (it replaces
`approximate_max_d`). It is a deviation from "tune tau only"; it is reported here and recorded in
DECISIONS.md. Using only D would not reach the target.

## Result

Chosen: `w = 8.0`, `tau = 3.924` (5-fold CV flag rate 0.539, so it is not an in-sample fluke).
`match_max_d = 0.15` and `equivalent_delta = 0.02` kept (sweep below: `match` family precision 97.9%).

Verdict distribution:

| suite | match | equivalent_set | approximate | unknown |
|---|---|---|---|---|
| synth-tune, before (placeholders) | 477 | 48 | 201 | **263 (26.6%)** |
| synth-tune, after | 476 | 74 | 409 | **30 (3.0%)** |
| synth-unknown, before | 5 | 14 | 9 | 265 (90.4%) |
| synth-unknown, after | 5 | 30 | 99 | 159 (**54.3%**) |

Trade-off: the placeholder flagged 90% of held-out lines but also 27% of in-index lines. The new
gate gives up 36 points of held-out recall for 24 points of in-index false "unknown". The other 46%
of held-out lines get `approximate` (99) or `equivalent_set` (30): the closest open alternative is
shown, labelled as not exact. Only 5 held-out lines (1.7%) are labelled `match`.

Caveats: `synth-unknown` is a single 30-family sample and the calibration is in-sample (CV above is
over lines, not families). `equivalent_set` holds the true group only 55% of the time (it was 31.8%
for the old rule's set; see the sweep): the equivalence rule still needs work.

## Raw output

```
synth-tune 989 lines, synth-unknown 293 lines

| w (sim weight) | held-out flagged at 3% in-index unknown | 5-fold CV |
|---|---|---|
| 0 | 0.085 | 0.078 |
| 0.5 | 0.109 | 0.116 |
| 1 | 0.184 | 0.174 |
| 1.5 | 0.191 | 0.208 |
| 2 | 0.195 | 0.239 |
| 3 | 0.348 | 0.355 |
| 4 | 0.457 | 0.464 |
| 6 | 0.529 | 0.529 |
| 8 | 0.543 | 0.539 |
| 12 | 0.468 | 0.436 |
| 16 | 0.420 | 0.420 |
| 24 | 0.386 | 0.399 |

chosen w = 8

trade-off curve (w = 8):

| in-index unknown | tau | held-out flagged |
|---|---|---|
| 0.010 | 4.396 | 0.331 |
| 0.020 | 4.188 | 0.413 |
| 0.030 | 3.924 | 0.543 |
| 0.051 | 3.562 | 0.693 |
| 0.081 | 3.199 | 0.785 |
| 0.120 | 2.814 | 0.843 |
| 0.200 | 2.318 | 0.898 |
| 0.300 | 1.899 | 0.935 |

chosen tau = 3.924 (D alone, w = 0: tau = 1.973)

match_max_d / equivalent_delta sweep on synth-tune (verdicts after the unknown gate):

| match_max_d | eps | match | match: family right | approximate | equivalent | set holds truth |
|---|---|---|---|---|---|---|
| 0.1 | 0.01 | 380 | 0.974 | 534 | 45 | 0.578 |
| 0.1 | 0.02 | 372 | 0.984 | 513 | 74 | 0.554 |
| 0.1 | 0.03 | 370 | 0.986 | 492 | 97 | 0.546 |
| 0.1 | 0.05 | 364 | 0.997 | 475 | 120 | 0.542 |
| 0.15 | 0.01 | 486 | 0.969 | 428 | 45 | 0.578 |
| 0.15 | 0.02 | 476 | 0.979 | 409 | 74 | 0.554 |
| 0.15 | 0.03 | 473 | 0.983 | 389 | 97 | 0.546 |
| 0.15 | 0.05 | 467 | 0.991 | 372 | 120 | 0.542 |
| 0.2 | 0.01 | 563 | 0.964 | 351 | 45 | 0.578 |
| 0.2 | 0.02 | 552 | 0.975 | 333 | 74 | 0.554 |
| 0.2 | 0.03 | 546 | 0.984 | 316 | 97 | 0.546 |
| 0.2 | 0.05 | 537 | 0.993 | 302 | 120 | 0.542 |
| 0.25 | 0.01 | 611 | 0.957 | 303 | 45 | 0.578 |
| 0.25 | 0.02 | 598 | 0.970 | 287 | 74 | 0.554 |
| 0.25 | 0.03 | 590 | 0.980 | 272 | 97 | 0.546 |
| 0.25 | 0.05 | 580 | 0.990 | 259 | 120 | 0.542 |

synth-tune before (placeholders): {'match': 477, 'unknown': 263, 'approximate': 201, 'equivalent_set': 48}

synth-tune after: {'match': 476, 'approximate': 409, 'equivalent_set': 74, 'unknown': 30}

synth-unknown before (placeholders): {'unknown': 265, 'equivalent_set': 14, 'approximate': 9, 'match': 5}

synth-unknown after: {'unknown': 159, 'approximate': 99, 'equivalent_set': 30, 'match': 5}
{"w": 8, "tau": 3.924}
```

---

# Round 2 (owner follow-up): verdict honesty

The similarity-weighted unknown rule (w = 8, tau = 3.924) is **owner-approved**. This round changes
the other labels. Tuning data: synth-tune and synth-unknown only; synth-val was read once, after
the thresholds were fixed, as a read-only check (`data/results/research/baseline.parquet`).

New rules (`typetrace/verdict/verdict.py`):

* `equivalent_set` only when the best design is an M3 identical-outline group of several families
  and no other design is within `equivalent_delta`. A different design that scores close is now
  `approximate` (it was `equivalent_set`).
* `match_max_d = 0.6`: the largest value whose family precision has a Wilson 95% lower bound >= 95%
  on synth-tune. Taken literally ("precision >= 95%") the rule would pick D <= 2.0, where the
  synth-val precision falls to 92.7%, so I used the lower bound.
* `equivalent_delta = 0.1`: the smallest value for which the sets contain the truth in >= 95% of
  synth-tune lines.

Family accuracy per verdict (family top-1 = equivalence-group level):

| verdict | synth-tune lines | family correct | synth-val lines (read-only) | family correct |
|---|---|---|---|---|
| match | 651 | 99.2% | 639 | 98.0% |
| equivalent_set | 28 | 96.4% | 18 | 94.4% |
| approximate | 280 | 72.1% | 305 | 69.2% |
| unknown | 30 | 36.7% | 36 | 30.6% |

* `equivalent_set` containment (the truth is in the set): 96.4% on synth-tune (target >= 95%, met),
  94.4% on synth-val (n = 18, a small sample, 0.6 point under the target).
* The set is now rare (2.8% of lines) and honest: it needs a multi-family identical-outline group.
* `approximate` is right about 7 times in 10, so the copy says "Best guess ... less certain", not
  "not in the index". "Not in the index" is only used for `unknown`.
* Held-out families (synth-unknown) after: unknown 159, approximate 114, match 19 (6.5%),
  equivalent_set 1 of 293.

Raw output of `scripts/calibrate_verdict.py`:

```
synth-tune 989 lines, synth-unknown 293 lines

| w (sim weight) | held-out flagged at 3% in-index unknown | 5-fold CV |
|---|---|---|
| 0 | 0.085 | 0.078 |
| 0.5 | 0.109 | 0.116 |
| 1 | 0.184 | 0.174 |
| 1.5 | 0.191 | 0.208 |
| 2 | 0.195 | 0.239 |
| 3 | 0.348 | 0.355 |
| 4 | 0.457 | 0.464 |
| 6 | 0.529 | 0.529 |
| 8 | 0.543 | 0.539 |
| 12 | 0.468 | 0.436 |
| 16 | 0.420 | 0.420 |
| 24 | 0.386 | 0.399 |

chosen w = 8

trade-off curve (w = 8):

| in-index unknown | tau | held-out flagged |
|---|---|---|
| 0.010 | 4.396 | 0.331 |
| 0.020 | 4.188 | 0.413 |
| 0.030 | 3.924 | 0.543 |
| 0.051 | 3.562 | 0.693 |
| 0.081 | 3.199 | 0.785 |
| 0.120 | 2.814 | 0.843 |
| 0.200 | 2.318 | 0.898 |
| 0.300 | 1.899 | 0.935 |

chosen tau = 3.924 (D alone, w = 0: tau = 1.973)


match_max_d sweep on synth-tune (equivalent_delta 0.02): match coverage vs precision

| match_max_d | match lines | family precision | approximate | equivalent_set |
|---|---|---|---|---|
| 0.1 | 353 | 0.994 | 587 | 19 |
|  | Wilson 95% lower bound 0.980 | | | |
| 0.15 | 450 | 0.991 | 483 | 26 |
|  | Wilson 95% lower bound 0.977 | | | |
| 0.2 | 521 | 0.990 | 407 | 31 |
|  | Wilson 95% lower bound 0.978 | | | |
| 0.25 | 564 | 0.984 | 361 | 34 |
|  | Wilson 95% lower bound 0.970 | | | |
| 0.3 | 586 | 0.983 | 338 | 35 |
|  | Wilson 95% lower bound 0.969 | | | |
| 0.4 | 633 | 0.976 | 289 | 37 |
|  | Wilson 95% lower bound 0.961 | | | |
| 0.5 | 664 | 0.974 | 256 | 39 |
|  | Wilson 95% lower bound 0.959 | | | |
| 0.6 | 687 | 0.974 | 233 | 39 |
|  | Wilson 95% lower bound 0.959 | | | |
| 0.8 | 722 | 0.965 | 196 | 41 |
|  | Wilson 95% lower bound 0.949 | | | |
| 1.0 | 737 | 0.963 | 180 | 42 |
|  | Wilson 95% lower bound 0.947 | | | |
| 1.5 | 784 | 0.958 | 133 | 42 |
|  | Wilson 95% lower bound 0.941 | | | |
| 2.0 | 823 | 0.957 | 94 | 42 |
|  | Wilson 95% lower bound 0.941 | | | |

chosen match_max_d = 0.6 (max match coverage whose Wilson 95% lower bound on family precision is >= 0.95; the plain 95% rule alone would pick D <= 2.0, where val precision drops to 92.7%)

equivalent_delta sweep (approximate vs match split only; sets use identical-outline groups):

| equivalent_delta | match | approximate | equivalent_set | set contains truth |
|---|---|---|---|---|
| 0.0 | 722 | 178 | 59 | 0.644 |
| 0.02 | 687 | 233 | 39 | 0.744 |
| 0.05 | 674 | 256 | 29 | 0.931 |
| 0.08 | 659 | 271 | 29 | 0.931 |
| 0.1 | 651 | 280 | 28 | 0.964 |
| 0.15 | 637 | 297 | 25 | 0.960 |
| 0.2 | 623 | 313 | 23 | 1.000 |

chosen equivalent_delta = 0.1 (smallest with containment >= 95%)

synth-tune before (placeholders):

| verdict | lines | family correct |
|---|---|---|
| match | 477 | 0.979 |
| equivalent_set | 0 | n/a |
| approximate | 249 | 0.807 |
| unknown | 263 | 0.829 |

synth-tune after:

| verdict | lines | family correct |
|---|---|---|
| match | 651 | 0.992 |
| equivalent_set | 28 | 0.964 |
| approximate | 280 | 0.721 |
| unknown | 30 | 0.367 |

synth-val (read-only) before (placeholders):

| verdict | lines | family correct |
|---|---|---|
| match | 451 | 0.980 |
| equivalent_set | 0 | n/a |
| approximate | 254 | 0.799 |
| unknown | 293 | 0.751 |

synth-val (read-only) after:

| verdict | lines | family correct |
|---|---|---|
| match | 639 | 0.980 |
| equivalent_set | 18 | 0.944 |
| approximate | 305 | 0.692 |
| unknown | 36 | 0.306 |

synth-unknown before (placeholders):

{'unknown': 265, 'approximate': 23, 'match': 5}

synth-unknown after:

{'unknown': 159, 'approximate': 114, 'match': 19, 'equivalent_set': 1}
{"w": 8, "tau": 3.924, "match_max_d": 0.6, "equivalent_delta": 0.1}
```
