"""End-to-end offline evaluation: mock provider -> responses -> scored.jsonl -> metrics.json."""

from __future__ import annotations

import json

from typer.testing import CliRunner

from visuforge.evaluate.cli import app
from visuforge.evaluate.config import ProviderConfig, RunConfig
from visuforge.evaluate.runner import evaluate
from visuforge.evaluate.scoring import score_run
from visuforge.metrics import compute_metrics


def test_mock_run_end_to_end(small_dataset, tmp_path):
    run_dir = tmp_path / "mock_image"
    cfg = ProviderConfig(kind="mock", model="mock-random")
    m = evaluate(small_dataset, run_dir, cfg, "image", provider_name="mock_random", run_cfg=RunConfig())
    n_public = len((small_dataset / "public/tasks.jsonl").read_text().splitlines())
    assert m["mock"] is True and m["n_tasks"] == n_public
    man = json.loads((small_dataset / "manifest.json").read_text())
    assert m["dataset_public_tasks_sha256"] == man["hashes"]["public_tasks"]
    assert len(m["prompt_sha256"]) == 64

    rows = score_run(run_dir, small_dataset)
    assert len(rows) == n_public and all(r["mock"] for r in rows)
    assert {"correct", "reference", "family", "level", "traps", "pair", "answer_type"} <= set(rows[0])
    assert (run_dir / "scored.jsonl").exists()

    met = compute_metrics(rows, m)
    assert met["mock"] is True and "MOCK" in met["warning"]
    assert met["overall"]["n"] == n_public
    assert set(met["by_family"]) <= {"count", "flow", "reach_set", "route_gates", "bottleneck", "isolation"}
    # mock-random invents labels, so label answers include hallucinations
    assert met["hallucination"]["all_label_types"]["n"] > 0

    # deterministic: a second independent run gives identical parsed answers
    evaluate(small_dataset, tmp_path / "again", cfg, "image", provider_name="mock_random")
    a = {r["task_id"]: r["parsed"] for r in rows}
    b = {r["task_id"]: r["parsed"] for r in score_run(tmp_path / "again", small_dataset)}
    assert a == b


def test_cli_run_score_metrics_compare(small_dataset, tmp_path):
    cfg = tmp_path / "eval.toml"
    cfg.write_text(
        '[run]\nconcurrency = 2\n[providers.mock_random]\nkind = "mock"\nmodel = "mock-random"\n'
        '[providers.mock_constant]\nkind = "mock"\nmodel = "mock-constant"\n'
    )
    r = CliRunner()
    common = ["--dataset", str(small_dataset), "--config", str(cfg), "--provider", "mock_random"]
    res = r.invoke(app, ["run", *common, "--condition", "image", "--out", str(tmp_path / "img")])
    assert res.exit_code == 0, res.output
    res = r.invoke(app, ["run", *common, "--condition", "text_only", "--out", str(tmp_path / "txt")])
    assert res.exit_code == 0, res.output
    res = r.invoke(app, ["run", *common, "--dry-run", "--out", str(tmp_path / "dry")])
    assert res.exit_code == 0 and not (tmp_path / "dry").exists()
    res = r.invoke(app, ["score", "--run", str(tmp_path / "img"), "--dataset", str(small_dataset)])
    assert res.exit_code == 0, res.output
    res = r.invoke(
        app,
        [
            "metrics",
            "--run",
            str(tmp_path / "img"),
            "--dataset",
            str(small_dataset),
            "--compare-run",
            str(tmp_path / "txt"),
        ],
    )
    assert res.exit_code == 0, res.output
    met = json.loads((tmp_path / "img/metrics.json").read_text())
    assert met["mock"] is True
    comp = met["comparison"]
    assert comp["kind"] == "image_vs_text_only" and comp["n_shared"] == met["overall"]["n"]
    assert 0.0 <= comp["mcnemar_exact_p"] <= 1.0
    assert "definitions" in met
    res = r.invoke(app, ["estimate", "--dataset", str(small_dataset), "--config", str(cfg)])
    assert res.exit_code == 0 and "mock_constant" in res.output
