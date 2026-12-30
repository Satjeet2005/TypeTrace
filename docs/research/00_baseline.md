# Phase 0 — Orientation & baseline

Status: DONE (open-set section filled from E0.2 once it finished). Every number here comes from a file in
`research/artifacts/runs/` produced by `research/eval/run_eval.py` (experiment ids in `research/EXPERIMENTS.md`).

## 1. Code map (what runs where)

| Stage | Module | Notes |
|---|---|---|
| Entry points | `typetrace/cli.py` (Typer: `analyze`, `bench …`, `index …`, `serve`), `typetrace/api/` (FastAPI), `typetrace/mcp_server.py` | All call `typetrace.pipeline.Engine.analyze()` |
| 1 Preprocess | `typetrace/ingest/preprocess.py` | 2-cluster k-means fg/bg → coverage map float32 [0,1]; no upscaling |
| 2 OCR | `typetrace/text/` (Tesseract adapter, OSD script detection, case variants) | user text overrides OCR |
| 3 Metrics | `typetrace/text/metrics.py` | ink box, baseline, x/cap height, `stroke_width` (2·DT−1 on skeleton) |
| 4 Retrieval | `typetrace/index/` (`embed.py` DINOv2 ViT-S/14 + `lora.py` v4 adapter → 256-d; `query.py` FAISS HNSW; `store.py` groups) | 1,484 instances, 298 families, 30 index strings each |
| 5 Render | `typetrace/render/renderer.py` (+ `cache.py`) | HarfBuzz + FreeType, hinting none/light, gamma 1.0, 4 sub-px buckets |
| 6 Fit | `typetrace/fit/` (`seed.py`, `search.py`, `window.py`, `shortlist.py`, `variants.py`, `objective.py`, `plugins.py`) | D = L1 + chamfer + (1−SSIM); grid → Powell; ≤400 renders/candidate |
| 7 Verdict | `typetrace/verdict/` (fusion α by length bucket; match D ≤ 0.6; unknown if D + 8·(1−top_sim) > 3.924) | |
| 8 Output | `typetrace/output/` (CSS, evidence images, stores) | |
| Benchmarks | `bench/m4_eval.py` (`run_rows`, `score`), `bench/m4_diag.py` (a/b/c/d oracles), `bench/research.py` (`bench research`), `bench/compare.py` (paired McNemar), `bench/generators/{synth,chromium_render}.py` | |

Data (linked read-only from the main checkout, `data/` → `/home/satjeet/Desktop/font finder/data`):
`data/datasets/{synth-tune, synth-val, synth-unknown, synth-hinted}` (synth-test is not present here and was never touched),
`data/fonts` (328 families, 203 MB), `data/index` (100 MB), `data/models/dinov2-small` (85 MB) + `retrieval-lora-v4.pt` (12 MB).

Dataset composition (synth-val, n = 1,000, seed 4001): degradation none 707 / downscale 156 / JPEG 137; Chromium hinting none 732 / slight 268;
DPR 1/2/3 = 316/360/324; SANS 496, SERIF 298, MONO 81, DISPLAY 63, HANDWRITING 62; size 11–72 CSS px (median 41); 259 families; 80% black-on-white.
synth-unknown: 300 lines in the 30 held-out families (same generator).

## 2. The shared yardstick — `research/eval/run_eval.py`

```bash
uv run --no-sync python -m research.eval.run_eval run --suite synth-val --name <exp> [--n 1000] [--shards 6] \
    [--mode ocr|oracle_text|oracle_family|oracle_file] [--dpr known|unknown] [--labels <labels.parquet>] [--set section.key=json] [--plugins mod]
uv run --no-sync python -m research.eval.run_eval run --suite synth-unknown --name <exp> --n 300 --open-set
uv run --no-sync python -m research.eval.run_eval compare --a baseline --b <exp>     # paired exact McNemar per slice
```
- Wraps the M4 harness (`bench.m4_eval.run_rows` + `score`) unchanged, sharded over processes; adds the result's ranges, warnings and full candidate list.
- Metrics: family top-1 / top-5 (grouped by equivalence set) with Wilson 95% CIs; weight exact (M4 rule) and ±100; weight | family-correct; size ±1 and ±0.5 CSS px;
  tracking ±0.01 em; range containment (where a range is reported); verdict calibration; false-unknown; OCR; latency. Slices: clean (no degradation, > 24 device px),
  JPEG, downscaled, small ≤ 24 device px, display/handwriting, light/thin (w ≤ 300), hinting, DPR, length buckets. Non-Latin: not in any suite (declined by OSD; not measured here).
- Outputs `research/artifacts/runs/<exp>/{scored.parquet, metrics.md, metrics.json}`; never writes under `data/`; refuses `synth-test`.
- **Determinism check:** the smoke run on 6 ids gave byte-identical predictions to the stored `data/results/research/baseline.parquet`.

## 3. Baseline (E0.1, synth-val, n = 1,000) — `research/artifacts/runs/baseline/metrics.md`

