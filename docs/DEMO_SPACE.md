# Demo: Hugging Face Space (Gradio SDK, CPU) and static fixture build

## 0. Live Space (free tier)

`https://huggingface.co/spaces/satjeetsingh/TypeTrace`, source in `deploy/hf_space/`, assembled by
`scripts/make_hf_space.sh` (about 431 MB: code, the built UI, the 298 indexed fonts only with their licence
files, the prebuilt FAISS index and SQLite with relative font paths, adapters, glyph model, DINOv2-small;
large files through Git LFS patterns). Docker Spaces are paid, so the Space uses the Gradio SDK as a
runtime only: `app.py` builds the unchanged FastAPI app, mounts the static UI at `/` and serves on port 7860;
there is no Gradio interface.

Public-demo guards (all in `deploy/hf_space/app.py`, outside the engine; checked locally with
`scripts/measure_demo.py --guards`): 5 MB body cap (413), images up to 4096 px per side (400), per-IP rate
limit (10 heavy requests per minute, 240 light; 429 with `Retry-After`), URL / network-context routes
blocked (404; the engine has no URL mode yet), uploads kept in a temp directory and deleted after 20 minutes.
Free Spaces sleep when idle; the first request after sleep restarts the container and is slow.

Measurements (`scripts/measure_demo.py <base-url>`):

| | local pre-check (bundle folder, this machine, load average about 6) | on the Space |
|---|---|---|
| start to `/v1/health` | 7.3 s | _pending, see status_ |
| analyse, p50 of 4 fixtures (button-row has no detectable line) | 6.4 s (min 3.3, max 11.3) | _pending_ |
| peak memory | main process 0.9 GB; each of 8 worker processes about 0.28 GB (shared pages, sum overstates) | _pending_ |

Status of the Space build, 2026-12-30: the files are uploaded and the app starts and serves, but the Space
was created with **ZeroGPU hardware** (`zero-a10g`) and fails its startup check with "No @spaces.GPU
function detected". Changing it to `cpu-basic` through the API is refused (HTTP 402). See the report for the
options; once the Space runs, fill the third column.

Requirements notes: the Gradio runtime installs `gradio[oauth,mcp]` and a ZeroGPU-compatible torch
(`torch<=2.13.0`) over `requirements.txt`, so torch is pinned to 2.13.0 (CPU wheel; the project was measured
on 2.16.0) and pydantic is capped at 2.12.5 (the project was measured on 2.14.4). Neither touches the
engine's maths, but the numbers in the README come from the pinned development environment.

## 1. Docker image (alternative, any Docker host)

CPU only, open-licence fonts only (298 indexed families; the 30 held-out families are deleted again in
the build), the retrieval index and glyph prototypes built **at image build time** (`typetrace index build`
and `index build-glyph`). It serves the unchanged REST API plus the built UI on port 7860
(`deploy/space_app.py` mounts the UI after the `/v1` routes).

### What the build needs

* Network at build time: PyPI, the PyTorch CPU wheel index, GitHub (`google/fonts` at the pinned commit),
  Hugging Face (DINOv2-small, Apache-2.0), npm.
* The trained adapters, which are not in git: `retrieval-lora-v4.pt`, `glyph-v1.pt`, `glyph-v1.json`
  (about 27 MB). `scripts/make_space_bundle.sh` copies them from `data/models/` into `weights/` of a bundle
  folder together with the tracked source, so the image build never needs a GPU.
* On a local build, about 10 GB of free disk (font clone, layers, torch); a Space builds in the cloud.

### Build and run locally

```bash
scripts/make_space_bundle.sh data-b/space-bundle
docker build -t typetrace-demo data-b/space-bundle     # 20-40 min, mostly the CPU index build
docker run --rm -p 7860:7860 typetrace-demo            # http://127.0.0.1:7860
curl localhost:7860/v1/health                          # {"status":"ok","version":"0.2.0","index_families":298}
```

### Publishing to a Space (when you decide to)

1. Create a Space with SDK **Docker** (the bundle's `README.md` already carries the YAML header, `app_port: 7860`).
2. Push the bundle folder as the Space repository. `*.pt` goes through Git LFS (`.gitattributes` is in the bundle).
3. Free CPU hardware (2 vCPU, 16 GB) is enough; the engine is CPU-bound and serialises jobs on one worker.

### Size and cold start (to be recorded from the Hugging Face build)

The image is **built on Hugging Face**, not locally (owner decision; this machine has too little free disk). The
real numbers are recorded there later: fill in the table below from the Space's build log and first start.

| item | value |
|---|---|
| image size (registry, compressed) | _to be recorded_ |
| build time | _to be recorded_ |
| container start to `/v1/health` | _to be recorded_ |
| first analysis after start | _to be recorded_ |

Reference points measured locally before this decision (not the image): the API process reaches
`/v1/health` 11 s after start with the index on a warm disk cache (machine load average about 6), and one
in-process `typetrace analyze` in a fresh process took 40 s wall with 1.0 GB peak RSS, mostly importing torch
and loading models. Warm latency on an idle machine is p50 2.4 s, p95 12.6 s per line (`docs/reports/M7.1.md`).
A pre-build estimate of the uncompressed image is 2.6-2.8 GB (site-packages up to 2.1 GB, fonts 0.19 GB,
index 0.13 GB, models 0.11 GB). `docker build --check` on the bundle is clean.

The UI in the image loads Switzer from the Fontshare CSS API at runtime (it is not bundled; see
`THIRD_PARTY.md`), with an Inter / system fallback.

## 2. Static fixture-mode UI (fallback, no engine)

A build of the UI that needs no server: the landing page animation and the Result screen render
**recorded engine results** from `ui/fixtures/` (real `typetrace analyze` output, regenerated by
`scripts/make_ui_fixtures.py`); `/upload` becomes a gallery of those samples. It is for a portfolio page
or a Space "static" fallback; it cannot analyse new images.

```bash
cd ui && npm ci && npm run build:static    # VITE_FIXTURE_MODE=1; output in ui/dist (about 11 MB)
npx vite preview --outDir dist             # or any static host, any sub-path (relative base, hash routes)
```

The static build also loads Switzer from Fontshare and falls back to Inter. Verified locally: gallery and a result page load from a static file server, no JS errors. Known limitation:
the "matched font" specimen requests `/v1/fonts/...` and falls back to the system font when the server is
absent (those requests 404 in the console).
