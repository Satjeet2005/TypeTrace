"""Download the frozen DINOv2 ViT-S/14 weights into data/models/ (network use is allowed here)."""

from __future__ import annotations

from pathlib import Path

from huggingface_hub import snapshot_download

ROOT = Path(__file__).resolve().parents[1]
REPO_ID = "facebook/dinov2-small"
DEST = ROOT / "data" / "models" / "dinov2-small"

if __name__ == "__main__":
    path = snapshot_download(
        REPO_ID, local_dir=DEST, allow_patterns=["*.json", "*.safetensors", "*.txt"]
    )
    print(f"model at {path}")
