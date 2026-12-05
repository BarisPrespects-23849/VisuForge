"""Integration tests for the static benchmark explorer builder.

The evaluation run used here is a FAKE, test-only fixture written on the fly with ``mock: true``; its numbers mean
nothing and exist only to exercise the report's code paths.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from visuforge.report import build_report, load_data_js
from visuforge.report.builder import DATA_PREFIX

OPS = ("crossing_as_junction", "ignore_direction", "ignore_state")


def _tasks(ds: Path) -> list[dict]:
    return [json.loads(x) for x in (ds / "private/tasks.jsonl").read_text().splitlines() if x.strip()]


def make_fake_mock_run(ds: Path, out: Path, condition: str = "image", model: str = "mock-fixture") -> Path:
    """Write a clearly labelled fake mock run: every 3rd task right, trap tasks answered with a misreading."""
    out.mkdir(parents=True)
    (out / "run_manifest.json").write_text(
        json.dumps(
            {
                "run_id": f"test-fixture-mock-{condition}",
                "provider": "mock",
                "model": model,
                "condition": condition,
                "prompt_version": "test",
                "mock": True,
                "note": "FAKE TEST FIXTURE - not model performance",
            }
        )
    )
    lines = []
    for i, t in enumerate(_tasks(ds)):
        if t["validation"]["status"] != "accepted":
            continue
        trap_op = next((op for op in OPS if op in t["traps"]), None)
        if i % 3 == 0:
            parsed, correct, status = t["reference"], True, "ok"
        elif trap_op is not None:
            parsed, correct, status = t["misread_answers"][trap_op], False, "ok"
        elif i % 7 == 1:
            parsed, correct, status = None, False, "invalid"
        else:
            parsed, correct, status = "XV-000", False, "ok"
        lines.append(
            {
                "task_id": t["task_id"],
                "provider": "mock",
                "model": model,
                "condition": condition,
                "status": status,
                "raw_text": f"ANSWER: {parsed} </script><b>x</b>",
                "parsed": parsed,
                "correct": correct,
                "reference": t["reference"],
                "family": t["family"],
                "level": t["level"],
                "traps": t["traps"],
                "pair": t["pair"],
                "latency_s": 0.01 * (i % 5),
                "input_tokens": 100,
                "output_tokens": 5,
                "cost_usd_est": 0.0,
                "mock": True,
            }
        )
    (out / "scored.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lines))
    (out / "metrics.json").write_text(json.dumps({"accuracy_strict": 0.33, "n": len(lines), "mock": True}))
    return out


def _check_common(out: Path, data: dict) -> None:
    for name in ("index.html", "data.js"):
        assert (out / name).is_file()
    assert data == load_data_js(out / "data.js")
    text = (out / "data.js").read_text()
    assert text.startswith(DATA_PREFIX)
    json.loads(text[len(DATA_PREFIX) :].rstrip().rstrip(";"))
    for t in data["tasks"]:
        assert (out / t["img"]).is_file(), t["img"]
    for p in data["pairs"]:
        if "diff_img" in p:
            assert (out / p["diff_img"]).is_file()
    html = (out / "index.html").read_text()
    assert '<script src="data.js"></script>' in html
    # fully offline: no external resources
    assert not re.search(r"""(src|href)=["']https?://""", html)
    assert "/*__STYLE__*/" not in html and "//__APP__" not in html
    # the inlined script must not terminate its own <script> element early
    body = html.split("<script>\n", 1)[1].rsplit("</script>", 1)[0]
    assert "</script" not in body.lower()
    # only the referenced PNGs are copied
    copied = {f"images/{p.name}" for p in (out / "images").glob("*.png") if not p.name.startswith("diff_")}
    assert copied == {t["img"] for t in data["tasks"]}


def test_report_without_runs(small_dataset, tmp_path):
    out = tmp_path / "report"
    data = build_report(small_dataset, [], out)
    _check_common(out, data)
    assert data["series"] == [] and data["any_mock"] is False
    assert len(data["tasks"]) == len(_tasks(small_dataset))
    assert data["dataset"]["hashes"]["public_tasks"]
    # nothing is ever written into the dataset's public directory
    assert not list((small_dataset / "public").glob("**/index.html"))


