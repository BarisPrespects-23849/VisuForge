"""Tiered report sections: Directional Shortcut Challenge (supplementary), shortcut baselines (exploratory) and the
methodology snapshot. Every run used here is a FAKE, test-only fixture labelled ``mock: true``; its numbers mean nothing.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from visuforge.dataset import build_dataset, load_config
from visuforge.report import build_report, load_data_js
from visuforge.report.extras import CHALLENGE_PENDING, GATED, GRAPH_FAMILIES, methodology_section

ROOT = Path(__file__).resolve().parents[2]
CFG = ROOT / "configs" / "challenge_direction.toml"
BASELINES = ROOT / "evidence" / "shortcut_baselines_benchmark.json"


@pytest.fixture(scope="module")
def challenge(tmp_path_factory):
    out = tmp_path_factory.mktemp("challenge") / "ch"
    build_dataset(load_config(CFG), out)
    spec = importlib.util.spec_from_file_location("challenge_gate", ROOT / "scripts" / "challenge_gate.py")
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)  # type: ignore[union-attr]
    gate_json = out.parent / "gate.json"
    gate_json.write_text(json.dumps(gate.run(out), sort_keys=True, default=str))
    return out, gate_json


def _fake_mock_challenge_run(ds: Path, out: Path) -> Path:
    """FAKE fixture: every 3rd task right, the rest wrong; labelled mock."""
    out.mkdir(parents=True)
    tasks = sorted(
        (json.loads(x) for x in (ds / "private/tasks.jsonl").read_text().splitlines() if x.strip()),
        key=lambda t: t["task_id"],
    )
    (out / "run_manifest.json").write_text(
        json.dumps({"run_id": "fixture-mock-ch", "provider": "mock", "model": "mock-fixture", "mock": True})
    )
    rows = []
    for i, t in enumerate(tasks):
        ok = i % 3 == 0
        rows.append(
            {
                "task_id": t["task_id"],
                "provider": "mock",
                "model": "mock-fixture",
                "condition": "image",
                "status": "ok",
                "parsed": t["reference"] if ok else None,
                "correct": ok,
                "mock": True,
            }
        )
    (out / "scored.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    return out


def test_challenge_section_without_runs_is_pending(small_dataset, challenge, tmp_path):
    ch_dir, gate = challenge
    out = tmp_path / "r"
    data = build_report(small_dataset, [], out, challenge_dir=ch_dir, challenge_gate=gate)
    ch = data["challenge"]
    assert data == load_data_js(out / "data.js")
    tasks = [json.loads(x) for x in (ch_dir / "private/tasks.jsonl").read_text().splitlines() if x.strip()]
    assert len(ch["tasks"]) == len(tasks)
    assert ch["series"] == [] and data["any_mock"] is False
    assert ch["pending_text"] == CHALLENGE_PENDING and "2026-12-05" in CHALLENGE_PENDING
    assert ch["n_direction_sensitive"] == sum(t["family"] in GRAPH_FAMILIES for t in tasks)
    # every image is copied under challenge/ and has geometry and its band plan
    assert len(ch["images"]) == len({t["scene_id"] for t in tasks})
    for im in ch["images"]:
        assert (out / im["img"]).is_file() and im["scene"] in ch["scenes"]
        assert len(im["bands"]) == 2 and {b["orient"] for b in im["bands"]} <= {"E", "W", "S", "N"}
    for t in ch["tasks"]:
        assert t["img"].startswith("challenge/") and (out / t["img"]).is_file()
    # three pair types; reverse queries share one image, counterfactual pairs get a diff overlay
    types = {}
    for p in ch["pairs"]:
        types[p["ptype"]] = types.get(p["ptype"], 0) + 1
        by = {t["id"]: t for t in ch["tasks"]}
        if p["ptype"] == "reverse_query":
            assert by[p["base"]]["img"] == by[p["variant"]]["img"] and "diff_img" not in p
            assert by[p["base"]]["ref"] is True and by[p["variant"]]["ref"] is False
        else:
            assert (out / p["diff_img"]).is_file()
    assert set(types) == {"reverse_query", "reverse_pipe", "reorient"}
    # per-type reader counts are derived from the gate and add up to the gate's own totals
    g = ch["gate"]
    assert g["pass"] is True
    for r in g["readers"]:
        total = sum(g["pairs_by_type"][k]["both"][r["id"]] for k in types)
        assert total == g["pairs_both_correct"][r["id"]]["both_correct"]
        assert r["gated"] == (r["id"] in GATED)
    html = (out / "index.html").read_text()
    assert "viewChallenge" in html and "pending_text" in html


def test_challenge_mock_run_is_labelled_and_scored(small_dataset, challenge, tmp_path):
    ch_dir, gate = challenge
    run = _fake_mock_challenge_run(ch_dir, tmp_path / "run")
    data = build_report(
        small_dataset, [], tmp_path / "r", challenge_dir=ch_dir, challenge_gate=gate, challenge_runs=[run]
    )
    assert data["any_mock"] is True and data["series"] == []  # never mixed into the benchmark series
    (sr,) = data["challenge"]["series"]
    assert sr["mock"] is True and sr["id"].startswith("challenge:")
    s1 = sr["s14"]["s1"]
    graph = [t for t in data["challenge"]["tasks"] if t["ds"]]
    assert s1["n"] == len(graph) and s1["answered"] == len(graph) and s1["complete"] is True
    assert s1["k"] == sum(1 for t in graph if sr["results"][t["id"]]["c"] is True)
    for k, v in sr["s14"]["s2"].items():
        pairs = [p for p in data["challenge"]["pairs"] if p["ptype"] == k]
        assert v["n_pairs"] == len(pairs)
        assert v["both"] == sum(
            1 for p in pairs if sr["results"][p["base"]]["c"] and sr["results"][p["variant"]]["c"]
        )


def test_challenge_build_deterministic(small_dataset, challenge, tmp_path):
    ch_dir, gate = challenge
    for name in ("a", "b"):
        build_report(small_dataset, [], tmp_path / name, challenge_dir=ch_dir, challenge_gate=gate)
    assert (tmp_path / "a/data.js").read_bytes() == (tmp_path / "b/data.js").read_bytes()


def test_challenge_guards(small_dataset, challenge, tmp_path):
    ch_dir, _ = challenge
    with pytest.raises(ValueError):
        build_report(small_dataset, [], ch_dir / "public" / "r", challenge_dir=ch_dir)
    with pytest.raises(ValueError):
        build_report(small_dataset, [], tmp_path / "r", challenge_runs=[tmp_path])


def _baseline_fixture(path: Path) -> Path:
    """FAKE, minimal shortcut-baselines JSON (shape of `visuforge shortcuts run`); numbers are meaningless."""
    cell = {"correct": 2, "n": 4, "n_applicable": 4, "accuracy": 0.5, "ci95_wilson": [0.1, 0.9]}
    mgc = {
        "members_correct": 3,
        "members_applicable": 4,
        "both_correct": 1,
        "n_groups": 2,
        "n_groups_applicable": 2,
        "b_control_right_trap_wrong": 1,
        "c_trap_right_control_wrong": 0,
        "mcnemar_exact_p": 1.0,
    }
    path.write_text(
        json.dumps(
            {
                "role": "EXPLORATORY fixture",
                "baselines": ["layout_prior", "majority"],
                "overall": {"layout_prior": cell, "majority": cell},
                "by_trap_tag": {"ignore_direction": {"layout_prior": cell, "majority": cell}},
                "matched_groups": {
                    "n_groups": 2,
                    "incomplete_groups": [],
                    "ignore_direction": {"layout_prior": mgc},
                    "per_group": [{"group_id": "mg_x", "operator": "ignore_direction", "trap_correct": {}}],
                },
                "per_task": {"t_1": {"pred": {}}},
            }
        )
    )
    return path


def test_baselines_section_fixture(small_dataset, tmp_path):
    f = _baseline_fixture(tmp_path / "bl.json")
    data = build_report(small_dataset, [], tmp_path / "r", baselines_file=f)
    bl = data["baselines"]
    assert "per_task" not in json.dumps(bl)
    assert bl["tables"]["overall"]["all tasks"]["layout_prior"]["k"] == 2
    assert bl["tables"]["by_trap_tag"]["ignore_direction"]["majority"]["n"] == 4
    m = bl["matched"]["subsets"]["ignore_direction"]["layout_prior"]
    assert m["members"]["k"] == 3 and m["members"]["n"] == 4 and m["both"] == 1 and m["b"] == 1
    assert bl["matched"]["per_group"][0]["group_id"] == "mg_x"
    bad = tmp_path / "bad.json"
    bad.write_text("{}")
    with pytest.raises(ValueError):
        build_report(small_dataset, [], tmp_path / "r2", baselines_file=bad)


@pytest.mark.skipif(not BASELINES.is_file(), reason="benchmark baselines evidence not present")
def test_baselines_section_matches_evidence(small_dataset, tmp_path):
    raw = json.loads(BASELINES.read_text())
    bl = build_report(small_dataset, [], tmp_path / "r", baselines_file=BASELINES)["baselines"]
    for sub in ("ignore_direction", "not_ignore_direction", "all"):
        for b, d in raw["matched_groups"][sub].items():
            got = bl["matched"]["subsets"][sub][b]
            assert (
                got["members"]["k"] == d["members_correct"] and got["members"]["n"] == d["members_applicable"]
            )
            assert got["both"] == d["both_correct"]
    for tag, cells in raw["by_trap_tag"].items():
        for b, d in cells.items():
            assert bl["tables"]["by_trap_tag"][tag][b]["k"] == d["correct"]
            assert bl["tables"]["by_trap_tag"][tag][b]["n"] == d["n_applicable"]


def test_methodology_sections(tmp_path):
    md = tmp_path / "m.md"
    md.write_text(
        "# T\n\n## 3. Confirmatory\n\nH text\n\n### H1: x\n\nsub\n\n## 4. Exploratory\n\nE\n\n"
        "## 11b. Addendum\n\n### 11b.3 Amendment\n\nA **b** `c`\n\n### 11b.4 Other\n\nno\n\n## 14. Supp\n\nS\n"
    )
    sec = {s["id"]: s for s in methodology_section(md)["sections"]}
    assert set(sec) == {"3", "4", "11b.3", "14"}
    assert "### H1" in sec["3"]["text"] and "Exploratory" not in sec["3"]["text"]
    assert sec["11b.3"]["text"] == "A **b** `c`"
    assert methodology_section(tmp_path / "missing.md") is None


def test_cli_extras_defaults_and_no_extras(small_dataset, tmp_path, monkeypatch):
    from typer.testing import CliRunner

    from visuforge.report.cli import app

    monkeypatch.chdir(tmp_path)  # no outputs/, evidence/ or docs/ here: auto-detection finds nothing
    res = CliRunner().invoke(app, ["build", "--dataset", str(small_dataset), "--out", "r1"])
    assert res.exit_code == 0, res.output
    d = load_data_js(tmp_path / "r1/data.js")
    assert d["challenge"] is None and d["baselines"] is None and d["methodology"] is None
    f = _baseline_fixture(tmp_path / "bl.json")
    res = CliRunner().invoke(
        app, ["build", "--dataset", str(small_dataset), "--out", "r2", "--baselines", str(f)]
    )
    assert res.exit_code == 0 and "exploratory" in res.output
    assert load_data_js(tmp_path / "r2/data.js")["baselines"] is not None
    res = CliRunner().invoke(
        app, ["build", "--dataset", str(small_dataset), "--out", "r3", "--challenge", "does-not-exist"]
    )
    assert res.exit_code != 0
