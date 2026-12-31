# TypeTrace demo image: CPU only, open-licence fonts only, retrieval index built at image build time.
# Port 7860 (Hugging Face Spaces, sdk: docker). See docs/DEMO_SPACE.md.
#
#   docker build -t typetrace-demo .                       # needs ./weights (see docs/DEMO_SPACE.md)
#   docker run --rm -p 7860:7860 typetrace-demo
#
# ./weights must hold the trained adapters (not in git): retrieval-lora-v4.pt, glyph-v1.pt, glyph-v1.json
# (scripts/make_space_bundle.sh copies them from data/models).

# ---- UI build -------------------------------------------------------------------------------
FROM node:22-slim AS ui
WORKDIR /src
COPY . .
WORKDIR /src/ui
RUN npm ci --no-audit --no-fund && npm run build

# ---- Engine + index --------------------------------------------------------------------------
FROM python:3.12-slim AS app
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 \
    OMP_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false HF_HUB_DISABLE_TELEMETRY=1
RUN apt-get update \
 && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng git ca-certificates \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /app

# CPU torch first (the default PyPI wheel pulls CUDA libraries, several GB)
RUN pip install torch --index-url https://download.pytorch.org/whl/cpu
COPY pyproject.toml README.md LICENSE ./
COPY typetrace ./typetrace
RUN pip install -e ".[api]"

COPY configs ./configs
COPY scripts ./scripts
COPY deploy ./deploy

# open-licence fonts (pinned google/fonts commit, configs/corpus.toml) and DINOv2-small
# (the 30 held-out families are removed again: the demo ships the 298 indexed families only)
RUN python scripts/fetch_fonts.py && rm -rf data/cache \
 && python -c "import tomllib,shutil,pathlib; c=tomllib.load(open('configs/corpus.toml','rb')); \
[shutil.rmtree(pathlib.Path('data/fonts')/f['slug'], ignore_errors=True) for f in c['holdout']]" \
 && python scripts/fetch_models.py
# trained adapters
COPY weights/ data/models/
# retrieval index and glyph prototypes, built once at image build time (CPU, about 20-30 minutes)
RUN typetrace index build && typetrace index build-glyph \
 && python scripts/near_duplicates.py   # data/index/near_dups.json: near-duplicate design sets (v0.3 verdicts)

COPY --from=ui /src/ui/dist /app/ui-dist
ENV TYPETRACE_UI_DIR=/app/ui-dist
# one worker thread (the engine is CPU-bound and serialises jobs); runs as an unprivileged user
RUN useradd -m app && chown -R app /app
USER app
EXPOSE 7860
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s CMD python -c \
 "import urllib.request as u; u.urlopen('http://127.0.0.1:7860/v1/health', timeout=4)"
CMD ["uvicorn", "deploy.space_app:app", "--host", "0.0.0.0", "--port", "7860"]
