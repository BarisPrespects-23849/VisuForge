"""Matched trap-control explorer data, provenance fields and evidence handling in the static report.

The evaluation runs here are FAKE, test-only fixtures (``mock: true``); their numbers mean nothing.
"""

from __future__ import annotations

import copy
import json
import math
from pathlib import Path

import pytest

from visuforge.dataset import build_dataset
from visuforge.metrics import matched_trap_metrics
from visuforge.metrics import mcnemar_exact as metrics_mcnemar
from visuforge.report import build_report
from visuforge.report.builder import matched_summary
from visuforge.report.stats import mcnemar_exact

MATCHED_CFG = {
    "dataset": {"name": "test-matched", "split": "dev", "master_seed": 11},
    "levels": [{"level": 2, "scenes": 3}, {"level": 3, "scenes": 3}, {"level": 4, "scenes": 2}],
    "tasks": {
        "families": ["count", "flow", "reach_set", "route_gates", "bottleneck", "isolation"],
        "per_scene": 4,
        "matched_slot": True,
    },
}
OPS = ("crossing_as_junction", "ignore_direction", "ignore_state")


def _tasks(ds: Path) -> list[dict]:
    return [json.loads(x) for x in (ds / "private/tasks.jsonl").read_text().splitlines() if x.strip()]


