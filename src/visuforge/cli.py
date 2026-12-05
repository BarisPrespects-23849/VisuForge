"""VisuForge command-line interface."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import typer

app = typer.Typer(
    add_completion=False, no_args_is_help=True, help="VisuForge visual reasoning benchmark factory"
)


def _wire_subapps() -> None:
    from visuforge.evaluate.cli import app as eval_app
    from visuforge.report.cli import app as report_app
    from visuforge.shortcuts.cli import app as shortcuts_app

    app.add_typer(eval_app, name="eval", help="Frontier-model evaluation (public data only)")
    app.add_typer(report_app, name="report", help="Build the interactive offline benchmark explorer")
    app.add_typer(shortcuts_app, name="shortcuts", help="Deterministic shortcut baselines (exploratory)")


_wire_subapps()


@app.command()
def generate(
    config: Path = typer.Option(Path("configs/slice.toml"), help="TOML generation config"),
    out: Path = typer.Option(Path("outputs/dataset"), help="output directory"),
    force: bool = typer.Option(False, help="overwrite an existing output directory"),
) -> None:
    """Generate, render, validate and export a dataset."""
    from visuforge.dataset import build_dataset, load_config

    if out.exists():
        if not force:
            typer.echo(f"{out} exists; pass --force to overwrite", err=True)
            raise typer.Exit(2)
        shutil.rmtree(out)
    cfg = load_config(config)

    def progress(level: int, made: int, total: int) -> None:
        typer.echo(f"  level {level}: {made}/{total} scenes", err=True)

    manifest = build_dataset(cfg, out, progress=progress)
    typer.echo(json.dumps(manifest["counts"], indent=2))
    typer.echo(f"public hash  {manifest['hashes']['public_tasks'][:16]}")
    typer.echo(f"private hash {manifest['hashes']['private_tasks'][:16]}")


@app.command()
def validate(dataset: Path = typer.Argument(..., help="dataset directory")) -> None:
    """Re-validate an exported dataset from its files alone (exit code 1 on any failure)."""
    from visuforge.validate.dataset import validate_dataset

    report = validate_dataset(dataset)
    typer.echo(json.dumps(report["summary"], indent=2))
    for issue in report["issues"][:50]:
        typer.echo(f"  - {issue}", err=True)
    raise typer.Exit(0 if report["summary"]["ok"] else 1)


@app.command()
def faults(
    dataset: Path = typer.Argument(..., help="a dataset that currently validates cleanly"),
    out: Path = typer.Option(Path("evidence/fault_matrix.json"), help="where to write the matrix"),
    work: Path = typer.Option(Path("outputs/_faults"), help="scratch directory"),
) -> None:
    """Fault-injection matrix: corrupt copies of the dataset and record which validators catch each fault."""
    from visuforge.validate.faults import run_fault_matrix

    res = run_fault_matrix(dataset, work)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, indent=2) + "\n")
    for r in res["rows"]:
        mark = "DETECTED" if r.get("detected") else ("n/a" if not r["applied"] else "MISSED")
        typer.echo(f"{mark:9s} {r['fault']:30s} {','.join(r.get('flagged_checks', []))}")
    typer.echo(f"detected {res['faults_detected']}/{res['faults_applied']} applied faults -> {out}")
    raise typer.Exit(0 if res["faults_detected"] == res["faults_applied"] and res["baseline_clean_ok"] else 1)


@app.command("raster-check")
def raster_check(
    dataset: Path = typer.Argument(..., help="dataset directory"),
    out: Path | None = typer.Option(None, help="write the JSON report here"),
    faults: bool = typer.Option(False, help="also inject PNG-only faults and report the detection rate"),
    fault_scenes: int | None = typer.Option(None, help="limit the fault matrix to the first N scenes"),
) -> None:
    """Independent PNG-vs-SVG check (resvg re-render; optional extra `raster`). Exit 1 on any issue, 3 if skipped."""
    from visuforge.validate.raster_integrity import RendererUnavailable, check_dataset, check_image

    try:
        rep = check_dataset(dataset)
    except RendererUnavailable as e:
        typer.echo(f"SKIPPED: {e}", err=True)
        raise typer.Exit(3) from None
    ok = rep["summary"]["ok"]
    if faults:
        from visuforge.validate.raster_faults import run_raster_faults

        fm = run_raster_faults(dataset, check_image, max_scenes=fault_scenes)
        rep["fault_matrix"] = fm
        for name, row in fm["by_fault"].items():
            typer.echo(f"  {name:22s} detected {row['detected']}/{row['applied']}", err=True)
        typer.echo(f"  faults detected {fm['faults_detected']}/{fm['faults_applied']}", err=True)
        ok = ok and fm["faults_detected"] == fm["faults_applied"] and not fm["clean_rerender_mismatch"]
    typer.echo(json.dumps(rep["summary"], indent=2))
    for issue in rep["issues"][:50]:
        typer.echo(f"  - {issue}", err=True)
    if out is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(rep, indent=2, sort_keys=True) + "\n")
    raise typer.Exit(0 if ok else 1)


def _demo_extras(out: Path, ev: Path, ds: Path) -> dict:
    """Optional dashboard inputs for the demo. Each is skipped (view hidden) if its source is unavailable."""
    import runpy

    extras: dict = {}
    for key, doc in (
        ("methodology_file", "docs/methodology.md"),
        ("limitations_file", "docs/limitations.md"),
    ):
        if Path(doc).exists():
            extras[key] = Path(doc)
    cfg, gate_script = Path("configs/challenge_direction.toml"), Path("scripts/challenge_gate.py")
    if cfg.exists() and gate_script.exists():
        from visuforge.dataset import build_dataset, load_config

        chal = out / "challenge_direction"
        build_dataset(load_config(cfg), chal)
        gate = runpy.run_path(str(gate_script))["run"](chal)
        (ev / "challenge_gate.json").write_text(
            json.dumps(gate, indent=2, sort_keys=True, default=str) + "\n"
        )
        extras.update(challenge_dir=chal, challenge_gate=ev / "challenge_gate.json")
        typer.echo(
            f"      challenge: {gate['n_tasks']} tasks, gate {'PASS' if gate['gate']['pass'] else 'FAIL'}"
        )
    committed = Path("evidence/shortcut_baselines_benchmark.json")
    if committed.exists():  # benchmark baselines (host checkout); not in the Docker build context
        extras["baselines_file"] = committed
    else:  # Docker: compute on the demo dataset itself (fitted in-sample; labelled in the report)
        from visuforge.shortcuts.baselines import run_baselines, write_report

        j, _ = write_report(run_baselines(ds), ev, "shortcut_baselines_demo")
        extras["baselines_file"] = j
    return extras


@app.command()
def demo(
    out: Path = typer.Option(Path("outputs/demo"), help="demo output directory"),
    config: Path = typer.Option(Path("configs/demo.toml")),
) -> None:
    """Offline end-to-end run: generate -> validate -> fault matrix -> MOCK evaluation -> report. No API keys."""
    from visuforge.dataset import build_dataset, load_config
    from visuforge.evaluate.config import load_eval_config
    from visuforge.evaluate.runner import evaluate
    from visuforge.evaluate.scoring import score_run
    from visuforge.metrics import compute_metrics
    from visuforge.report import build_report
    from visuforge.validate.dataset import validate_dataset
    from visuforge.validate.faults import run_fault_matrix

    if out.exists():
        shutil.rmtree(out)
    ds = out / "dataset"
    typer.echo("[1/5] generate")
    man = build_dataset(load_config(config), ds)
    typer.echo(
        f"      {man['counts']['tasks_accepted']} tasks, {man['counts']['pairs']} pairs, scenes {man['counts']['scenes']}"
    )
    typer.echo("[2/5] validate (re-derived from files)")
    rep = validate_dataset(ds)
    typer.echo(f"      ok={rep['summary']['ok']} checks={sum(rep['summary']['checks_run'].values())}")
    typer.echo("[3/5] fault-injection matrix")
    ev = out / "evidence"
    ev.mkdir(parents=True, exist_ok=True)
    fm = run_fault_matrix(ds, out / "_faults")
    shutil.rmtree(out / "_faults", ignore_errors=True)
    (ev / "fault_matrix.json").write_text(json.dumps(fm, indent=2) + "\n")
    (ev / "validation_summary.json").write_text(json.dumps(rep["summary"], indent=2) + "\n")
    typer.echo(f"      detected {fm['faults_detected']}/{fm['faults_applied']} injected faults")
    typer.echo("[4/5] MOCK evaluation (infrastructure test only; NOT model performance)")
    ecfg = load_eval_config(Path("configs/eval.mock.toml"))
    run_dirs = []
    for cond in ("image", "text_only"):
        name, pcfg = ecfg.provider("mock_random")
        rd = out / "runs" / f"mock_random_{cond}"
        rman = evaluate(ds, rd, pcfg, cond, provider_name=name, run_cfg=ecfg.run)
        rows = score_run(rd, ds)
        (rd / "metrics.json").write_text(
            json.dumps(compute_metrics(rows, rman), indent=2, sort_keys=True) + "\n"
        )
        run_dirs.append(rd)
    typer.echo("[5/5] report (+ Directional Shortcut Challenge and shortcut baselines, exploratory)")
    extras = _demo_extras(out, ev, ds)
    build_report(ds, run_dirs, out / "report", evidence_dir=ev, **extras)
    typer.echo(f"done -> open {out / 'report' / 'index.html'}")
    ok = rep["summary"]["ok"] and fm["faults_detected"] == fm["faults_applied"]
    raise typer.Exit(0 if ok else 1)


if __name__ == "__main__":
    app()