def test_report_deterministic(small_dataset, tmp_path):
    run = make_fake_mock_run(small_dataset, tmp_path / "run")
    build_report(small_dataset, [run], tmp_path / "a")
    build_report(small_dataset, [run], tmp_path / "b")
    for name in ("data.js", "index.html"):
        assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes()


def test_report_with_mock_run(small_dataset, tmp_path):
    run_img = make_fake_mock_run(small_dataset, tmp_path / "run_img")
    run_txt = make_fake_mock_run(small_dataset, tmp_path / "run_txt", condition="text_only")
    evidence = tmp_path / "evidence"
    evidence.mkdir()
    (evidence / "fault_matrix.json").write_text(json.dumps([{"fault": "drop_arrow", "caught": True}]))
    (evidence / "pytest.log").write_text("42 passed\n")
    out = tmp_path / "report"
    data = build_report(small_dataset, [run_img, run_txt], out, evidence_dir=evidence)
    _check_common(out, data)
    assert data["any_mock"] is True
    assert len(data["series"]) == 2
    for s in data["series"]:
        assert s["mock"] is True
        sm = s["summary"]
        assert sm["overall"]["n"] == len(s["results"]) > 0
        assert 0 <= sm["overall"]["lo"] <= sm["overall"]["acc"] <= sm["overall"]["hi"] <= 1
        assert set(sm["by_family"]) <= {
            "count",
            "flow",
            "reach_set",
            "route_gates",
            "bottleneck",
            "isolation",
        }
        # trap tasks were answered with a misreading answer, so some wrong answers must be attributed
        assert sm["wrong_explained"] > 0
        for r in s["results"].values():
            if r.get("mis"):
                assert r["c"] is False
    assert {e["name"] for e in data["evidence"]} == {"fault_matrix.json", "pytest.log"}
    html = (out / "index.html").read_text()
    assert "infrastructure test, not model performance" in html and "badge-mock" in html


def test_misread_attribution_exact(small_dataset, tmp_path):
    run = make_fake_mock_run(small_dataset, tmp_path / "run")
    data = build_report(small_dataset, [run], tmp_path / "report")
    tasks = {t["task_id"]: t for t in _tasks(small_dataset)}
    res = data["series"][0]["results"]
    for tid, r in res.items():
        t = tasks[tid]
        trap_ops = [op for op in OPS if op in t["traps"]]
        if (
            r.get("c") is False
            and r.get("s") == "ok"
            and trap_ops
            and r.get("p") == t["misread_answers"][trap_ops[0]]
        ):
            assert trap_ops[0] in r["mis"]


def test_report_pairs_and_diff_overlay(small_dataset, tmp_path):
    """The small dataset has counterfactual pairs enabled; each gets a diff overlay and a pair outcome."""
    run = make_fake_mock_run(small_dataset, tmp_path / "run")
    out = tmp_path / "report"
    data = build_report(small_dataset, [run], out)
    _check_common(out, data)
    pair_ids = {t["pair"]["pair_id"] for t in _tasks(small_dataset) if t["pair"]}
    assert data["pairs"] and {p["pair_id"] for p in data["pairs"]} == pair_ids
    tasks = {t["id"]: t for t in data["tasks"]}
    for p in data["pairs"]:
        assert tasks[p["base"]]["pair"]["role"] == "base" and tasks[p["variant"]]["pair"]["role"] == "variant"
        assert p["description"]
        assert (out / p["diff_img"]).is_file() and p["changed_px"] > 0
    assert sum(data["series"][0]["summary"]["pair_outcomes"].values()) == len(data["pairs"])


def test_refuses_public_output(small_dataset):
    with pytest.raises(ValueError):
        build_report(small_dataset, [], small_dataset / "public" / "report")


