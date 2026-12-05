"""`shortcuts` sub-app: deterministic shortcut baselines (methodology 11b.3 item 3; EXPLORATORY)."""

from __future__ import annotations

from pathlib import Path

import typer

app = typer.Typer(
    add_completion=False, no_args_is_help=True, help="Deterministic shortcut baselines (exploratory)"
)


@app.callback()
def _main() -> None:
    """Idealised shortcut readers run on dataset files only (never on evaluation runs)."""


@app.command()
def run(
    dataset: Path = typer.Argument(..., help="dataset directory (with private/tasks.jsonl, scenes, svg)"),
    out: Path = typer.Option(..., help="output directory"),
    majority_from: Path = typer.Option(
        None, help="dataset to fit majority/question_only on (default: outputs/dev; never the scored split)"
    ),
    name: str = typer.Option("baselines", help="output file stem: NAME.json and NAME.md"),
) -> None:
    """Write NAME.json + NAME.md: accuracy per baseline x family / level / trap tag / matched group / pair kind."""
    from visuforge.shortcuts.baselines import BASELINES, run_baselines, write_report

    rep = run_baselines(dataset, majority_from)
    j, m = write_report(rep, out, name)
    for b in BASELINES:
        s = rep["summary"][b]
        acc = "N/A" if s["overall"] is None else f"{s['overall']:.3f}"
        ds = "N/A" if s["direction_sensitive"] is None else f"{s['direction_sensitive']:.3f}"
        typer.echo(f"{b:18s} overall {acc} (n={s['overall_n_applicable']})  direction-sensitive {ds}")
    if rep["fitted_baselines_source"]["in_sample"]:
        typer.echo("NOTE: majority/question_only fitted in-sample (optimistic).")
    typer.echo(f"wrote {j} and {m} (EXPLORATORY; dataset properties, not model results)")
