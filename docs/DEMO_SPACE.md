# Demo: Hugging Face Space (Gradio SDK, CPU) and static fixture build

## 0. Live Space (ZeroGPU hardware) and static gallery

* **Live:** https://huggingface.co/spaces/satjeetsingh/TypeTrace (direct: `https://satjeetsingh-typetrace.hf.space`).
  Source `deploy/hf_space/`, assembled by `scripts/make_hf_space.sh` (about 431 MB: code, the built UI, the 298
  indexed fonts only with their licence files, the prebuilt FAISS index and SQLite with relative font paths,
  adapters, glyph model, DINOv2-small; large files through Git LFS patterns).
* **Instant demo (recorded results):** https://huggingface.co/spaces/satjeetsingh/TypeTrace-gallery
  (`sdk: static`, direct `https://satjeetsingh-typetrace-gallery.static.hf.space`), the fixture-mode UI of
  section 2, assembled by `scripts/make_hf_gallery.sh`. No engine; free.

### How the live Space runs

The Space was created on **ZeroGPU** (`zero-a10g`); downgrading to `cpu-basic` needs a PRO subscription (HTTP
402), so the app uses ZeroGPU properly instead of fighting it. `deploy/hf_space/app.py`:

* imports `spaces` first (its hooks must precede torch), builds the unchanged TypeTrace FastAPI app, mounts a
  minimal Gradio Blocks at `/gradio` (`ssr_mode=False`: Gradio's SSR Node server would take port 7860) so the
  ZeroGPU middleware starts and registers the GPU functions, and serves the React UI at `/`;
* runs **two real steps in `@spaces.GPU(duration=30)` functions**, the DINOv2 + LoRA line embedding and the glyph
  CNN scoring; the models move to CUDA only inside the function (ZeroGPU runs it in a fork, so the parent
  keeps CPU models). OCR, rendering, fitting and the verdict stay on CPU. The engine is not edited: the app
  wraps `engine.embedder.embed` and `typetrace.index.glyph.embed_glyphs`. Uploads are validated (size,
  dimensions, readable image) before any GPU function is entered;
* **falls back to CPU** in-process whenever the GPU call fails (quota, allocation, worker error), logs a warning,
  and marks the response: header `X-TypeTrace-Compute` (`gpu`, `cpu-fallback`, `cpu`), and counters at
  `/v1/demo/compute` (`counts`, `last`, `last_error`, peak memory). Checked with a simulated failing GPU
  function: the request succeeds (DM Sans on `mobile-nav`) and the three steps are counted `cpu-fallback`.

Public-demo guards (outside the engine, checked on the Space): 5 MB body cap (413), images up to 4096 px per
side (400), per-IP rate limit (10 heavy requests per minute, 240 light; 429 with `Retry-After`), URL /
network-context routes blocked (404; the engine has no URL mode yet), uploads kept in a temp directory and
deleted after 20 minutes. Free Spaces sleep when idle; the first request after sleep restarts the container
and is slow.

### ZeroGPU visitor quotas

ZeroGPU hands out a GPU slot per call from a daily GPU-seconds quota that depends on the account asking
(anonymous visitors get the least, signed-in free accounts more, PRO the most; see Hugging Face's ZeroGPU
docs for the current numbers, which I did not verify). Our API routes run outside Gradio events, so no visitor
token reaches ZeroGPU and calls are not attributed per visitor. In 2 measurement runs (10 analyses, 20 GPU
steps) all steps got a GPU. If a quota is ever exhausted, the app continues on CPU automatically and says so in
the header. GPU floating point differs slightly from CPU, so the numbers in the README (CPU) can differ in
the last digits from what the Space returns.

### Parity with a local run (checked 2026-12-30 before merge)

The five Space fixtures (`hero`, `fresh-roboto`, `pricing-table`, `mobile-nav`, `saas-hero`; first, widest
detected line, OCR text, same request on both) were run on `main` locally (CPU) and on the live Space
(response header `X-TypeTrace-Compute: gpu`). **Verdict, top-1 family and OCR text are identical for all five.**
Numbers differ in the last digits on three of them (GPU floating point in the embedding and glyph steps changes
a candidate order inside the fit's refinement slightly): weight within 0.6 (fresh-roboto), 3.0 (hero) and
**20 (mobile-nav: 719.9 local, 700.0 Space)** units, size within 0.08 px, tracking within 0.03 px, D within
0.005; `pricing-table` and `saas-hero` agree to 1e-6. Treat weights from the Space as accurate to about
+-20 and compare against local runs, not digit by digit.

### Measurements (`scripts/measure_demo.py <base-url>`, run 2026-12-30)

| | local pre-check (CPU only, bundle folder, loaded laptop) | live Space (ZeroGPU) |
|---|---|---|
| cold start: container restart to `/v1/health` 200 | 7.3 s (process start only) | **36 s** (restart at 0 s, stage RUNNING at 34.5 s) |
| analyse, p50 of 5 fixtures (`hero`, `fresh-roboto`, `pricing-table`, `mobile-nav`, `saas-hero`) | 7.7 s (4 fixtures: `button-row` has no detectable line) | **5.9 s and 6.1 s** in two runs (range 5.0-10.4 s) |
| detect (OCR) per image | 0.5-2.2 s | 1.2-2.8 s |
| peak memory | main process 0.9 GB, workers about 0.28 GB each | main process **1.33 GB**, largest child process 1.58 GB (from `getrusage`) |

The first analysis after a restart is slower (one run measured 11.9 s p50 including the first GPU
allocation). The Space's CPU side (OCR and the fit run in 8 worker processes locally, fewer on the Space)
dominates; the GPU steps are a small part of each analysis. Warm latency on an idle development machine is
p50 2.4 s (`docs/reports/M7.1.md`), so the free Space is roughly two to three times slower per line.

Requirements notes: the Gradio runtime installs `gradio[oauth,mcp]` and a ZeroGPU-compatible torch
(`torch<=2.13.0`) over `requirements.txt`, so torch is pinned to 2.13.0 (CPU wheel) and pydantic is capped at
2.12.5; the project was measured on torch 2.16.0 and pydantic 2.14.4.

## 1. Docker image (alternative, any Docker host)

CPU only, open-licence fonts only (298 indexed families; the 30 held-out families are deleted again in
the build), the retrieval index and glyph prototypes built **at image build time** (`typetrace index build`
and `index build-glyph`, then `scripts/near_duplicates.py` for the near-duplicate sets). It serves the unchanged REST API plus the built UI on port 7860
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
curl localhost:7860/v1/health                          # {"status":"ok","version":"0.3.0","index_families":298}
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
