"""Pre-registered hypothesis code (evaluate/hypotheses.py): statistics checked against hand-computed values."""

from __future__ import annotations

import pytest

from visuforge.evaluate.hypotheses import confirmatory, fisher_exact_two_sided, h2, h3, h4, holm


def test_fisher_matches_known_values():
    assert fisher_exact_two_sided(3, 1, 1, 3) == pytest.approx(0.4857142857)  # lady tasting tea
    assert fisher_exact_two_sided(8, 2, 1, 5) == pytest.approx(0.0349650350)
    assert fisher_exact_two_sided(0, 0, 0, 5) == 1.0


def test_holm_adjustment():
    adj = holm({"a": 0.01, "b": 0.04, "c": 0.03})
    assert adj == pytest.approx({"a": 0.03, "c": 0.06, "b": 0.06})


def _row(tid, fam, level, correct, scene, status="ok", **kw):
    return {"task_id": tid, "family": fam, "level": level, "correct": correct, "status": status,
            "scene_id": scene, "pair": None, "match": None, "parsed": None, **kw}  # fmt: skip


def test_h2_family_standardised_and_eligibility():
    rows = []
    for i in range(60):  # flow: low 100% correct, high 50%
        rows.append(_row(f"fl{i}", "flow", 1, True, f"s{i}"))
        rows.append(_row(f"fh{i}", "flow", 5, i % 2 == 0, f"t{i}"))
    for i in range(50):  # count: no level effect
        rows.append(_row(f"cl{i}", "count", 2, i % 2 == 0, f"u{i}"))
        rows.append(_row(f"ch{i}", "count", 4, i % 2 == 0, f"v{i}"))
    r = h2(rows, n_boot=500)
    # weights 120/220 and 100/220
    assert r["estimate"] == pytest.approx(120 / 220 * 0.5 + 100 / 220 * 0.0)
    assert r["eligible"] and r["ci95"][0] > 0 and r["p"] < 0.05
    assert r["families_dropped"] == ["isolation", "reach_set", "route_gates"]
    assert not h2(rows[:100], n_boot=50)["eligible"]


def test_h3_and_h4_and_holm_wiring():
    rows = []
    for g in range(37):
        m = {"group_id": f"g{g}", "operator": "ignore_state"}
        rows.append(_row(f"t{g}", "flow", 2, g >= 30, f"s{g}", match={**m, "role": "trap"}))
        rows.append(_row(f"c{g}", "flow", 2, True, f"s{g}", match={**m, "role": "control"}))
    for p in range(60):  # sensitivity: half identical answers
        pr = {"pair_id": f"p{p}", "kind": "sensitivity"}
        rows.append(_row(f"pb{p}", "flow", 3, True, f"a{p}", pair={**pr, "role": "base"}, parsed="yes"))
        rows.append(_row(f"pv{p}", "flow", 3, False, f"b{p}", pair={**pr, "role": "variant"},
                         parsed="yes" if p % 2 else "no"))  # fmt: skip
    for p in range(30):  # invariance: all identical
        pr = {"pair_id": f"q{p}", "kind": "invariance"}
        rows.append(_row(f"qb{p}", "reach_set", 3, True, f"c{p}", pair={**pr, "role": "base"}, parsed=["A"]))
        rows.append(
            _row(f"qv{p}", "reach_set", 3, True, f"d{p}", pair={**pr, "role": "variant"}, parsed=["A"])
        )
    r3 = h3(rows)
    assert r3["eligible"] and r3["detail"]["b"] == 30 and r3["detail"]["c"] == 0
    r4 = h4(rows)
    assert r4["I_sens"] == 0.5 and r4["I_inv"] == 1.0 and r4["estimate"] == 0.5 and r4["eligible"]
    out = confirmatory(rows)
    assert out["hypotheses"]["H1"]["tested"] is False
    assert out["holm_family"] == ["H3", "H4"]  # H2 ineligible (no low/high band rows)
    assert out["hypotheses"]["H3"]["supported"] and out["hypotheses"]["H4"]["supported"]
    assert out["hypotheses"]["H2"]["role"].startswith("exploratory")


def test_h3_ineligible_when_groups_missing():
    rows = []
    for g in range(37):
        m = {"group_id": f"g{g}", "operator": "x"}
        st = "missing" if g < 5 else "ok"
        rows.append(_row(f"t{g}", "flow", 2, False, f"s{g}", status=st, match={**m, "role": "trap"}))
        rows.append(_row(f"c{g}", "flow", 2, True, f"s{g}", match={**m, "role": "control"}))
    assert not h3(rows)["eligible"]  # 32 < 33 complete terminal groups


def test_merge_runs_unions_and_rejects_conflicts():
    from visuforge.evaluate.hypotheses import merge_runs

    a = [_row("t1", "flow", 1, True, "s", parsed=True), _row("t2", "flow", 1, False, "s", status="missing")]
    b = [_row("t2", "flow", 1, True, "s", parsed=True), _row("t1", "flow", 1, True, "s", parsed=True)]
    merged = merge_runs([a, b])
    assert [r["task_id"] for r in merged] == ["t1", "t2"] and merged[1]["status"] == "ok"
    with pytest.raises(ValueError):
        merge_runs([a, [_row("t1", "flow", 1, False, "s", parsed=False)]])