def make_fake_mock_run(ds: Path, out: Path) -> Path:
    """Clearly labelled FAKE mock run: every 3rd task right, trap tasks answered with their misreading."""
    out.mkdir(parents=True)
    manifest = {
        "run_id": "test-fixture-mock",
        "provider": "mock",
        "model": "mock-fixture",
        "condition": "image",
    }
    (out / "run_manifest.json").write_text(json.dumps(manifest | {"mock": True}))
    lines = []
    for i, t in enumerate(_tasks(ds)):
        op = next((o for o in OPS if o in t["traps"]), None)
        parsed = t["reference"] if i % 3 == 0 or op is None else t["misread_answers"][op]
        correct = i % 3 == 0 or op is None and i % 2 == 0
        lines.append(
            {
                "task_id": t["task_id"],
                "status": "ok",
                "parsed": parsed if correct or op is not None else "XV-000",
                "correct": correct,
                "mock": True,
            }
        )
    (out / "scored.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lines))
    return out


@pytest.fixture(scope="module")
def matched_dataset(tmp_path_factory) -> Path:
    cfg = copy.deepcopy(MATCHED_CFG)
    out = tmp_path_factory.mktemp("ds") / "matched"
    build_dataset(cfg, out)
    return out


def _scored_rows(ds: Path, run: Path) -> list[dict]:
    tasks = {t["task_id"]: t for t in _tasks(ds)}
    rows = []
    for line in (run / "scored.jsonl").read_text().splitlines():
        r = json.loads(line)
        r["match"] = tasks[r["task_id"]].get("match")
        rows.append(r)
    return rows


@pytest.mark.parametrize("b,c", [(0, 0), (0, 5), (3, 3), (7, 1), (12, 30), (1, 0)])
def test_mcnemar_matches_metrics(b, c):
    assert mcnemar_exact(b, c) == pytest.approx(metrics_mcnemar(b, c), abs=1e-12)
    assert 0 <= mcnemar_exact(b, c) <= 1


def test_mcnemar_known_value():
    # b=0, c=6: 2 * 0.5**6
    assert math.isclose(mcnemar_exact(0, 6), 2 / 64)
    with pytest.raises(ValueError):
        mcnemar_exact(-1, 2)


def test_matched_groups_exported(matched_dataset, tmp_path):
    data = build_report(matched_dataset, [], tmp_path / "r")
    groups = data["matched"]
    assert groups, "matched_slot dataset should produce matched groups"
    tasks = {t["id"]: t for t in data["tasks"]}
    manifest = json.loads((matched_dataset / "manifest.json").read_text())
    assert data["dataset"]["counts"]["matched_groups"] == manifest["counts"]["matched_groups"]
    assert data["dataset"]["computed"]["matched_groups"] == manifest["counts"]["matched_groups"]
    for g in groups:
        t, c = tasks[g["trap"]], tasks[g["control"]]
        assert t["match"] == {"group_id": g["group_id"], "operator": g["operator"], "role": "trap"}
        assert c["match"]["role"] == "control" and c["match"]["group_id"] == g["group_id"]
        assert g["same_scene"] and t["scene"] == c["scene"] == g["scene"] and t["img"] == c["img"]
        assert g["operator"] in t["traps"] and g["operator"] not in c["traps"]
        # the misreading flips the trap's answer and leaves the control's unchanged
        assert t["mis"][g["operator"]] != t["ref"]
        assert c["mis"].get(g["operator"], c["ref"]) == c["ref"]
    assert [(g["operator"], g["group_id"]) for g in groups] == sorted(
        (g["operator"], g["group_id"]) for g in groups
    )
    # no runs: no per-series matched stats, and nothing fabricated
    assert data["series"] == []


def test_matched_summary_agrees_with_metrics(matched_dataset, tmp_path):
    run = make_fake_mock_run(matched_dataset, tmp_path / "run")
    rows = _scored_rows(matched_dataset, run)
    (run / "metrics.json").write_text(json.dumps({"mock": True, "matched_traps": matched_trap_metrics(rows)}))
    data = build_report(matched_dataset, [run], tmp_path / "r")
    sr = data["series"][0]
    assert sr["mock"] is True
    computed = sr["summary"]["matched"]
    harness = sr["matched_metrics"]
    assert harness == json.loads(json.dumps(matched_trap_metrics(rows)))
    assert set(computed) == set(harness)
    for op, h in harness.items():
        c = computed[op]
        for k in ("n", "trap_ok", "ctrl_ok", "b", "c", "incomplete"):
            assert c[k] == h[k], (op, k)
        if h["n"]:
            assert c["p"] == pytest.approx(h["mcnemar_exact_p"], abs=1e-6)
            assert c["trap"]["acc"] == pytest.approx(h["trap_accuracy"], abs=1e-4)
            assert c["control"]["acc"] == pytest.approx(h["control_accuracy"], abs=1e-4)


def test_matched_summary_incomplete_groups():
    groups = [
        {"group_id": "g1", "operator": "ignore_state", "trap": "a", "control": "b"},
        {"group_id": "g2", "operator": "ignore_state", "trap": "c", "control": "d"},
        {"group_id": "g3", "operator": "ignore_direction", "trap": "e", "control": "f"},
    ]
    res = {"a": {"c": False}, "b": {"c": True}, "c": {"c": True}}
    out = matched_summary(res, groups)
    st = out["ignore_state"]
    assert (st["n"], st["b"], st["c"], st["incomplete"]) == (1, 1, 0, 1)
    assert st["trap"]["acc"] == 0.0 and st["control"]["acc"] == 1.0 and st["diff"] == 1.0
    assert out["ignore_direction"]["n"] == 0 and out["ignore_direction"]["p"] is None


def test_metrics_matched_survives_truncation(matched_dataset, tmp_path):
    run = make_fake_mock_run(matched_dataset, tmp_path / "run")
    rows = _scored_rows(matched_dataset, run)
    big = {"mock": True, "matched_traps": matched_trap_metrics(rows), "blob": {"x": "y" * 400_000}}
    (run / "metrics.json").write_text(json.dumps(big))
    data = build_report(matched_dataset, [run], tmp_path / "r")
    sr = data["series"][0]
    assert sr["metrics"].get("_note") == "truncated"
    assert sr["matched_metrics"] == json.loads(json.dumps(big["matched_traps"]))


def test_validation_summary_and_withheld_evidence(small_dataset, tmp_path):
    ev = tmp_path / "evidence"
    (ev / "AUDITOR_DO_NOT_OPEN").mkdir(parents=True)
    (ev / "AUDITOR_DO_NOT_OPEN" / "key.csv").write_text("item,answer\n1,SECRET-ANSWER\n")
    (ev / "validation_summary.json").write_text(
        json.dumps({"ok": True, "n_issues": 0, "checks_run": {"schema": 3}})
    )
    data = build_report(small_dataset, [], tmp_path / "r", evidence_dir=ev)
    vs = data["dataset"]["validation"]["summary"]
    assert vs == {
        "source": "validation_summary.json",
        "content": {"ok": True, "n_issues": 0, "checks_run": {"schema": 3}},
    }
    withheld = [e for e in data["evidence"] if e["name"].startswith("AUDITOR_DO_NOT_OPEN/")]
    assert withheld and withheld[0]["kind"] == "withheld" and "content" not in withheld[0]
    assert "SECRET-ANSWER" not in (tmp_path / "r" / "data.js").read_text()


def test_matched_report_deterministic(matched_dataset, tmp_path):
    run = make_fake_mock_run(matched_dataset, tmp_path / "run")
    rows = _scored_rows(matched_dataset, run)
    (run / "metrics.json").write_text(json.dumps({"mock": True, "matched_traps": matched_trap_metrics(rows)}))
    build_report(matched_dataset, [run], tmp_path / "a")
    build_report(matched_dataset, [run], tmp_path / "b")
    for name in ("data.js", "index.html"):
        assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes()
