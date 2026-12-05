"""`visuforge eval ...` sub-commands (typer sub-app; wired into the main CLI by the coordinator)."""

from __future__ import annotations

import json
from pathlib import Path

import typer

app = typer.Typer(
    add_completion=False, no_args_is_help=True, help="Frontier-model evaluation (public data only)"
)


def _cfg(config: Path, provider: str | None):
    from visuforge.evaluate.config import load_eval_config

    cfg = load_eval_config(config)
    name, pcfg = cfg.provider(provider)
    return cfg, name, pcfg


@app.command()
def run(
    dataset: Path = typer.Option(..., help="dataset directory (only public/ is sent to the model)"),
    config: Path = typer.Option(..., help="eval TOML config"),
    condition: str = typer.Option("image", help="image | text_only"),
    out: Path = typer.Option(..., help="run directory (re-using it resumes the run)"),
    provider: str | None = typer.Option(None, help="provider key from the config (needed if several)"),
    limit: int | None = typer.Option(None, help="evaluate only the first N tasks (after ordering)"),
    dry_run: bool = typer.Option(False, "--dry-run", help="print the estimate and exit; makes no calls"),
    subset: str = typer.Option(
        "all", help="all | tierA | textB | levels | pilot (never splits groups/pairs)"
    ),
    subset_seed: int = typer.Option(0, help="seed for sampled subsets"),
) -> None:
    """Query a provider for every public task and write responses.jsonl + run_manifest.json."""
    from visuforge.evaluate.runner import estimate, evaluate

    cfg, name, pcfg = _cfg(config, provider)
    from visuforge.evaluate.subsets import select_task_ids

    keep = set(select_task_ids(dataset, subset, subset_seed))

    def task_filter(t) -> bool:
        return t.task_id in keep

    if dry_run:
        typer.echo(json.dumps(estimate(dataset, pcfg, condition, cfg.run, limit, task_filter), indent=2))
        return

    def progress(done: int, total: int) -> None:
        if done == total or done % 10 == 0:
            typer.echo(f"  {done}/{total}", err=True)

    from visuforge.evaluate.config import ConfigError
    from visuforge.evaluate.runner import RunDirBusyError

    try:
        m = evaluate(
            dataset,
            out,
            pcfg,
            condition,
            provider_name=name,
            run_cfg=cfg.run,
            limit=limit,
            progress=progress,
            task_filter=task_filter,
        )
    except ConfigError as e:
        typer.echo(f"configuration error: {e}", err=True)
        raise typer.Exit(2) from None
    except RunDirBusyError as e:
        typer.echo(f"STOP: {e}", err=True)
        raise typer.Exit(4) from None
    typer.echo(json.dumps({"run_id": m["run_id"], "mock": m["mock"], **m["sessions"][-1]}, indent=2))
    stopped = m["sessions"][-1].get("stopped")
    if stopped:
        typer.echo(
            f"STOPPED: {stopped['reason']} ({stopped['quota_id']}, limit {stopped['quota_value']}). "
            "Unanswered tasks stay missing; re-run the same command later (quota reset / load drop) to resume.",
            err=True,
        )
    if m["mock"]:
        typer.echo("NOTE: mock provider run; results are not model performance.", err=True)


@app.command()
def score(
    run: Path = typer.Option(..., "--run", help="run directory"),
    dataset: Path = typer.Option(..., help="dataset directory (private references are read here)"),
) -> None:
    """Score responses against private references -> scored.jsonl."""
    from collections import Counter

    from visuforge.evaluate.scoring import score_run

    rows = score_run(run, dataset)
    typer.echo(
        json.dumps(
            {"n": len(rows), "correct": sum(r["correct"] for r in rows), **Counter(r["status"] for r in rows)}
        )
    )


@app.command()
def metrics(
    run: Path = typer.Option(..., "--run", help="run directory"),
    dataset: Path = typer.Option(..., help="dataset directory"),
    compare_run: Path | None = typer.Option(None, help="second run over the same tasks (paired comparison)"),
) -> None:
    """(Re)score and write metrics.json (with a definitions block)."""
    from visuforge.evaluate.scoring import score_run
    from visuforge.metrics import compare_runs, compute_metrics

    man = json.loads((run / "run_manifest.json").read_text())
    rows = score_run(run, dataset)
    m = compute_metrics(rows, man)
    if compare_run is not None:
        man_b = json.loads((compare_run / "run_manifest.json").read_text())
        rows_b = score_run(compare_run, dataset)
        kind = (
            "image_vs_text_only"
            if {man.get("condition"), man_b.get("condition")} == {"image", "text_only"}
            and man.get("model") == man_b.get("model")
            else "run_vs_run"
        )
        m["comparison"] = {
            "kind": kind,
            **compare_runs(
                rows,
                rows_b,
                f"{man.get('provider')}/{man.get('model')}/{man.get('condition')}",
                f"{man_b.get('provider')}/{man_b.get('model')}/{man_b.get('condition')}",
            ),
        }
    (run / "metrics.json").write_text(json.dumps(m, indent=2, sort_keys=True) + "\n")
    o = m["overall"]
    typer.echo(
        json.dumps(
            {
                "mock": m["mock"],
                "n": o["n"],
                "strict_accuracy": o["strict_accuracy"],
                "conditional_accuracy": o["conditional_accuracy"],
                "comparison_p": m.get("comparison", {}).get("mcnemar_exact_p"),
            }
        )
    )
    typer.echo(f"wrote {run / 'metrics.json'}", err=True)


