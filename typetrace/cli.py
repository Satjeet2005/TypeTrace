"""Typer CLI: development and benchmark harness (not a product surface yet)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Annotated

import typer

app = typer.Typer(
    help="TypeTrace: typography reverse-engineering (engine dev harness).", no_args_is_help=True
)
dev_app = typer.Typer(help="Developer experiments.", no_args_is_help=True)
app.add_typer(dev_app, name="dev")
bench_app = typer.Typer(help="Benchmark suites and gates.", no_args_is_help=True)
app.add_typer(bench_app, name="bench")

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


def _bench_path() -> None:
    if str(_REPO_ROOT) not in sys.path:  # bench/ is a dev harness outside the package
        sys.path.insert(0, str(_REPO_ROOT))


@bench_app.command("gen")
def bench_gen(
    suite: Annotated[str, typer.Option(help="synth-tune | synth-hinted")],
    fonts: Annotated[Path, typer.Option(help="Fixture fonts.")] = _REPO_ROOT / "tests" / "fonts",
    n: Annotated[int | None, typer.Option(help="Override sample count (debug).")] = None,
    out: Annotated[Path | None, typer.Option(help="Output root (default data/datasets).")] = None,
) -> None:
    """Generate a Synth suite with Chromium (images + labels.parquet)."""
    _bench_path()
    from bench.generators.synth import SUITES, generate

    if suite not in SUITES:
        typer.echo(f"unknown suite {suite!r}; known: {sorted(SUITES)}", err=True)
        raise typer.Exit(code=2)
    df = generate(suite, fonts, out, n)
    typer.echo(f"{suite}: {len(df)} samples -> {(out or _REPO_ROOT / 'data' / 'datasets') / suite}")


@bench_app.command("m2")
def bench_m2(
    suite: Annotated[str, typer.Option(help="synth-tune | synth-hinted")] = "synth-tune",
    report_dir: Annotated[Path, typer.Option(help="Where to write tables/images.")] = _REPO_ROOT
    / "data"
    / "m2",
    worst_dir: Annotated[Path | None, typer.Option(help="Save the 10 worst cases here.")] = None,
) -> None:
    """M2 gate evaluation: x-height accuracy and OCR character accuracy on a suite."""
    _bench_path()
    from bench.m2_eval import run_m2

    run_m2(suite, report_dir, worst_dir)


@dev_app.command("metrics")
def dev_metrics(
    image: Path,
    bbox: Annotated[str | None, typer.Option(help="x0,y0,x1,y1 (image px).")] = None,
    text: Annotated[str | None, typer.Option(help="Known text (skips OCR).")] = None,
) -> None:
    """Preprocess an image, read its text, and print line metrics as JSON."""
    from typetrace.ingest import load_image, preprocess
    from typetrace.models import BBox
    from typetrace.text import TesseractOcr, measure_line, read_line

    box = (
        BBox(**dict(zip(("x0", "y0", "x1", "y1"), (int(v) for v in bbox.split(",")), strict=True)))
        if bbox
        else None
    )
    pre = preprocess(load_image(image), box)
    line = read_line(pre.coverage, TesseractOcr(), text)
    m = measure_line(pre.coverage, line.text)
    typer.echo(
        json.dumps(
            {
                "text": line.text,
                "text_source": line.source,
                "ocr_conf": line.conf,
                "skew_deg": pre.skew_deg,
                "deskewed": pre.deskewed,
                "bg": pre.bg,
                "fg": pre.fg,
                "metrics": m.model_dump(),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    app()
