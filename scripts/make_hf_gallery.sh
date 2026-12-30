#!/usr/bin/env bash
# Assemble the STATIC Hugging Face Space (fixture-mode UI, recorded engine results, no engine).
#   scripts/make_hf_gallery.sh [out_dir]      default: data-b/hf-gallery
# Static Spaces serve index.html from the repository root; the UI uses hash routes and a relative base,
# so it works from the Space's sub-path. No font file of Switzer is included (Fontshare CSS API).
set -euo pipefail
cd "$(dirname "$0")/.."
OUT="${1:-data-b/hf-gallery}"
rm -rf "$OUT" && mkdir -p "$OUT"
( cd ui && npm ci --no-audit --no-fund >/dev/null && npm run build:static >/dev/null )
cp -r ui/dist/. "$OUT/"
cp deploy/hf_gallery/README.md "$OUT/README.md"
cp docs/media/demo.gif "$OUT/demo.gif"  # shown at the top of the Space card
if find "$OUT" -iname '*switzer*' | grep -q .; then echo "Switzer file in the build" >&2; exit 1; fi
echo "gallery: $(du -sh "$OUT" | cut -f1), $(find "$OUT" -type f | wc -l) files"
