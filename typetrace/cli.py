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

index_app = typer.Typer(help="Font index (M3).", no_args_is_help=True)
app.add_typer(index_app, name="index")

_REPO_ROOT = Path(__file__).resolve().parent.parent


def _progress(n: int, total: int) -> None:
    if n % 100 == 0 or n == total:
        typer.echo(f"  {n}/{total}", err=True)


@index_app.command("build")
def index_build(
    fonts: Annotated[Path, typer.Option(help="Corpus fonts directory.")] = _REPO_ROOT
    / "data"
    / "fonts",
    out: Annotated[Path, typer.Option(help="Index output directory.")] = _REPO_ROOT
    / "data"
    / "index",
    limit: Annotated[int | None, typer.Option(help="Only the first N families (debug).")] = None,
    adapter: Annotated[Path | None, typer.Option(help="LoRA adapter file.")] = None,
    device: Annotated[str, typer.Option(help="torch device for embedding.")] = "cpu",
) -> None:
    """Render index strings for every instance of the indexed families, embed, build HNSW."""
    import logging

    from typetrace.index.build import build_index_data
    from typetrace.index.corpus import enumerate_instances, load_corpus_config
    from typetrace.index.embed import DinoEmbedder
    from typetrace.output.index_store import write_index

    logging.basicConfig(level=logging.WARNING)
    indexed, _ = load_corpus_config()
    items = enumerate_instances(fonts, indexed[:limit] if limit else indexed)
    typer.echo(f"{len(items)} instances from {len({i.slug for i, _ in items})} families")
    data = build_index_data(
        items,
        DinoEmbedder(adapter=adapter, use_adapter=adapter is not None or None, device=device),
        progress=_progress,
    )
    write_index(data, out)
    typer.echo(f"index: {len(data.instances)} instances, {len(data.embeddings)} vectors -> {out}")


@index_app.command("build-glyph")
def index_build_glyph(
    index: Annotated[Path, typer.Option(help="Index directory.")] = _REPO_ROOT / "data" / "index",
    model: Annotated[Path, typer.Option(help="Trained glyph model.")] = _REPO_ROOT
    / "data"
    / "models"
    / "glyph-v1.pt",
    device: Annotated[str, typer.Option(help="torch device for embedding.")] = "cpu",
) -> None:
    """Embed clean renders of every (instance, character) into glyph prototypes (M7.1)."""
    from typetrace.index.glyph_protos import build_protos
    from typetrace.index.store import FontIndex
    from typetrace.output.index_store import write_glyph_protos

    arrays = build_protos(FontIndex(index), model, device, progress=_progress)
    path = write_glyph_protos(arrays, index)
    typer.echo(f"glyph prototypes: {len(arrays['emb'])} (instance, char) pairs -> {path}")


@app.command()
def analyze(
    image: Path,
    bbox: Annotated[str | None, typer.Option(help="x0,y0,x1,y1 (image px).")] = None,
    text: Annotated[str | None, typer.Option(help="Known text (skips OCR).")] = None,
    dpr: Annotated[float | None, typer.Option(help="Device pixel ratio, if known.")] = None,
    out: Annotated[Path | None, typer.Option(help="Write overlay/heatmap/trace here.")] = None,
    workers: Annotated[int | None, typer.Option(help="Process pool size (0 = in-process).")] = None,
) -> None:
    """Analyse one text line in an image: font, weight, size, tracking and CSS (JSON on stdout)."""
    from typetrace.models import AnalyzeRequest, BBox
    from typetrace.pipeline import Engine

    box = (
        BBox(**dict(zip(("x0", "y0", "x1", "y1"), (int(v) for v in bbox.split(",")), strict=True)))
        if bbox
        else None
    )
    engine = Engine(workers=workers)
    try:
        res = engine.analyze(
            AnalyzeRequest(
                image_path=str(image),
                bbox_px=box,
                text=text,
                dpr=dpr,
                out_dir=str(out) if out else None,
            )
        ).result
    finally:
        engine.close()
    typer.echo(res.model_dump_json(indent=2))


@app.command()
def serve(
    host: Annotated[str, typer.Option(help="Bind address.")] = "127.0.0.1",
    port: Annotated[int, typer.Option(help="Port.")] = 8765,
) -> None:
    """Run the REST API (needs the `api` extra: `uv pip install fastapi uvicorn ...`)."""
    import uvicorn

    from typetrace.api.app import create_app

    uvicorn.run(create_app(), host=host, port=port, log_level="info")


@app.command()
def mcp() -> None:
    """Run the MCP server over stdio (tools: analyze_typography, compare_typography, ...)."""
    from typetrace.mcp_server import main as run_mcp

    run_mcp()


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
    suite: Annotated[str, typer.Option(help="synth-tune | synth-val | synth-hinted | synth-test")],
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


