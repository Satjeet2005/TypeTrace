# Research guide

How to run an experiment on the TypeTrace engine without touching the gated data. Baseline: `m4-baseline` (see `docs/reports/M4.md`). Open goals: weight exact ≥ 90%, size ±1 CSS px ≥ 90% (identifiable lines), tracking ±0.01 em ≥ 80% (identifiable lines), seed coverage ≥ 99.5%.

## Data rules (invariant 6)

| Suite | Use | Rule |
|---|---|---|
| `synth-tune` (1,000, seed 1001) | Tune thresholds, λ, fusion α. Gate numbers are reported on it | Free to use |
| `synth-val` (1,000, seed 4001) | Research iteration and ablations. Same distribution and string pool as tune, fresh samples | Free to use. Prefer it for judging an idea, so tune does not get over-fitted |
| `synth-hinted` (200, seed 3001) | Chromium `full` hinting | Reporting only, never tuned or gated |
| `synth-test` (4,000, seed 2001, held-out vocabulary) | The final frozen run (M5) | **Locked.** `load_labels("synth-test")` raises `SuiteLockedError` outside `frozen_test_access`; `bench run --suite synth-test --frozen` is the only entry point and appends to `docs/reports/test_runs.md`. `bench research` refuses it |

Generate suites with `typetrace bench gen --suite synth-val` (Chromium; needs `data/fonts`). `synth-test` is generated in M5.

## Swapping the scorer or renderer

Two seams, selected by name in `[research]` (`configs/default.toml`) or with `--set`:

- **Scorer**: `(obs, ren, config, placed, glyph_off) -> Terms`; returns the objective terms and `d`. Default `objective.objective`.
- **Renderer**: `(text, font, params, config, cache) -> RenderResult`. Default `render.render`.

```python
# my/experiment.py
from dataclasses import replace
from typetrace.fit.plugins import register_scorer
from typetrace.fit.objective import objective, Terms


@register_scorer("l1_heavy")
def l1_heavy(obs, ren, config=None, placed=None, glyph_off=None) -> Terms:
    t = objective(obs, ren, config, placed, glyph_off)
    return replace(t, d=2 * t.l1 + t.chamfer + t.ssim_loss)
```

```bash
uv run --no-sync typetrace bench research l1_heavy \
  --set 'research.plugins=["my.experiment"]' --set 'research.scorer="l1_heavy"'
```

The module must be importable (repo root on `PYTHONPATH`). The renderer is used for every render in the fit, seed and window code. Keep the cache key in mind: a plugin renderer must not share glyph-cache entries with the default one if the pixels differ.

Rules for plugins: deterministic (same input, same output), no network, no file writes, units in names. They live outside `typetrace/` (under `research/` or your own package) until an experiment is adopted.

## Running

```bash
# 1. baseline once per code change you want to compare against (writes data/results/research/baseline.*)
uv run --no-sync typetrace bench research baseline
# 2. an experiment (compared with the baseline automatically)
uv run --no-sync typetrace bench research my-idea --set search.seed_spread_max=0.2
```

Output: `data/results/research/<name>.parquet`, `<name>.md` (gate metrics on identifiable lines, per-line-type tables) and `<name>.compare.md`.

## Judging a result

Use the paired rule, not point estimates: a bucket is **worse** if it loses ≥ 3 lines net **and** an exact McNemar test on the same lines gives p < 0.1. Same for better. Report gains with the p value and the bucket (character count 1–3 / 4–6 / 7–15 / 16+). Sampling error on 1,000 lines is about ±1.2 points, so differences under that are noise.

Split an improvement claim into optimiser and objective effects with `bench/m4_split.py` (`D` at the true parameters vs `D` at the found ones). Known findings so far are in `docs/DECISIONS.md` (steps 3b, 4, 5) and the "Open gaps" section of `docs/reports/M4.md`.

## Resource etiquette

The machine is memory-tight (about 15 GB, heavy swap). Use `--workers 4` if anything else is running, and use `uv run --no-sync` (a plain `uv run` may re-download torch). Latency numbers are only meaningful on an idle CPU.
