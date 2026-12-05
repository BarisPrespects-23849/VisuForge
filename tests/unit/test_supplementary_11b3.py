"""Exploratory/supplementary analyses of methodology 11b.3 (scripts/supplementary_analysis.py).

Synthetic rows plus MOCK runs only (outputs/runs/mockrehearsal); never a real model run.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

import supplementary_analysis as sa  # noqa: E402

from visuforge.evaluate.hypotheses import merge_runs  # noqa: E402
from visuforge.evaluate.scoring import load_scored  # noqa: E402
from visuforge.metrics import mcnemar_exact  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
BENCH = ROOT / "outputs" / "benchmark"
MOCK = ROOT / "outputs" / "runs" / "mockrehearsal"


def _m(gid, op, role, correct, status="ok"):
    return {
        "task_id": f"{gid}-{role}",
        "scene_id": gid,
        "status": status,
        "correct": correct,
        "match": {"group_id": gid, "operator": op, "role": role},
        "mock": True,
    }


def test_h3_non_ignore_direction_drops_idir_and_uses_frozen_p():
    rows = []
    # 3 idir groups with trap wrong / control right, 4 ignore_state groups (3 b, 1 c), 1 crossing group concordant
    for i in range(3):
        rows += [
            _m(f"d{i}", "ignore_direction", "trap", False),
            _m(f"d{i}", "ignore_direction", "control", True),
        ]
    for i, (t, c) in enumerate([(False, True), (False, True), (False, True), (True, False)]):
        rows += [_m(f"s{i}", "ignore_state", "trap", t), _m(f"s{i}", "ignore_state", "control", c)]
    rows += [
        _m("x0", "crossing_as_junction", "trap", True),
        _m("x0", "crossing_as_junction", "control", True),
    ]
    out = sa.h3_non_ignore_direction(rows)
    pooled = out["pooled_without_ignore_direction"]
    assert pooled["n_groups"] == 5
    assert (pooled["b_control_right_trap_wrong"], pooled["c_trap_right_control_wrong"]) == (3, 1)
    assert pooled["mcnemar_exact_p_raw"] == mcnemar_exact(3, 1)
    assert pooled["delta3"] == pytest.approx(2 / 5)
    lo, hi = pooled["delta3_ci95_newcombe_paired"]
    assert lo < 0.4 < hi
    assert out["per_operator"]["ignore_direction"]["b_control_right_trap_wrong"] == 3
    assert "EXPLORATORY" in out["role"] and "no verdict" in out["role"]


def test_plant_bootstrap_clusters_pairs_and_is_deterministic(tmp_path):
    scenes = tmp_path / "private" / "scenes"
    scenes.mkdir(parents=True)
    for sid, seed in [("a", 1), ("b", 2), ("b2", 2), ("c", 3)]:  # b2 = counterfactual variant of b
        (scenes / f"{sid}.json").write_text(json.dumps({"seed": seed}))
    rows = [
        {"task_id": f"t{i}", "scene_id": s, "level": 1, "family": "flow", "correct": c, "status": "ok"}
        for i, (s, c) in enumerate([("a", True), ("a", False), ("b", True), ("b2", True), ("c", False)])
    ]
    r1 = sa.plant_cluster_bootstrap(rows, tmp_path, n_boot=500)
    r2 = sa.plant_cluster_bootstrap(rows, tmp_path, n_boot=500)
    assert r1 == r2
    assert r1["n_plants_total"] == 3 and r1["n_tasks_total"] == 5
    allr = r1["strata"]["all"]
    assert allr["accuracy"] == pytest.approx(0.6)
    lo, hi = allr["ci95_plant_bootstrap"]
    assert 0 <= lo <= 0.6 <= hi <= 1
    assert "EXPLORATORY" in r1["role"]


def _pair(pid, kind, fam, refb, refv, pb, pv):
    at = "bool" if fam == "flow" else "label_set"
    out = []
    for role, ref, parsed in (("base", refb, pb), ("variant", refv, pv)):
        out.append(
            {
                "task_id": f"{pid}-{role}",
                "scene_id": f"{pid}-{role}",
                "status": "ok",
                "parsed": parsed,
                "reference": ref,
                "correct": parsed == ref,
                "family": fam,
                "answer_type": at,
                "pair": {"pair_id": pid, "role": role, "kind": kind, "mutation": "m"},
                "mock": True,
            }
        )
    return out


def test_h4_reference_all_correct_gives_delta_one():
    rows = []
    for i in range(4):
        rows += _pair(f"s{i}", "sensitivity", "flow", True, False, True, False)
        rows += _pair(f"r{i}", "sensitivity", "reach_set", ["TK-1"], [], ["TK-1"], [])
        rows += _pair(f"i{i}", "invariance", "flow", True, True, True, True)
    out = sa.h4_no_pair_specific_reference(rows, reps=50)
    assert out["computed"] and out["observed_delta4_frozen"] == 1.0
    for v in out["simulated_reference"].values():
        assert v["mean_delta4_null"] == pytest.approx(
            1.0
        )  # p = 1: invariance always identical, sensitivity never


def test_h4_reference_yes_no_independence_expectation():
    # member accuracy p = 0.75 in both kinds (bases half right, variants all right). Yes/no independence model
    # (audit M1): I_inv = p^2 + (1-p)^2 = 0.625, I_sens = 2p(1-p) = 0.375, so the null Delta4 is 0.25
    rows = []
    for i in range(40):
        good = i % 2 == 0
        rows += _pair(f"s{i}", "sensitivity", "flow", True, False, good, False)
        rows += _pair(f"i{i}", "invariance", "flow", True, True, good, True)
    out = sa.h4_no_pair_specific_reference(rows, reps=4000)
    assert out["member_accuracy_by_kind_family"] == {"invariance/flow": 0.75, "sensitivity/flow": 0.75}
    assert out["simulated_reference"]["q=0"]["mean_delta4_null"] == pytest.approx(0.25, abs=0.01)


@pytest.mark.skipif(
    not (MOCK / "img_levels" / "scored.jsonl").exists(), reason="mock rehearsal run not present"
)
def test_exploratory_section_on_mock_run():
    img = merge_runs(
        [load_scored(MOCK / d) for d in ("img_tierA_matched", "img_tierA_pairs", "img_textB", "img_levels")]
    )
    assert all(r.get("mock") for r in img)  # MOCK provider rows only
    ex = sa.exploratory_11b3(img, BENCH)
    assert ex["mock"] is True and ex["label"].startswith("EXPLORATORY/SUPPLEMENTARY")
    assert ex["H3_non_ignore_direction"]["pooled_without_ignore_direction"]["n_groups"] == 26
    cnt = ex["count_ref_plus_one"]["total"]
    assert cnt["wrong_eq_ref_plus_1"] <= cnt["wrong_ok_parsed"] <= cnt["wrong"] <= cnt["n"]
    pb = ex["plant_cluster_bootstrap"]
    assert pb["n_plants_total"] == 150
    assert ex["H4_no_pair_specific_reference"]["computed"]
    assert ex == sa.exploratory_11b3(img, BENCH)  # deterministic
