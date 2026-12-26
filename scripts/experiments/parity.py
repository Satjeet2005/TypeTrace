"""Thin wrapper: ``uv run python scripts/experiments/parity.py [--experiments]``.

Equivalent to ``uv run typetrace dev parity``.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bench.generators.parity import main  # noqa: E402

if __name__ == "__main__":
    main(
        fonts_dir=ROOT / "tests" / "fonts",
        n=None,
        seed=None,
        out_dir=ROOT / "data" / "parity",
        experiments="--experiments" in sys.argv,
    )