def test_cli_build(small_dataset, tmp_path):
    from typer.testing import CliRunner

    from visuforge.report.cli import app

    run = make_fake_mock_run(small_dataset, tmp_path / "run")
    out = tmp_path / "r"
    res = CliRunner().invoke(
        app, ["build", "--dataset", str(small_dataset), "--run", str(run), "--out", str(out)]
    )
    assert res.exit_code == 0, res.output
    assert (out / "index.html").is_file() and "1 mock" in res.output


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_app_js_syntax(tmp_path):
    from visuforge.report.builder import STATIC

    res = subprocess.run(["node", "--check", str(STATIC / "app.js")], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr


def test_report_embeds_hypotheses_verbatim(small_dataset, tmp_path):
    # FAKE hypotheses output (mock: true), shaped like `visuforge eval hypotheses`; numbers are meaningless.
    hyp = {
        "mock": True,
        "alpha": 0.05,
        "decision_rule": "fixture",
        "hypotheses": {
            "H3": {"role": "confirmatory", "estimate": 0.1, "p": 0.2, "p_holm": 0.4, "supported": False}
        },
    }
    f = tmp_path / "hyp_fixture.json"
    f.write_text(json.dumps(hyp))
    data = build_report(small_dataset, [], tmp_path / "report", hypotheses_files=[f])
    assert data["hypotheses"] == [{"name": "hyp_fixture", "mock": True, "content": hyp}]
    assert data["any_mock"] is True  # a mock hypotheses file alone raises the mock banner
    bad = tmp_path / "not_hyp.json"
    bad.write_text("{}")
    with pytest.raises(ValueError):
        build_report(small_dataset, [], tmp_path / "report2", hypotheses_files=[bad])


def test_step_runs_of_one_model_merge_into_one_series(small_dataset, tmp_path):
    # FAKE mock fixtures: one model's tasks split over two run directories, as scripts/run_plan.sh produces
    a = make_fake_mock_run(small_dataset, tmp_path / "step1")
    b = make_fake_mock_run(small_dataset, tmp_path / "step2")
    rows = (a / "scored.jsonl").read_text().splitlines()
    half = len(rows) // 2
    (a / "scored.jsonl").write_text("\n".join(rows[:half]) + "\n")
    (b / "scored.jsonl").write_text("\n".join(rows[half:]) + "\n")
    data = build_report(small_dataset, [a, b], tmp_path / "report")
    assert len(data["series"]) == 1
    assert len(data["series"][0]["results"]) == len(rows)
    assert data["series"][0]["metrics"] is None  # run-level metrics are not reused for a merged series


def test_report_inspector_geometry(small_dataset, tmp_path):
    """Overlay geometry for the diagram inspector matches the private scene files and the PNG canvas."""
    from PIL import Image

    out = tmp_path / "report"
    data = build_report(small_dataset, [], out)
    scenes = data["scenes"]
    assert set(scenes) == {t["scene"] for t in data["tasks"]}
    for t in data["tasks"]:
        geo = scenes[t["scene"]]
        w, h = geo["c"]
        assert Image.open(out / t["img"]).size == (w, h)
        raw = json.loads((small_dataset / "private/scenes" / f"{t['scene']}.json").read_text())
        assert [n[0] for n in geo["n"]] == [n["id"] for n in raw["nodes"]]
        assert [p[0] for p in geo["p"]] == [p["id"] for p in raw["pipes"]]
        assert len(geo["x"]) == len(raw["crossings"])
        for n in geo["n"]:
            assert 0 <= n[4] <= w and 0 <= n[5] <= h
        labels = {n[2] for n in geo["n"] if n[2]}
        # every entity a question names can be located on its own diagram
        assert set(t["spec"].values()) <= labels, (t["id"], t["spec"])
    # pair mutation targets resolve to an element of the base scene
    by_id = {t["id"]: t for t in data["tasks"]}
    for p in data["pairs"]:
        if p["mutation"] in {"toggle_gate", "reverse_pipe", "remove_pipe"}:
            geo = scenes[by_id[p["base"]]["scene"]]
            ids = {n[0] for n in geo["n"]} | {q[0] for q in geo["p"]}
            assert p["mutation_target"] in ids