| slice | n | family top-1 [95% CI] | top-5 | retrieval top-1 | weight exact | weight ±100 | size ±1 css | size ±0.5 css | tracking ±0.01 em |
|---|---|---|---|---|---|---|---|---|---|
| **all** | 1000 | **0.865 [0.842, 0.885]** | 0.932 | 0.847 | 0.753 | 0.906 | 0.822 | 0.748 | 0.757 |
| clean (> 24 dev px) | 655 | 0.892 [0.865, 0.913] | 0.953 | 0.870 | 0.788 | 0.937 | 0.849 | 0.808 | 0.814 |
| JPEG | 137 | 0.876 [0.810, 0.921] | 0.934 | 0.876 | 0.759 | 0.891 | 0.701 | **0.562** | 0.642 |
| downscaled | 156 | 0.821 [0.753, 0.873] | 0.897 | 0.795 | 0.667 | 0.846 | 0.833 | 0.705 | 0.705 |
| **small ≤ 24 dev px** | 100 | **0.590 [0.492, 0.681]** | 0.710 | 0.600 | 0.460 | 0.640 | 0.720 | 0.550 | 0.480 |
| display / handwriting | 125 | 0.928 [0.869, 0.962] | 0.952 | 0.936 | 0.880 | 0.928 | 0.720 | 0.608 | 0.616 |
| light / thin (w ≤ 300) | 148 | 0.845 [0.778, 0.894] | 0.939 | 0.804 | **0.622** | 0.858 | 0.831 | 0.784 | 0.750 |
| DPR 1 | 316 | 0.801 [0.753, 0.841] | 0.880 | 0.788 | 0.696 | 0.845 | 0.766 | 0.658 | 0.706 |
| **1–3 chars** | 144 | **0.653 [0.572, 0.726]** | 0.812 | 0.604 | 0.625 | 0.812 | 0.681 | 0.597 | 0.569 |

Gate metrics (M4 definitions): weight exact 0.753 · size ±1 CSS px (identifiable) 0.827 · tracking ±0.01 em (identifiable) 0.782 — identical to the stored baseline.
Range containment where a range is reported (78% of lines, those with D ≤ 0.6): size 0.914, tracking 0.893 (≈ the brief's "about 90%").

Verdict calibration (synth-val, every font in the index):

| verdict | share | family correct [95% CI] |
|---|---|---|
| match | 61.6% | 0.992 [0.981, 0.997] |
| equivalent_set | 1.7% | 1.000 (set contains truth 1.000) |
| approximate | 32.9% | 0.687 [0.635, 0.735] |
| unknown (false here) | 3.8% | (0.289 had the right family) |

OCR exact-line 0.859; answered 0.998. Latency in this run: p50 7.4 s / p95 31 s, **inflated by 6 concurrent shards on a 16-thread laptop**; the stored single-process baseline measured p50 1.99 s / p95 8.8 s (`data/results/research/baseline.md`). Model 85 MB DINOv2-S + 12 MB LoRA; index 100 MB; runs locally on CPU.

## 4. Open-set baseline (E0.2, synth-unknown, n = 300) — `research/artifacts/runs/openset/metrics.md`

See §4 of `research/01_problem_map.md` (filled when E0.2 finished; numbers copied there).

## 5. Compute & toolchain inventory

- GPU: NVIDIA GeForce RTX 3050 Laptop, **4 GB VRAM** (idle at start). CPU: 16 threads. RAM: 14 GB (each eval shard ≈ 0.8 GB; 6 shards leave ≈ 2–3 GB). Disk: **6.3 GB free (97% full)**.
- Python 3.12 via uv; torch 2.16.0+cpu in the venv (CUDA torch only via `PYTHONPATH=data/cache/cuda-torch` for training); faiss 1.16.1; OpenCV 5.1.0; uharfbuzz 0.57.0; FreeType 2.13.2; Tesseract 5.3.4; Playwright Chromium.
- Implication: no large models or datasets; GPU work limited to small models (≤ ~25M params) and short runs under `flock research/gpu.lock`.

## 6. Discrepancies with the brief (also in STATE.md)

1. The brief's §4 slice failure rates (undegraded 9%, downscaled 18%, JPEG 34%, ≤ 24 px 38%, handwriting 59%) are **truth-file fit-recovery failures** (family forced, all three parameters recovered; M4 calibration run, 400 tune lines) — not family-identification failures. On synth-val, *family* top-1 on JPEG is 0.876 (≈ clean 0.892); JPEG damages size/tracking, not identification. Handwriting/display family top-1 is 0.928 (better than average).
2. The harness feeds the **true DPR × image_scale** to the engine. Every baseline number assumes a known DPR (an oracle in real use). E1.4 measures DPR-unknown.
3. The 88.6% fused top-1 is synth-tune (M4); synth-val gives 0.865.
4. `match` precision on val is 0.992 (brief: 98.0% on val).
5. Weight-exact uses `pred_file == font_file` for static fonts, so swaps between members of an identical-outline equivalence group count as weight errors (17 family-correct lines; see `research/work/p1/weight_anatomy.md`).
6. Range containment ≈ 90% holds only on the 78% of lines that get a range (D ≤ 0.6).
