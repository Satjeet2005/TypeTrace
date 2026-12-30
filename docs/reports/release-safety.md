# Release safety scan (v0.2.0 prep)

Scope: every ref of the repository (branches `main`, `track-b/real-data`, `m7-2-weight`, `research/deep`
and the tags), 179 commits scanned, about 15.4 MB of history. Run on 2026-12-30.

## Secret scan

`gitleaks` (Docker image `zricethezav/gitleaks:latest`, container without network, `.git` mounted read-only,
`git --log-opts="--all"`, matches redacted).

Result: **1 finding, a false positive.** Rule `generic-api-key`, `docs/plans/M3.md` line 16, commit
`6280430`: the prose "CLS + masked mean patch token" matched on the word `token`. No credential.

## Things that must never have been committed

| check | method | result |
|---|---|---|
| `.env` | all paths ever added, every ref | never committed (only `.env.example`, variable names) |
| `data/`, `out/`, `data-b/` | same | never committed |
| model / index artefacts (`.pt`, `.faiss`, `.sqlite`, `.safetensors`) | same | never committed |
| font files | same | only the five OFL fixtures in `tests/fonts/` (with licence files) and the UI fonts in `ui/public/fonts/` (Switzer under the Fontshare/ITF Free Font License, Inter OFL; listed in `THIRD_PARTY.md`) |
| captured web data (images, page text) | image extensions outside `docs/`, `ui/`, `tests/`; `bench/capture` | none. Only `bench/capture/manifests/*.json` (URLs, hashes, labels, no pixels, no text) on the unmerged `track-b/real-data` branch |
| blobs > 5 MB | `git rev-list --objects --all` + `cat-file --batch-check` | none; largest is 2.7 MB (a UI parity video, `docs/ui/screenshots/landing-parity/video/*.webm`); next 1.7 MB |
| small data files | same | `research/work/**.parquet` (research branch scratch results, a few KB to a few hundred KB each), `tests/golden/*.npy` (golden images) |

## Notes for the owner

* Nothing needs a history rewrite.
* `research/deep` is reference-only and carries scratch research outputs; do not publish that branch with
  the release unless you want it public.
* The Switzer UI font is not OFL. Its licence permits web embedding, but check it before publishing
  the repository (`ui/public/fonts/README.md` already says so).
* `ui/screenshots` / `docs/ui/screenshots` hold UI parity captures of the app's own fixtures, not third-party pages.