@bench_app.command("m4")
def bench_m4(
    suite: str = "synth-tune",
    n: int = 100,
    workers: int = 8,
    out: Path = Path("data/results/m4"),
    name: str = "",
    set_: Annotated[
        list[str] | None, typer.Option("--set", help="section.key=json override")
    ] = None,
    leave_group_out: Annotated[
        bool,
        typer.Option(help="Remove each line's true group from retrieval (simulated open set)."),
    ] = False,
    gate_milestone: Annotated[
        str, typer.Option(help="Milestone label; required (and logged) for synth-val2/unknown2.")
    ] = "",
    ids_file: Annotated[Path | None, typer.Option(help="JSON list of line ids to run.")] = None,
) -> None:
    """M4 gate metrics: run the full pipeline on a Synth suite."""
    from bench.m4_eval import main as run_m4

    run_m4(
        suite=suite,
        n=n,
        workers=workers,
        out=out,
        sets=set_ or [],
        name=name,
        leave_group_out=leave_group_out,
        gate_milestone=gate_milestone,
        ids_file=ids_file,
    )


@bench_app.command("research")
def bench_research(
    name: str,
    suite: str = "synth-val",
    n: int = 1000,
    workers: int = 8,
    baseline: str = "baseline",
    set_: Annotated[
        list[str] | None, typer.Option("--set", help="section.key=json override")
    ] = None,
) -> None:
    """Run an experiment on synth-val and compare it with the stored baseline run."""
    _bench_path()
    from bench.research import research

    print(research(name, suite, n, workers, set_ or [], baseline))


@bench_app.command("run")
def bench_run(
    suite: str = "synth-tune",
    n: int = 1000,
    workers: int = 8,
    frozen: bool = False,
    out: Path = Path("data/results/m4"),
    set_: Annotated[
        list[str] | None, typer.Option("--set", help="section.key=json override")
    ] = None,
) -> None:
    """Run the pipeline on a suite. ``synth-test`` needs ``--frozen`` and is logged."""
    _bench_path()
    from bench.generators.synth import LOCKED_SUITES, frozen_test_access
    from bench.m4_eval import main as run_m4

    if suite in LOCKED_SUITES:
        if not frozen:
            typer.echo(f"{suite} is locked: pass --frozen (the run is logged)", err=True)
            raise typer.Exit(code=2)
        cmd = f"bench run --suite {suite} --frozen --n {n} " + " ".join(
            f"--set {x}" for x in set_ or []
        )
        with frozen_test_access(cmd):
            run_m4(
                suite=suite, n=n, workers=workers, out=out, sets=set_ or [], name=f"{suite}-frozen"
            )
        return
    run_m4(suite=suite, n=n, workers=workers, out=out, sets=set_ or [], name=f"{suite}-n{n}")


@bench_app.command("m4-diag")
def bench_m4_diag(
    n: int = 300,
    workers: int = 8,
    modes: str = "a_ocr,b_oracle_text,c_oracle_family,d_family_only,d_file_only",
    report_only: bool = False,
    tag: str = "",
    set_: Annotated[
        list[str] | None, typer.Option("--set", help="section.key=json override")
    ] = None,
) -> None:
    """M4 diagnostic pass: OCR / oracle text / oracle family on a stratified sample."""
    from bench import m4_diag

    if tag:
        m4_diag.OUT = m4_diag.BASE / tag
        m4_diag.OUT.mkdir(parents=True, exist_ok=True)
        (m4_diag.OUT / "ids.json").write_text((m4_diag.BASE / "ids.json").read_text())
    if not report_only:
        m4_diag.run_modes(n, workers, modes=[m for m in modes.split(",") if m], sets=set_ or [])
    text = m4_diag.report()
    (m4_diag.OUT / "report.md").write_text(text)
    print(text)


@bench_app.command("m4-latency")
def bench_m4_latency(workers: int = 8, step: int = 3) -> None:
    """Latency of halving / piecewise variants on the diagnostic sample."""
    from bench import m4_diag

    print(m4_diag.run_latency(workers, step))


@bench_app.command("m4-tune-fusion")
def bench_m4_tune_fusion(n: int = 400, workers: int = 8, run: bool = True) -> None:
    """Calibrate the retrieval/fit fusion weight on lines outside the diagnostic sample."""
    from bench import m4_diag

    if run:
        m4_diag.run_tune(n, workers)
    print(m4_diag.tune_fusion())


@bench_app.command("m4-tune-fit")
def bench_m4_tune_fit(
    name: str,
    workers: int = 4,
    set_: Annotated[
        list[str] | None, typer.Option("--set", help="section.key=json override")
    ] = None,
) -> None:
    """Truth-file parameter recovery on the calibration lines for one config (lambda tuning)."""
    from bench import m4_diag

    m4_diag.run_tune_fit(set_ or [], name, workers)


@bench_app.command("m3")
def bench_m3(
    suite: Annotated[str, typer.Option(help="Suite to query.")] = "synth-tune",
    index: Annotated[Path, typer.Option(help="Index directory.")] = _REPO_ROOT / "data" / "index",
    report_dir: Annotated[Path, typer.Option(help="Where to write tables.")] = _REPO_ROOT
    / "data"
    / "m3",
    adapter: Annotated[Path | None, typer.Option(help="LoRA adapter file.")] = None,
    device: Annotated[str, typer.Option(help="torch device for embedding.")] = "cpu",
) -> None:
    """M3 gate evaluation: family Recall@1/5/10 of the retrieval index."""
    _bench_path()
    from bench.m3_eval import run_m3

    df = run_m3(suite, index, report_dir, adapter, device)
    typer.echo(f"Recall@10 = {(df['rank'] <= 10).mean():.4f}; see {report_dir}")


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
