# B-verdict-real: what the real-capture set says about verdicts and weight

For Agent A (M7.2b, M7.3). Source: `data-b/real/web500` (1,442 scored rows, 212 pages; out_of_index 696 rows / 121 pages). Report only; nothing here was tuned. Full tables: `docs/reports/B-1.md`.

## 1. Out-of-index unknown rate

| engine | unknown | equivalent_set | approximate | match |
|---|---|---|---|---|
| v0.1 | 76.1% [72-80] | 11.5% | 10.7% | 1.7% |
| M7.0 | 43.7% [38-49] | 0.0% | 54.5% | 1.7% |
| M7.1 | 43.9% [39-49] | 0.0% | 54.5% | 1.6% |
| main | 43.9% [39-49] | 0.0% | 54.5% | 1.6% |

Paired change in `unknown`, v0.1 to M7.1: -32.1 pt [-38.0, -26.5]. The false-match rate (`match` on an out-of-index face) is about 1.6%, 11 rows, on par with v0.1.

## 2. Where the lost unknowns went

About 32 pt of out-of-index rows moved from `unknown` / `equivalent_set` to `approximate`. Split by whether another design sits within `equivalent_delta` (0.1) of the best (main engine):

| group | rows | unknown | approximate | match |
|---|---|---|---|---|
| rival within 0.1 | 647 | 45.0% | 55.0% | 0.0% |
| no rival within 0.1 | 49 | 30.6% | 46.9% | 22.4% |

Of the 379 `approximate` out-of-index rows, 356 have a rival within 0.1 ("Best guess: one of these") and **23 have none** (M7.3 "Likely match" candidates, 3.3% of out-of-index rows). In v0.1 the same count is 13 of 74.

Reading: nearly all lost unknowns became `approximate` with a rival, so the M7.3 wording would keep them honest. The 49 no-rival rows are few, and 11 of them are `match` on a face we do not index.

## 3. Weight skew on real rows (for M7.2b)

In_index rows with top-1 correct and a returned weight (main, n=256):

| true weight | rows | mean (pred - true) | median |
|---|---|---|---|
| <= 300 | 8 | +179 | +170 |
| 400 | 86 | +64 | +24 |
| 500 | 53 | +3 | +17 |
| 600 | 56 | +40 | +34 |
| >= 700 | 53 | +2 | +1 |

Over all in_index rows with a weight, the mean error is +50 and the median +22. Real pages lean toward heavy text that is light or regular in truth, and the engine overshoots on exactly those: light and regular text reads one to two steps too heavy. Bold is fine. `weight_exact_given_family` is 59.1% [49-69] against 90% on synthetic data. Cause candidates, not tested: browser gamma/contrast on light-on-dark text, and small sizes (<= 14 px) where stroke width is under 1.5 device px.

## 4. Static families returned no weight (fixed on main)

On v0.1 through M7.1, 80-84 in_index rows had `pred_weight` empty while `pred_wclass` (OS/2 class of the predicted file) was set. Three examples, M7.1:

| page | family | predicted file | pred_wclass | true weight | pred_weight |
|---|---|---|---|---|---|
| monday.com | Poppins | Poppins-Regular.ttf | 400 | 400 | none |
| monday.com | Poppins Light | Poppins-Light.ttf | 300 | 300 | none |
| monday.com | Poppins | Poppins-Regular.ttf | 400 | 400 | none |

On `main` (static-weight fix 380d747) this count is 0. The scorer credits a static answer with the file's class for every version, so `weight_exact` is comparable across columns, and `main` equals M7.1 on it.
