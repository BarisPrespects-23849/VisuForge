"""Deterministic shortcut baselines (methodology 11b.3 item 3; exploratory)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from visuforge.dataset import TaskRecord
from visuforge.questions import ANSWER_TYPE, Family, QuestionSpec, render_question
from visuforge.scene import Node, NodeType, Pipe, Scene, State
from visuforge.shortcuts import baselines as sb

ROOT = Path(__file__).resolve().parents[2]
BENCH = ROOT / "outputs" / "benchmark"
HAVE_BENCH = (BENCH / "private" / "tasks.jsonl").exists()


def _scene(valve_state: State = State.OPEN) -> Scene:
    # TK-001 (west) <- XV-001 <- TK-002 (east): every arrow points WEST, against the layout prior.
    return Scene(
        scene_id="sc_tiny",
        seed=1,
        layout_seed=1,
        nodes=[
            Node(id="a", type=NodeType.TANK, label="TK-001", pos=(100, 200)),
            Node(id="v", type=NodeType.VALVE, label="XV-001", state=valve_state, pos=(200, 200)),
            Node(id="b", type=NodeType.TANK, label="TK-002", pos=(300, 200)),
        ],
        pipes=[Pipe(id="p1", src="b", dst="v"), Pipe(id="p2", src="v", dst="a")],
    )


def _task(spec: QuestionSpec, reference) -> TaskRecord:
    return TaskRecord(
        task_id="t_x",
        scene_id="sc_tiny",
        split="unit",
        seed=0,
        level=1,
        family=spec.family,
        answer_type=ANSWER_TYPE[spec.family],
        question=render_question(spec),
        spec=spec,
        reference=reference,
        image="images/x.png",
        image_sha256="0",
        difficulty={},
    )


def test_tiny_scene_flow_readers():
    s = _scene()
    east = _task(QuestionSpec(family=Family.FLOW, src="TK-001", dst="TK-002"), False)  # truth: no
    west = _task(QuestionSpec(family=Family.FLOW, src="TK-002", dst="TK-001"), True)  # truth: yes
    assert sb.layout_prior(s, east) is True and sb.layout_prior(s, west) is False
    assert sb.undirected(s, east) is True and sb.undirected(s, west) is True
    assert sb.spatial_proximity(s, east) is True and sb.spatial_proximity(s, west) is False
    closed = _scene(State.CLOSED)
    assert sb.layout_prior(closed, east) is False  # reads the closed valve
    assert sb.ltr_ignore_closed(closed, east) is True  # ignores it
    assert sb.spatial_proximity(closed, east) is False  # closed gate inside the bounding box


def test_tiny_scene_set_route_and_count():
    s = _scene()
    reach = _task(QuestionSpec(family=Family.REACH, src="TK-001"), [])
    assert sb.layout_prior(s, reach) == ["TK-002"]
    assert sb.undirected(s, reach) == ["TK-002"]
    iso = _task(QuestionSpec(family=Family.ISOLATION, src="TK-001", gate="XV-001"), [])
    assert sb.layout_prior(s, iso) == ["TK-002"] and sb.spatial_proximity(s, iso) == ["TK-002"]
    route = _task(QuestionSpec(family=Family.ROUTE, src="TK-001", dst="TK-002"), ["XV-001"])
    assert sb.layout_prior(s, route) == ["XV-001"]
    cnt = _task(QuestionSpec(family=Family.COUNT, target="tanks"), 2)
    for f in (sb.layout_prior, sb.ltr_ignore_closed, sb.undirected, sb.spatial_proximity):
        assert f(s, cnt) is sb.NA
    assert sb.make_legend_inclusive({"sc_tiny": ("tanks",)})(s, cnt) == 3
    assert sb.make_legend_inclusive({"sc_tiny": ("junctions",)})(s, cnt) == 2


def test_question_only_uses_text_only():
    modes = {"tanks": 3, "_pooled": 1}
    q = lambda **k: render_question(QuestionSpec(**k))  # noqa: E731
    assert sb.question_only_answer(q(family=Family.FLOW, src="TK-001", dst="TK-002"), modes) is False
    assert sb.question_only_answer(q(family=Family.REACH, src="TK-001"), modes) == []
    assert sb.question_only_answer(q(family=Family.ISOLATION, src="TK-001", gate="XV-001"), modes) == []
    assert sb.question_only_answer(q(family=Family.ROUTE, src="TK-001", dst="TK-002"), modes) == []
    assert sb.question_only_answer(q(family=Family.COUNT, target="tanks"), modes) == 3
    assert sb.question_only_answer(q(family=Family.COUNT, target="junctions"), modes) == 1  # pooled fallback
    assert sb.question_only_answer(q(family=Family.BOTTLENECK, src="TK-001", dst="TK-002"), modes) is sb.NA


def test_majority_mode_tie_break_is_deterministic():
    # tie -> lexicographically smallest JSON form ('["TK-1"]' < '[]'), whatever the input order
    assert sb._mode([[], ["TK-1"], ["TK-1"], []]) == ["TK-1"] == sb._mode([["TK-1"], [], [], ["TK-1"]])
    assert sb._mode([True, False, True]) is True


def test_legend_caption_parsing():
    svg = (
        '<svg><text x="1">TK-123</text><text>Tank</text><text>Valve: open</text><text>Pump: stopped</text>'
        "<text>Closed/stopped blocks flow</text><text>Junction dot: pipes connected</text></svg>"
    )
    assert sb.legend_count_targets(svg) == ("open_valves", "stopped_pumps", "tanks", "junctions")
    assert sb.legend_count_targets("<svg><text>TK-001</text></svg>") == ()


def test_reads_no_run_outputs():
    src = Path(sb.__file__).read_text()
    assert "outputs/runs" not in src and "responses.jsonl" not in src and "scored.jsonl" not in src


@pytest.fixture(scope="module")
def bench_report():
    if not HAVE_BENCH:
        pytest.skip("outputs/benchmark not present")
    return sb.run_baselines(BENCH)


def test_layout_prior_defeats_ignore_direction_groups(bench_report):
    m = bench_report["matched_groups"]
    idir = m["ignore_direction"]["layout_prior"]
    assert idir["n_groups"] == 11 and m["not_ignore_direction"]["layout_prior"]["n_groups"] == 26
    assert (idir["members_correct"], idir["members_applicable"]) == (22, 22)
    assert idir["b_control_right_trap_wrong"] == idir["c_trap_right_control_wrong"] == 0
    tag = bench_report["by_trap_tag"]["ignore_direction"]["layout_prior"]
    assert (tag["correct"], tag["n_applicable"]) == (44, 62)
    # the undirected reader is Solver A's ignore_direction operator: wrong on every ignore_direction trap member
    assert m["ignore_direction"]["undirected"]["b_control_right_trap_wrong"] == 11


def test_undirected_matches_solver_a_misreading():
    if not HAVE_BENCH:
        pytest.skip("outputs/benchmark not present")
    from visuforge.solvers.primary import solve

    ds = sb.load_dataset(BENCH)
    for t in ds.tasks:
        if t.family == Family.COUNT:
            continue
        m = solve(ds.scenes[t.scene_id], t.spec, "ignore_direction")
        if t.answer_type.value == "label_set":
            m = sorted(m)
        elif t.answer_type.value == "label_seq" and m is not None:
            m = list(m)
        assert sb.undirected(ds.scenes[t.scene_id], t) == m, t.task_id


def test_deterministic(bench_report):
    again = sb.run_baselines(BENCH)
    assert json.dumps(again, sort_keys=True) == json.dumps(bench_report, sort_keys=True)
    assert (
        bench_report["fitted_baselines_source"]["in_sample"] is False
        or not (ROOT / "outputs/dev/private/tasks.jsonl").exists()
    )
