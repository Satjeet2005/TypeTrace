# Releasing

Agent A (or the owner) cuts releases from `main`. Nothing here pushes anything; add the remote first.

## Checklist for v0.3.0 (same steps as v0.2.0)

1. `git switch main && git merge --no-ff release/v0.3.0` (rebase the release branch on `main` first).
2. `uv run --no-sync ruff check . && uv run --no-sync ruff format --check . && uv run --no-sync mypy typetrace`
3. `uv run --no-sync pytest -m "not slow"` (and `pytest` once for the slow tests).
4. `uv run --no-sync python scripts/readme_results.py --check` (a test runs it too).
5. Version strings agree: `typetrace/__init__.py`, `pyproject.toml`, `ui/package.json`, `ui/api/openapi.json`
   (`uv run --no-sync python scripts/export_openapi.py` regenerates the last one; `cd ui && npm run gen:docs`
   regenerates `ui/src/generated/developers.json`), `uv.lock` and `ui/e2e/developers.spec.ts` (`ENGINE V0.3.0`).
6. Move `CHANGELOG.md` "unreleased" to the date and add a new empty section.
7. `git tag -a v0.3.0 -m "TypeTrace v0.3.0"`. Push main and the tag only after the remote exists.

## Regenerating the results table

The README results block is generated, never typed.

* **v0.3 results block** comes from `docs/reports/M7.3-real-eval2-confirm.md` (real-eval2, one read),
  `docs/reports/M7.3-gates.md` (tiers) and `docs/reports/M7.3-false-match-breakdown.md`; the v0.2.0 row from
  `M7.1-gates.md` and `real-web-full.json`. For the next release point `scripts/readme_results.py` at its own reports.
* **Synthetic (v0.2.0)**: `docs/reports/M7.1-gates.md` comes from `scripts/gate_report_m71.py`, which reads the gate
  sets once per milestone through `gate_read` (logged in `docs/reports/gate-reads.md`). Do not re-read the
  gate sets just to refresh the README; for a new engine, run that milestone's gate report once and
  point `scripts/readme_results.py` at the new file.
* **Real web** (v0.2.0: the FULL capture set; from v0.3 only held-out sets, `real-eval` and `real-eval2`, because thresholds
  are calibrated on `real-calib`). Tooling is committed in `bench/capture` (`python -m bench.capture --help`; plan and report in
  `docs/plans/B-1.md`, `docs/reports/B-1.md`); the
  capture itself, `data-b/real/web500`, is local and not in git:

  ```bash
  R=data-b/real/web500
  uv run --no-sync python -m bench.capture eval $R --engine-root <engine checkout> --label <tag>
  uv run --no-sync python -m bench.capture summary "v0.1=$R/results-m4-baseline.parquet" \
      "M7.0=$R/results-m7-0-done.parquet" "M7.1=$R/results-main.parquet" \
      --part all --out docs/reports/real-web-full.json        # v0.3+: --part real-eval
  uv run --no-sync python -m bench.capture compare "v0.1=..." "M7.0=..." "M7.1=..." \
      --out docs/reports/real-web-full.md                     # v0.3+: add --part real-eval
  ```

  The JSON records the split hash for `real-*` parts; it must equal `split_sha256` in
  `bench/capture/manifests/web500.json`.
* Then `uv run --no-sync python scripts/readme_results.py`.

## Demo GIF

`scripts/record_demo.py` drives the UI with Playwright and writes `docs/media/demo.gif`
and `docs/media/demo.mp4` (needs `ffmpeg`): 1200 px wide, 12 fps, looping, about 16 s, under 8 MB. Start the API
(`typetrace serve --port 8766`) and the Vite dev server (`TT_API=http://127.0.0.1:8766 TT_UI_PORT=5174 npm run dev`
in `ui/`) first, then `uv run --no-sync python scripts/record_demo.py --ui http://127.0.0.1:5174`. It records a
real analysis of `ui/fixtures/saas-hero/screenshot.png` (a re-encoded copy, so the API's identical-request reuse
does not skip the trace); the engine's waiting time is sped up, everything else is real time. `--colors` and
`--dither` trade GIF size for quality; `--from-raw` re-encodes a kept recording.

## Demo image and static build

See `docs/DEMO_SPACE.md`.
