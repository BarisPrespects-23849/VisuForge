from __future__ import annotations

import math

import pytest

from visuforge.metrics import (
    bootstrap_ci,
    compare_runs,
    compute_metrics,
    mcnemar_exact,
    pair_metrics,
    wilson_ci,
)


def test_wilson_hand_computed():
    # 8/10: p=0.8, z^2=3.841459; centre=(0.8+0.192073)/1.384146=0.716740; half=1.96*sqrt(0.0256037)/1.384146
    lo, hi = wilson_ci(8, 10)
    assert lo == pytest.approx(0.490162, abs=1e-5)
    assert hi == pytest.approx(0.943318, abs=1e-5)
    lo, hi = wilson_ci(0, 10)
    assert lo == 0.0 and hi == pytest.approx(0.277533, abs=1e-5)
    assert wilson_ci(0, 0) is None


def test_mcnemar_exact_hand_computed():
    assert mcnemar_exact(0, 0) == 1.0
    assert mcnemar_exact(0, 5) == pytest.approx(2 / 32)
    assert mcnemar_exact(1, 9) == pytest.approx(2 * 11 / 1024)
    assert mcnemar_exact(9, 1) == mcnemar_exact(1, 9)
    assert mcnemar_exact(5, 5) == 1.0  # capped
    assert mcnemar_exact(2, 3) == pytest.approx(min(1.0, 2 * (1 + 5 + 10) / 32))


def test_bootstrap_ci_deterministic_and_clustered():
    vals = [1, 1, 0, 0, 1, 0]
    cl = ["a", "a", "b", "b", "c", "c"]
    ci1 = bootstrap_ci(vals, cl, seed=3)
    assert ci1 == bootstrap_ci(vals, cl, seed=3)
    assert 0.0 <= ci1[0] <= 0.5 <= ci1[1] <= 1.0
    # identical clusters -> degenerate interval
    assert bootstrap_ci([1, 1, 1], ["x", "y", "z"]) == [1.0, 1.0]


def _row(
    tid,
    correct,
    status="ok",
    family="flow",
    atype="bool",
    ref=True,
    traps=(),
    pair=None,
    parsed=None,
    scene="s",
):
    return {
        "task_id": tid,
        "correct": correct,
        "status": status,
        "family": family,
        "answer_type": atype,
        "reference": ref,
        "traps": list(traps),
        "pair": pair,
        "parsed": parsed if parsed is not None else (ref if correct else None),
        "level": 1,
        "scene_id": scene,
        "hallucinated_labels": None,
        "jaccard": None,
        "latency_s": 1.0,
        "mock": False,
    }


def test_strict_vs_conditional_and_baselines():
    rows = [
        _row("a", True),
        _row("b", False, ref=False, parsed=True),
        _row("c", False, status="invalid", ref=False),
        _row("d", False, status="timeout"),
        _row("e", True, traps=["ignore_state"]),
    ]
    m = compute_metrics(rows)
    o = m["overall"]
    assert o["n"] == 5 and o["correct"] == 2
    assert o["strict_accuracy"] == pytest.approx(2 / 5)
    assert o["n_ok"] == 3 and o["conditional_accuracy"] == pytest.approx(2 / 3)
    assert o["status_counts"]["timeout"] == 1 and o["status_counts"]["invalid"] == 1
    cb = m["chance_baselines"]["flow"]
    assert cb["uniform_bool"] == 0.5 and cb["majority_baseline"] == pytest.approx(3 / 5)
    t = m["traps"]["by_family"]["flow"]
    assert t["trap"]["n"] == 1 and t["control"]["n"] == 4
    assert "definitions" in m and "strict_accuracy" in m["definitions"]
    assert m["mock"] is False and "warning" not in m


def test_pair_metrics():
    def p(pid, role, kind):
        return {"pair_id": pid, "role": role, "kind": kind, "mutation": "m"}

    rows = [
        _row("1", True, pair=p("s1", "base", "sensitivity")),
        _row("2", True, pair=p("s1", "variant", "sensitivity"), ref=False),
        _row("3", True, pair=p("s2", "base", "sensitivity")),
        _row("4", False, pair=p("s2", "variant", "sensitivity")),
        _row("5", True, pair=p("i1", "base", "invariance")),
        _row("6", True, pair=p("i1", "variant", "invariance")),
        _row("7", False, pair=p("i2", "base", "invariance"), parsed=False),
        _row("8", False, pair=p("i2", "variant", "invariance"), parsed=False),
        _row("9", True, pair=p("orphan", "base", "invariance")),
    ]
    pm = pair_metrics(rows)
    assert pm["sensitivity"]["n_pairs"] == 2 and pm["sensitivity"]["both_correct_rate"] == 0.5
    assert pm["sensitivity"]["chance_both_correct"] == 0.25
    assert pm["invariance"]["n_pairs"] == 2
    assert pm["invariance"]["consistency"] == 1.0  # both pairs answered identically
    assert pm["invariance"]["both_correct_rate"] == 0.5


def test_compare_runs_paired():
    a = [_row(str(i), True, scene=f"s{i % 3}") for i in range(10)]
    b = [_row(str(i), i == 0, scene=f"s{i % 3}") for i in range(10)] + [_row("extra", True)]
    c = compare_runs(a, b)
    assert c["n_shared"] == 10 and c["only_in_b"] == 1
    assert c["a_correct_b_wrong"] == 9 and c["a_wrong_b_correct"] == 0
    assert c["accuracy_diff"] == pytest.approx(0.9)
    assert c["mcnemar_exact_p"] == pytest.approx(2 / 2**9)
    assert math.isclose(c["acc_a"], 1.0)


def test_matched_trap_metrics_mcnemar():
    from visuforge.metrics import matched_trap_metrics

    rows = []
    # 5 groups for one operator: (trap_ok, ctrl_ok) = (F,T) x3, (T,T) x1, (T,F) x1, plus one incomplete group
    outcomes = [(False, True)] * 3 + [(True, True), (True, False)]
    for i, (t_ok, c_ok) in enumerate(outcomes):
        for role, ok in (("trap", t_ok), ("control", c_ok)):
            rows.append(
                {"correct": ok, "match": {"group_id": f"g{i}", "operator": "ignore_state", "role": role}}
            )
    rows.append({"correct": True, "match": {"group_id": "gx", "operator": "ignore_state", "role": "trap"}})
    res = matched_trap_metrics(rows)
    assert res["_pooled"]["n"] == 5 and res["_pooled"]["b"] == 3
    m = res["ignore_state"]
    assert (m["n"], m["b"], m["c"], m["incomplete"]) == (5, 3, 1, 1)
    assert m["trap_accuracy"] == 2 / 5 and m["control_accuracy"] == 4 / 5
    # exact McNemar, b=3 c=1: p = min(1, 2 * P[X<=1 | n=4, 0.5]) = 2 * 5/16
    assert abs(m["mcnemar_exact_p"] - 0.625) < 1e-12
