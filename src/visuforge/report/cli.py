"""`report` sub-app: build the static benchmark explorer."""

from __future__ import annotations

from pathlib import Path

import typer

DEFAULT_CHALLENGE = Path("outputs/challenge_direction")
DEFAULT_GATE = Path("evidence/challenge_direction/gate.json")
DEFAULT_BASELINES = Path("evidence/shortcut_baselines_benchmark.json")
DEFAULT_METHODOLOGY = Path("docs/methodology.md")
DEFAULT_LIMITATIONS = Path("docs/limitations.md")

app = typer.Typer(add_completion=False, no_args_is_help=True, help="Build the static benchmark explorer")


@app.callback()
def _main() -> None:
    """Static, offline benchmark explorer (open index.html in a browser)."""


@app.command()
def build(
    dataset: Path = typer.Option(..., help="dataset directory (with public/ and private/)"),
    run: list[Path] = typer.Option(None, help="evaluation run directory; repeat for several runs"),
    evidence: Path = typer.Option(None, help="optional directory of validation evidence (JSON / text)"),
    out: Path = typer.Option(..., help="output directory (recreated)"),
    hypotheses: list[Path] = typer.Option(None, help="`visuforge eval hypotheses` output JSON; repeatable"),
    challenge: Path = typer.Option(
        None,
        help=f"Directional Shortcut Challenge dataset dir (supplementary; default {DEFAULT_CHALLENGE} if present)",
    ),
    challenge_gate: Path = typer.Option(
        None, help=f"challenge shortcut-gate JSON (default {DEFAULT_GATE} if present)"
    ),
    challenge_run: list[Path] = typer.Option(
        None, help="evaluation run on the challenge set; repeatable. Without one, model slots show 'pending'"
    ),
    baselines: Path = typer.Option(
        None, help=f"shortcut-baselines JSON (exploratory; default {DEFAULT_BASELINES} if present)"
    ),
    methodology: Path = typer.Option(
        None,
        help=f"methodology markdown linked from the tier banner (default {DEFAULT_METHODOLOGY} if present)",
    ),
    limitations: Path = typer.Option(
        None,
        help=f"limitations markdown indexed under Reproducibility (default {DEFAULT_LIMITATIONS} if present)",
    ),
    no_extras: bool = typer.Option(
        False,
        "--no-extras",
        help="do not auto-detect the challenge, baselines, methodology and limitations inputs",
    ),
) -> None:
    """Build index.html + data.js + images into OUT."""
    from visuforge.report.builder import build_report

    def pick(given: Path | None, default: Path) -> Path | None:
        if given is not None:
            if not given.exists():
                raise typer.BadParameter(f"{given} does not exist")
            return given
        return None if no_extras or not default.exists() else default

    ch = pick(challenge, DEFAULT_CHALLENGE)
    data = build_report(
        dataset,
        list(run or []),
        out,
        evidence_dir=evidence,
        hypotheses_files=list(hypotheses or []),
        challenge_dir=ch,
        challenge_gate=pick(challenge_gate, DEFAULT_GATE) if ch is not None else None,
        challenge_runs=list(challenge_run or []),
        baselines_file=pick(baselines, DEFAULT_BASELINES),
        methodology_file=pick(methodology, DEFAULT_METHODOLOGY),
        limitations_file=pick(limitations, DEFAULT_LIMITATIONS),
    )
    chd = data.get("challenge")
    if chd is not None:
        n_mock = sum(1 for s in chd["series"] if s["mock"])
        typer.echo(
            f"challenge: {len(chd['tasks'])} tasks, {len(chd['images'])} images, {len(chd['pairs'])} pairs, "
            f"{len(chd['series'])} series ({n_mock} mock)" + ("" if chd["gate"] else ", no gate JSON")
        )
    if data.get("baselines") is not None:
        typer.echo(f"baselines: {data['baselines']['source']} (exploratory)")
    n_series = len(data["series"])
    mock = sum(1 for s in data["series"] if s["mock"])
    typer.echo(
        f"wrote {out / 'index.html'}  ({len(data['tasks'])} tasks, {len(data['pairs'])} pairs, "
        f"{n_series} model series, {mock} mock)"
    )
    if data["missing_images"]:
        typer.echo(f"warning: {len(data['missing_images'])} referenced images missing", err=True)


@app.command()
def figures(
    dataset: Path = typer.Option(..., help="dataset directory (private references are read here)"),
    hypotheses: list[Path] = typer.Option(..., help="`visuforge eval hypotheses` output JSON; one per model"),
    label: list[str] = typer.Option(..., help="display label per --hypotheses, same order"),
    out: Path = typer.Option(Path("outputs/figures"), help="output directory for SVG + PNG"),
) -> None:
    """Publication figures (H1, H3, H4, level and family accuracy) as SVG + PNG. Makes no API calls."""
    from visuforge.report.figures import build_figures

    if len(label) != len(hypotheses):
        raise typer.BadParameter("give one --label per --hypotheses")
    for p in build_figures(list(zip(label, hypotheses, strict=True)), dataset, out):
        typer.echo(f"wrote {p}")


if __name__ == "__main__":
    app()
