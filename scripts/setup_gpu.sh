#!/usr/bin/env bash
# One-time GPU setup: install the CUDA build of torch into data/cache/cuda-torch (isolated from the
# project environment, which keeps CPU torch for the engine). Idempotent. Needs ~6 GB of disk.
#
#   scripts/setup_gpu.sh              # downloads with uv (use TORCH_WHEEL_DIR to reuse local wheels)
#
# Slow host? Download the wheels with curl into $TORCH_WHEEL_DIR (see README) and re-run.
# Alternative that replaces the project's torch instead: `uv sync --no-group cpu --group gpu`.
set -euo pipefail
cd "$(dirname "$0")/.."
TARGET=data/cache/cuda-torch
VERSION="${TORCH_CUDA_VERSION:-2.14.1+cu130}"
if PYTHONPATH="$TARGET" uv run --no-sync python -c "import torch,sys; sys.exit(0 if torch.cuda.is_available() else 1)" 2>/dev/null; then
  echo "CUDA torch already usable from $TARGET"; exit 0
fi
mkdir -p "$TARGET"
args=(--target "$TARGET" --index-url https://download.pytorch.org/whl/cu130 --extra-index-url https://pypi.org/simple "torch==$VERSION")
[ -n "${TORCH_WHEEL_DIR:-}" ] && args+=(--find-links "$TORCH_WHEEL_DIR")
uv pip install "${args[@]}"
PYTHONPATH="$TARGET" uv run --no-sync python -c "import torch; print('torch', torch.__version__, 'cuda', torch.cuda.is_available(), torch.cuda.get_device_name(0))"
