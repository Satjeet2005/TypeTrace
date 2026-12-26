"""Typer CLI: development and benchmark harness (not a product surface yet)."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Annotated

import typer

app = typer.Typer(
    help="TypeTrace: typography reverse-engineering (engine dev harness).", no_args_is_help=True
)
dev_app = typer.Typer(help="Developer experiments.", no_args_is_help=True)
app.add_typer(dev_app, name="dev")

_REPO_ROOT = Path(__file__).resolve().parent.parent


@app.command()
def analyze(image: Path) -> None:
    """Analyse an image (implemented in M4)."""
    typer.echo(f"analyze is not implemented until M4 (got {image}).", err=True)
    raise typer.Exit(code=2)


@dev_app.command()
def parity(
    fonts: Annotated[Path, typer.Option(help="Directory of fixture fonts.")] = _REPO_ROOT
    / "tests"
    / "fonts",
    n: Annotated[int | None, typer.Option(help="Samples (default: config).")] = None,
    seed: Annotated[int | None, typer.Option(help="RNG seed (default: config).")] = None,
    out: Annotated[Path, typer.Option(help="Output directory.")] = _REPO_ROOT / "data" / "parity",
    experiments: Annotated[
        bool, typer.Option(help="Also run hinting/gamma/sub-pixel sweeps.")
    ] = False,
    worst_dir: Annotated[Path | None, typer.Option(help="Save the 5 worst cases here.")] = None,
) -> None:
    """Compare our renderer with headless Chromium (coverage IoU after alignment)."""
    if str(_REPO_ROOT) not in sys.path:  # bench/ is a dev harness outside the package
        sys.path.insert(0, str(_REPO_ROOT))
    from bench.generators.parity import main as parity_main

    parity_main(
        fonts_dir=fonts, n=n, seed=seed, out_dir=out, experiments=experiments, worst_dir=worst_dir
    )


if __name__ == "__main__":
    app()
