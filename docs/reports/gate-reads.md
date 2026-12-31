# Gate-set reads (synth-val2, synth-unknown2)

Each row is one read of a gate-only suite. Rule: once per milestone, at the gate. Calibration,
tuning and research scripts must not read them (`tests/test_split_guard.py`).

| UTC time | milestone | commit | command |
|---|---|---|---|
| 2026-12-29 | M7.0 setup | c7040d4 | scripts/make_manifest.py (labels only: strings, distributions, hashes; no engine result) |
| 2026-12-29 04:18:39 | M7.0-v0.1-baseline | c7040d4 | bench m4 --suite synth-val2 --n 1000 --name v01-val2 ['ingest.deskew_mode="legacy"', 'verdict.unknown_sim_weight=8.0', 'verdict.unknown_max_score=3.9241320997680664', 'verdict.match_max_d=0.4', 'verdict.equivalent_delta=0.1'] |
| 2026-12-29 05:43:44 | M7.0-v0.1-baseline | ac901e4 | bench m4 --suite synth-unknown2 --n 300 --name v01-unknown2 ['ingest.deskew_mode="legacy"', 'verdict.unknown_sim_weight=8.0', 'verdict.unknown_max_score=3.9241320997680664', 'verdict.match_max_d=0.4', 'verdict.equivalent_delta=0.1'] |
| 2026-12-29 06:08:53 | M7.0-gate | 7cd8792 | bench m4 --suite synth-val2 --n 1000 --name v02-val2  |
| 2026-12-29 07:08:53 | M7.0-gate | 7cd8792 | bench m4 --suite synth-unknown2 --n 300 --name v02-unknown2  |
| 2026-12-29 07:35:14 | M7.0-short2-baseline | 64ff22d | bench m4 --suite synth-short2 --n 400 --name v01-short2 ['ingest.deskew_mode="legacy"', 'verdict.unknown_sim_weight=8.0', 'verdict.unknown_max_score=3.9241320997680664', 'verdict.match_max_d=0.4', 'verdict.equivalent_delta=0.1'] |
| 2026-12-29 | M7.0 setup (short2) | 64ff22d | scripts/make_manifest.py after generating synth-short2 (labels only) |
| 2026-12-29 07:45:40 | M7.0-short2-baseline | 51a0a2e | bench m4 --suite synth-short2 --n 400 --name v02-short2  |
| 2026-12-29 11:21:21 | M7.1-gate | bea9027 | bench m4 --suite synth-val2 --n 1000 --name v03-val2  |
| 2026-12-29 12:17:42 | M7.1-gate | bea9027 | bench m4 --suite synth-unknown2 --n 300 --name v03-unknown2  |
| 2026-12-29 12:35:00 | M7.1-gate | bea9027 | bench m4 --suite synth-short2 --n 400 --name v03-short2  |
| 2026-12-30 | M7.2b real check (report only) | 60d1a17 | W2 vs main on the frozen real-eval half (716 rows), scripts/experiments/m72b_real_check.py; not used for any decision |
| 2026-12-30 | M7.3 arm R (smoke, 3 rows, no fit) | 1a82424 | scripts/run_real_calib.py --limit 3, real-calib part only, output discarded |
| 2026-12-30 | M7.3 arm R input run | e95d2e2 | scripts/run_real_calib.py, real-calib part only, current main engine, output data/results/m73/real-calib-main.parquet |
| 2026-12-30 17:01 | M7.3 arm R input run: completed | 7304f90 | run_real_calib.py finished 16:56 (726 rows, 713 ok, 0 errors), before the 17:00 branch switch; output used as is |
| 2026-12-30 | M7.3 arm R fit (real-calib + synth-tune) | 13e39db | scripts/calibrate_verdict_real.py on data/results/m73/real-calib-main.parquet; fit result docs/reports/M7.3-armR-fit.md |
| 2026-12-30 | M7.3 arm R2 diagnosis, pre-registered R2 fit (no feasible point), eps=0.1 diagnostic | d441438 | same script and input; docs/reports/M7.3-armR2-fit.md; no gate set, no real-eval |
| 2026-12-30 | M7.3 arm R2 real-eval report read | c73c295 | B's runner on the full real set with the R2 engine (throwaway worktree); only the real-eval half is reported; no fitting on it |
| 2026-12-30 13:01:36 | M7.3-gate | 8e4e44e | bench m4 --suite synth-val2 --n 1000 --name v04-val2  | (R2b engine, throwaway worktree)
| 2026-12-30 14:08:19 | M7.3-gate | 8e4e44e | bench m4 --suite synth-unknown2 --n 300 --name v04-unknown2  | (R2b engine, throwaway worktree)
| 2026-12-30 14:28:31 | M7.3-gate | 8e4e44e | bench m4 --suite synth-short2 --n 400 --name v04-short2  | (R2b engine, throwaway worktree)
| 2026-12-31 | M7.3 real-eval2 confirmation (once) | 1dfd9ba | B's runner (bench.capture eval) on real-eval2, M7.1/main engine (7d1be98, worktree) then R2b engine (1dfd9ba, worktree); true DPR, OCR text; pre-registration 61d0f01 / 246d36a; report scripts/experiments/m73_confirm.py |
