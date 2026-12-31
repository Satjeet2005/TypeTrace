#!/usr/bin/env bash
# Assemble the Hugging Face Space folder (Gradio SDK runtime, FastAPI + static UI inside). Nothing is uploaded.
#   scripts/make_hf_space.sh [out_dir]      default: data-b/hf-space
# Contents: engine code + configs (tracked files of HEAD), the built UI (Switzer via the Fontshare CSS API,
# no Switzer file), the 298 INDEXED fonts only (never the 30 held-out families) with their licence files,
# the prebuilt index (FAISS, embeddings, glyph prototypes, SQLite with relative font paths), the trained
# adapters, the glyph model and DINOv2-small. Large binaries are tracked with Git LFS patterns.
set -euo pipefail
cd "$(dirname "$0")/.."
OUT="${1:-data-b/hf-space}"
rm -rf "$OUT" && mkdir -p "$OUT/data/index" "$OUT/data/models" "$OUT/data/fonts"

# code and config
git archive HEAD typetrace configs LICENSE THIRD_PARTY.md | tar -x -C "$OUT"
cp deploy/hf_space/{app.py,README.md,requirements.txt,packages.txt} "$OUT/"

# UI (real-API build, served at /)
( cd ui && npm ci --no-audit --no-fund >/dev/null && npm run build >/dev/null )
cp -r ui/dist "$OUT/ui-dist"
if ls "$OUT"/ui-dist/fonts 2>/dev/null | grep -qi switzer; then echo "Switzer file in the build" >&2; exit 1; fi

# index with relative font paths; indexed families only
uv run --no-sync python - "$OUT" <<'PY'
import shutil, sqlite3, sys, tomllib
from pathlib import Path

out = Path(sys.argv[1])
idx = Path("data/index")
for f in ("hnsw.faiss", "embeddings.npy", "glyph_protos.npz", "near_dups.json"):
    shutil.copy2(idx / f, out / "data/index" / f)
dst = out / "data/index/meta.sqlite"
shutil.copy2(idx / "meta.sqlite", dst)
con = sqlite3.connect(dst)
rows = con.execute("select id, path from instances").fetchall()
slugs = set()
for i, p in rows:
    rel = p.split("/data/fonts/", 1)[1]
    slugs.add(rel.split("/")[0])
    con.execute("update instances set path=? where id=?", (f"data/fonts/{rel}", i))
con.commit()
con.execute("vacuum")
con.close()
corpus = tomllib.load(open("configs/corpus.toml", "rb"))
held = {f["slug"] for f in corpus["holdout"]}
assert not (slugs & held), f"held-out family in the index: {slugs & held}"
assert slugs <= {f["slug"] for f in corpus["indexed"]}
for s in sorted(slugs):
    shutil.copytree(Path("data/fonts") / s, out / "data/fonts" / s)
print(f"{len(slugs)} families, {len(rows)} instances, 0 held-out")
PY

# models
cp -r data/models/dinov2-small "$OUT/data/models/" && rm -rf "$OUT/data/models/dinov2-small/.cache"
for f in retrieval-lora-v4.pt retrieval-lora-v4.json glyph-v1.pt glyph-v1.json; do cp "data/models/$f" "$OUT/data/models/"; done

# Git LFS for large binaries (Hub requirement above 10 MB)
cat > "$OUT/.gitattributes" <<'GA'
*.pt filter=lfs diff=lfs merge=lfs -text
*.npy filter=lfs diff=lfs merge=lfs -text
*.npz filter=lfs diff=lfs merge=lfs -text
*.faiss filter=lfs diff=lfs merge=lfs -text
*.sqlite filter=lfs diff=lfs merge=lfs -text
*.safetensors filter=lfs diff=lfs merge=lfs -text
*.ttf filter=lfs diff=lfs merge=lfs -text
*.png filter=lfs diff=lfs merge=lfs -text
GA
find "$OUT" -name '__pycache__' -prune -exec rm -rf {} +
echo "total: $(du -sh "$OUT" | cut -f1)  ($(find "$OUT" -type f | wc -l) files)"
du -sh "$OUT"/* "$OUT"/data/* | sort -h | tail -8