@app.command("estimate")
def estimate_cmd(
    dataset: Path = typer.Option(..., help="dataset directory"),
    config: Path = typer.Option(..., help="eval TOML config"),
    condition: str = typer.Option("image", help="image | text_only"),
    provider: str | None = typer.Option(None, help="provider key (default: all configured providers)"),
    limit: int | None = typer.Option(None),
) -> None:
    """Estimate calls, tokens and cost (prices from config only). Makes no calls."""
    from visuforge.evaluate.config import load_eval_config
    from visuforge.evaluate.runner import estimate

    cfg = load_eval_config(config)
    names = [provider] if provider else sorted(cfg.providers)
    res = {n: estimate(dataset, cfg.provider(n)[1], condition, cfg.run, limit) for n in names}
    typer.echo(json.dumps(res, indent=2))


@app.command("discover-gemini")
def discover_gemini(
    probe: list[str] = typer.Option(
        [], help="model ids to probe with one tiny image request each (free tier)"
    ),
    out: Path = typer.Option(Path("evidence/gemini_models.json")),
) -> None:
    """List Gemini models usable with GEMINI_API_KEY (env or .env); optionally probe image input. Key never printed."""
    from visuforge.evaluate.config import ProviderConfig
    from visuforge.evaluate.discover import list_models, probe_image
    from visuforge.evaluate.providers.base import api_key

    key = api_key(ProviderConfig(kind="gemini", model="-", api_key_env="GEMINI_API_KEY"), "GEMINI_API_KEY")
    models = list_models(key)
    res = {"models": models, "probes": [probe_image(key, m) for m in probe]}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, indent=2) + "\n")
    for m in models:
        typer.echo(
            f"{m['id']:45s} in={m['input_token_limit']} out={m['output_token_limit']} thinking={m['thinking']}"
        )
    for p in res["probes"]:
        typer.echo(json.dumps(p))


@app.command()
def hypotheses(
    run: list[Path] = typer.Option(
        ..., "--run", help="image-condition run directory (repeat to merge subsets)"
    ),
    dataset: Path = typer.Option(..., help="dataset directory"),
    text_run: Path | None = typer.Option(None, help="text_only run of the same model (H1)"),
    out: Path = typer.Option(..., help="output JSON path"),
) -> None:
    """Pre-registered H1-H4 with minimum-sample checks and Holm -> OUT (JSON)."""
    from visuforge.evaluate.hypotheses import confirmatory, merge_runs
    from visuforge.evaluate.scoring import score_run

    img = merge_runs([score_run(r, dataset) for r in run])
    txt = score_run(text_run, dataset) if text_run else None
    res = confirmatory(img, txt)
    res["runs"] = {"image": [str(r) for r in run], "text_only": str(text_run) if text_run else None}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, indent=2, sort_keys=True) + "\n")
    for k, v in res["hypotheses"].items():
        typer.echo(
            f"{k}: role={v['role']} estimate={v.get('estimate')} p={v.get('p')} "
            f"p_holm={v.get('p_holm')} supported={v.get('supported')}"
        )
    if res["mock"]:
        typer.echo("NOTE: mock provider run; results are not model performance.", err=True)


@app.command()
def freeze(
    dataset: Path = typer.Option(..., help="frozen benchmark dataset directory"),
    config: Path = typer.Option(..., help="eval TOML config"),
    provider: str = typer.Option(..., help="provider key from the config"),
    tier: str = typer.Option(..., help="sampling tier from methodology section 6"),
    plan: list[str] = typer.Option(..., help="condition:subset, repeatable, e.g. image:tierA"),
    data_use: str = typer.Option(..., help="provider data-use terms in force, e.g. 'gemini free tier'"),
    out: Path = typer.Option(Path("evidence/freeze")),
) -> None:
    """Write the per-model freeze record (refuses while hashed code is uncommitted). Makes no API calls."""
    from visuforge.evaluate.freeze import freeze_record

    cfg, name, pcfg = _cfg(config, provider)
    steps = [dict(zip(("condition", "subset"), p.split(":", 1), strict=True)) for p in plan]
    try:
        rec = freeze_record(dataset, name, pcfg, tier, steps, data_use)
    except RuntimeError as e:
        typer.echo(f"refusing to freeze: {e}", err=True)
        raise typer.Exit(2) from None
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{name}__{pcfg.model}.json"
    if path.exists():
        typer.echo(f"refusing to overwrite existing freeze record {path}", err=True)
        raise typer.Exit(2)
    path.write_text(json.dumps(rec, indent=2, sort_keys=True) + "\n")
    typer.echo(f"wrote {path}")


if __name__ == "__main__":
    app()
