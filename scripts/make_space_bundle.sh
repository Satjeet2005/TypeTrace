#!/usr/bin/env bash
# Assemble a folder that `docker build` (or a Hugging Face Docker Space) can build from.
# Contents: the tracked source of the current commit, the trained adapters in weights/, and the Space
# README with its YAML header. Nothing is uploaded. Usage: scripts/make_space_bundle.sh [out_dir]
set -euo pipefail
cd "$(dirname "$0")/.."
OUT="${1:-data-b/space-bundle}"
rm -rf "$OUT" && mkdir -p "$OUT/weights"
git archive HEAD | tar -x -C "$OUT"
for f in retrieval-lora-v4.pt glyph-v1.pt glyph-v1.json; do
  cp "data/models/$f" "$OUT/weights/$f"
done
# fonts are fetched at image build time; weights go through Git LFS on a Space
printf '*.pt filter=lfs diff=lfs merge=lfs -text\n' > "$OUT/.gitattributes"
cat deploy/space/README.md > "$OUT/README.md"
sed -n '/^# TypeTrace/,$p' README.md | sed '1d' >> "$OUT/README.md"
echo "bundle in $OUT: $(du -sh "$OUT" | cut -f1)"
