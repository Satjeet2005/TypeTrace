# Split audit (2026-12-29): which split each calibration or tuning step read

Invariant 6: thresholds and λ are tuned on `synth-tune` only; `synth-unknown`, `synth-val` and
`synth-test` may be *reported*, never *fit*. "Fit" below means the value, or the form of the rule,
was chosen by looking at that split. Sources: scripts in this repo, `docs/reports/*.md`,
`docs/DECISIONS.md`, and the research branch (`research/FINAL_REPORT.md`, `EXPERIMENTS.md`,
`work/p3/q6_glyph/*`, `work/p3/RULES.md`).

| # | Parameter / decision | Where | Fit on | Reported on | Verdict |
|---|---|---|---|---|---|
| 1 | `unknown_sim_weight` w = 8.0 | `scripts/calibrate_verdict.py` (`cv_flagged`, "held-out flagged" sweep) | **synth-tune + synth-unknown** (w maximises the held-out flag rate) | synth-unknown, synth-val | **LEAK** (known; being redone) |
| 2 | `unknown_max_score` tau = 3.924 | same (`tau_for`, 3% of in-index tune) | synth-tune | synth-unknown | clean value, but only meaningful together with w (#1) |
| 3 | `match_max_d` = 0.6 | same (Wilson-95% lower bound on tune precision) | synth-tune for the value; **the rule form (Wilson bound instead of plain 95%) was chosen after reading synth-val** ("plain rule gives val precision 92.7%, so I used the lower bound"; the string is hard-coded in the script) | synth-val | **SOFT LEAK: val informed a design choice** |
| 4 | `equivalent_delta` = 0.1 | same | synth-tune | synth-val | clean |
| 5 | Fusion α (5/3/2/100) | M4 `bench m4-tune-fusion` | 395 synth-tune lines | synth-tune (other lines) | clean |
| 6 | λ_l1, fit params | `bench m4-tune-fit` | synth-tune | - | clean |
| 7 | `glyph_error_ok/warn` | `scripts/calibrate_glyph_error.py` | synth-tune (true params) | - | clean |
| 8 | Reported ranges (size 0.75 px, tracking 4.25 px) | ui-engine-followups.md | synth-tune reliable lines | synth-val | clean |
| 9 | LoRA adapter v4 | `scripts/train_retrieval.py`, `leakage_check.py` | indexed families only; text blocklisted against synth-tune (v3 leak fixed) | - | clean (tune families *are* training families, see limitation in the M7.0 plan) |
| 10 | Glyph variant (τ, head weight) and glyph λ = 0.02 (research) | `research/work/p3/q6_glyph/evaluate.py` | synth-tune only (`tune_glyph_grid.csv`, `tune_fusion_grid.csv`) | synth-val; val-λ sweep marked "not used" | clean |
| 11 | Conditional-logit reranker, OOD verdict (SL-08, research) | `work/p3/l2a2` | tune-trained; OOD tuned on simulated OOD; post-hoc 0.93-target config marked "val read, sensitivity only" | val | clean (reported only), and both parts were killed |
| 12 | **Research design choices**: deskew off, glyph channel kept, `refine_retrieval_top` 2→3, injection of top-2 designs | `research/EXPERIMENTS.md` E3.SL-02, E3.Q6, E4.1 | **arms and keep/kill decisions were made on synth-val** (pre-registered kill rules, but the data is val) | synth-val | **val used for design selection** (this is what `synth-val` is *for* per DECISIONS 2026-xx "research iteration", but it means val is no longer an untouched gate set) |
| 13 | Open-set numbers in `research/FINAL_REPORT.md` (0.553 / 0.513) | E0.2, E4.2 | inherit the w/tau of #1 | synth-unknown | **inherit the leak** |

Nothing read `synth-test`: `LOCKED_SUITES` guard in `bench/generators/synth.py`; no `synth-test`
data exists on disk (verifier check E4.6).

## Items that need the owner

* **#1** is handled by the agreed refit (simulated open set on synth-tune).
* **#3** was not known when the stop rule was written: a val reading changed *how* `match_max_d`
  is chosen. The number itself (0.6) comes from synth-tune.
* **#12** is a different class: synth-val is the research-iteration split, so the M7 gates measured
  on it are not clean confirmations of choices that were made on it (deskew off, glyph channel).
  Only the single frozen `synth-test` run is untouched.

## Guard (added in M7.0)

`tests/test_split_guard.py` fails if a script under `scripts/` or `bench/` named like a
calibration/tuning step reads `synth-unknown`, `synth-val` or `synth-test` for fitting
(allow-list of reporting-only readers).

## Resolution (M7.0, 2026-12-29)

| # | Action | Result |
|---|---|---|
| 1, 2 | `w`, `tau` re-derived on synth-tune with a simulated open set (rule in `docs/plans/M7.0.md`) | v0.1: w 8.0 / tau 3.924 (same w, now clean); v0.2: w 12 / tau 5.132 |
| 3 | `match_max_d` re-derived on tune under rule 2' (the written rule was vacuous, amendment A1 before any gate read); hard-coded val number removed from the script | v0.1 0.4, v0.2 0.35 (was 0.6) |
| 4-11 | unchanged (tune only / reported only) | - |
| 12 | fresh gate sets `synth-val2` / `synth-unknown2`; old val/unknown become diagnostic | gates of M7.0 measured there |
| 13 | open-set numbers re-measured on `synth-unknown2` (clean v0.1 baseline 0.633 correct-unknown, 0.010 false match) | 0.553 / 0.513 kept only as "leaked reference" |
| guard | `tests/test_split_guard.py` | calibration/tuning scripts cannot name held-out sets; gate suites only through `gate_read` |
