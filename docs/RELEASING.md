# Releasing

Agent A (or the owner) cuts releases from `main`. Nothing here pushes anything; add the remote first.

## Checklist for v0.2.0

1. `git switch main && git merge --no-ff release/v0.2.0` (rebase the release branch on `main` first).
2. `uv run --no-sync ruff check . && uv run --no-sync ruff format --check . && uv run --no-sync mypy typetrace`
3. `uv run --no-sync pytest -m "not slow"` (and `pytest` once for the slow tests).
4. `uv run --no-sync python scripts/readme_results.py --check` (a test runs it too).
5. Version strings agree: `typetrace/__init__.py`, `pyproject.toml`, `ui/package.json`, `ui/api/openapi.json`
   (`uv run --no-sync python scripts/export_openapi.py` regenerates the last one).
6. Move `CHANGELOG.md` "unreleased" to the date and add a new empty section.
7. `git tag -a v0.2.0 -m "TypeTrace v0.2.0"`. Push main and the tag only after the remote exists.

## Regenerating the results table

The README results block is generated, never typed.

* **Synthetic**: `docs/reports/M7.1-gates.md` comes from `scripts/gate_report_m71.py`, which reads the gate
  sets once per milestone through `gate_read` (logged in `docs/reports/gate-reads.md`). Do not re-read the
  gate sets just to refresh the README; for a new engine, run that milestone's gate report once and
  point `scripts/readme_results.py` at the new file.
* **Real web** (`real-eval` half, report only), from `track-b/real-data` tooling and the local capture
  `data-b/real/web500` (not in git):

  ```bash
  R=data-b/real/web500
  uv run --no-sync python -m bench.capture eval $R --engine-root <engine checkout> --label <tag>
  uv run --no-sync python -m bench.capture summary "v0.1=$R/results-m4-baseline.parquet" \
      "M7.0=$R/results-m7-0-done.parquet" "M7.1=$R/results-main.parquet" \
      --part real-eval --out docs/reports/real-web-eval.json
  uv run --no-sync python -m bench.capture compare ... --part real-eval --out docs/reports/real-web-eval.md
  ```

  `docs/reports/real-web-eval.json` records the split hash; it must equal `split_sha256` in
  `bench/capture/manifests/web500.json`.
* Then `uv run --no-sync python scripts/readme_results.py`.

## Demo GIF

`scripts/record_demo.py` drives the UI with Playwright and writes `docs/media/demo.gif`
(needs `ffmpeg`). Start the API and the Vite dev server first (see the script header).

## Demo image and static build

See `docs/DEMO_SPACE.md`.
