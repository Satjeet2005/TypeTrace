#!/usr/bin/env bash
# Run a Python script with the CUDA torch from scripts/setup_gpu.sh (engine env stays CPU):
#   scripts/run_gpu.sh scripts/train_glyph.py --steps 16000 ...
set -euo pipefail
cd "$(dirname "$0")/.."
[ -d data/cache/cuda-torch/torch ] || { echo "run scripts/setup_gpu.sh first" >&2; exit 2; }
PYTHONPATH="data/cache/cuda-torch${PYTHONPATH:+:$PYTHONPATH}" exec uv run --no-sync python "$@"
