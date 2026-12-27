# TypeTrace

Reverse-engineers typography from UI screenshots: font family, weight, size, letter spacing and line height, plus the CSS to reproduce it. Every answer is verified by re-rendering the text with the real font file and measuring the pixel difference. Engine logic only for now (no UI, API or MCP); see `CLAUDE.md` for scope, invariants and milestones.

## Setup

```bash
uv sync
uv run playwright install chromium     # ground-truth renders (Synth, parity)
uv run ruff check . && uv run ruff format --check . && uv run mypy typetrace
uv run pytest -m "not slow"            # fast suite; `uv run pytest` runs everything
```

### Tesseract (OCR default)

The OCR adapter shells out to the `tesseract` binary (5.x, with the `eng` language data).

- **With root:** `sudo apt install tesseract-ocr` (Debian/Ubuntu) or your platform's package.
- **Without sudo (what the dev machine uses):** download the Debian packages and extract them into your home directory, then put a small wrapper on `PATH`:

  ```bash
  mkdir -p /tmp/debs && cd /tmp/debs
  apt-get download tesseract-ocr libtesseract5 liblept5 tesseract-ocr-eng tesseract-ocr-osd libarchive13t64
  for d in *.deb; do dpkg -x "$d" "$HOME/.local/tesseract"; done

  cat > "$HOME/.local/bin/tesseract" <<'SH'
  #!/bin/sh
  P=$HOME/.local/tesseract
  export LD_LIBRARY_PATH=$P/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}
  export TESSDATA_PREFIX=${TESSDATA_PREFIX:-$P/usr/share/tesseract-ocr/5/tessdata}
  exec $P/usr/bin/tesseract "$@"
  SH
  chmod +x "$HOME/.local/bin/tesseract"
  tesseract --version
  ```

  (Ubuntu 24.04 package names; other releases may differ. `apt-get download` needs no root.)
- **Override:** set `TESSERACT_CMD` to the full path of the binary (or wrapper). It is optional and listed in `.env.example`; when it is unset, `tesseract` is looked up on `PATH`. Tests that need the real binary are skipped when it is missing.

PaddleOCR is an optional dependency group (`ocr-paddle`) behind the same adapter interface; it is installed only if Tesseract misses a gate.

## Common commands

```bash
uv run typetrace dev parity [--experiments]            # renderer vs Chromium (M1)
uv run typetrace bench gen --suite synth-tune          # Chromium-rendered Synth set -> data/datasets/
uv run typetrace bench gen --suite synth-hinted
uv run typetrace bench m2 --suite synth-tune           # M2 gate evaluation (x-height, OCR)
uv run typetrace dev metrics <image> [--bbox x0,y0,x1,y1] [--text "..."]
```

Generated data lives under `data/` (gitignored). Reports and decisions are in `docs/`.
