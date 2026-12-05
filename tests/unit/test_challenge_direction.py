"""Directional Shortcut Challenge (ADR-010): opt-in generator options, scoped count wording, pairs and the gate."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from visuforge.dataset import build_dataset, load_config, render_and_validate
from visuforge.generate import derive_seed, generate_challenge_scene, parse_plan
from visuforge.questions import Family, QuestionSpec, render_question
from visuforge.reconstruct import reconstruct_svg
from visuforge.render.primitives import build_display_list
from visuforge.render.svg import to_svg
from visuforge.scene import Node, NodeType, Scene, State
from visuforge.solvers import independent, primary
from visuforge.tasks import challenge_candidate, flowing_pairs
from visuforge.validate.dataset import validate_dataset

ROOT = Path(__file__).resolve().parents[2]
CFG = ROOT / "configs" / "challenge_direction.toml"


def _scene(plan: str, i: int = 0) -> Scene:
    for attempt in range(20):
        try:
            return generate_challenge_scene(derive_seed(99, plan, i, attempt), plan)
        except Exception:  # noqa: BLE001 - layout retry, as the builder does
            continue
    raise AssertionError(f"no layout for {plan}")


# ---------------------------------------------------------------- frozen serialisation is unchanged
def test_new_fields_are_omitted_when_unset():
    n = Node(id="n0", type=NodeType.VALVE, label="XV-100", state=State.OPEN)
    assert "orient" not in n.model_dump_json()
    q = QuestionSpec(family=Family.COUNT, target="tanks")
    assert q.model_dump_json() == '{"family":"count","src":null,"dst":null,"gate":null,"target":"tanks"}'
    s = Scene(scene_id="x", seed=1, layout_seed=1, nodes=[n], pipes=[])
    assert "layout_plan" not in s.model_dump_json()


def test_frozen_count_wording_unchanged_and_c1_scopes_the_legend():
    old = render_question(QuestionSpec(family=Family.COUNT, target="tanks"))
    assert old == "How many tanks are shown in the diagram? Answer with a single integer."
    new = render_question(QuestionSpec(family=Family.COUNT, target="tanks", template="c1"))
    assert "above the legend" in new and "Do not count the symbols in the legend" in new
    flow = QuestionSpec(family=Family.FLOW, src="TK-100", dst="TK-200")
    assert render_question(flow) == render_question(flow.model_copy(update={"template": "c1"}))
    with pytest.raises(ValueError):
        QuestionSpec(family=Family.COUNT, target="tanks", template="zz")


def test_plan_parsing_rejects_impossible_bands():
    assert parse_plan("E/out/tree2 | W/in/chain") == [("E", "out", "tree2"), ("W", "in", "chain")]
    for bad in ("Q/out/tree2", "E/sideways/tree2", "S/out/tree3", "E/out/tree2|W/in/tree2|E/out/chain"):
        with pytest.raises(ValueError):
            parse_plan(bad)


# ---------------------------------------------------------------- every orientation renders cleanly and verifiably
@pytest.mark.parametrize(
    "plan", ["E/out/tree2 | W/in/tree2", "W/out/chain | E/in/tree3", "S/out/tree2 | N/in/chain", "N/in/tree2"]
)
def test_orientations_validate_and_solver_b_agrees(plan):
    sc = _scene(plan)
    r = render_and_validate(sc)
    assert r.issues == []
    assert sc.crossings == []  # max_crossings = 0 by default
    rg = reconstruct_svg(r.svg)
    tanks = sorted(n.label for n in sc.tanks())
    for a in tanks:
        for b in tanks:
            if a != b:
                q = QuestionSpec(family=Family.FLOW, src=a, dst=b)
                assert independent.solve(rg, q) == primary.solve(sc, q)
    bands = parse_plan(plan)
    for n in sc.nodes:
        if n.type != NodeType.JUNCTION:
            k = 0 if len(bands) == 1 else int(n.pos[0] >= sc.render.canvas[0] / 2)
            assert n.orient == bands[k][0]


def test_flow_follows_the_band_orientation():
    """Every pipe between two components runs along its band's direction (the layout transform is correct)."""
    for plan in ("E/out/tree2 | W/in/tree2", "S/in/tree2 | N/out/chain"):
        sc = _scene(plan)
        idx = {"E": (0, 1), "W": (0, -1), "S": (1, 1), "N": (1, -1)}
        for p in sc.pipes:
            a, b = sc.node(p.src), sc.node(p.dst)
            o = a.orient or b.orient
            i, sgn = idx[o]
            assert sgn * a.pos[i] < sgn * b.pos[i]


def test_vertical_labels_are_upright_and_beside_the_symbol():
    sc = _scene("S/out/tree2 | N/in/chain")
    svg = to_svg(build_display_list(sc))
    assert "rotate" not in svg and "transform" not in svg
    rg = reconstruct_svg(svg)
    for n in rg.nodes.values():
        if n.kind != "junction":
            assert n.label_at is not None and n.label_at[0] > n.bbox[2]  # to the right
            assert n.bbox[1] <= n.label_at[1] <= n.bbox[3]


def test_reorient_keeps_graph_labels_and_states():
    seed = derive_seed(5, "reorient")
    a = generate_challenge_scene(seed, "E/out/tree2 | W/in/chain")
    b = generate_challenge_scene(seed, "S/out/tree2 | N/in/chain")

    def sig(s: Scene):
        lab = {n.id: s.key(n) if n.label else n.id for n in s.nodes}
        return (
            sorted((n.label, n.type.value, n.state) for n in s.nodes if n.label),
            sorted((lab[p.src], lab[p.dst]) for p in s.pipes),
        )

    assert sig(a) == sig(b)
    assert [n.pos for n in a.nodes] != [n.pos for n in b.nodes]


def test_fan_in_reverses_every_pipe_of_fan_out():
    seed = derive_seed(6, "fan")
    out = generate_challenge_scene(seed, "E/out/tree2")
    inn = generate_challenge_scene(seed, "E/in/tree2")
    assert sorted((p.src, p.dst) for p in out.pipes) == sorted((p.dst, p.src) for p in inn.pipes)


def test_reverse_pair_candidates_are_direction_sensitive_both_ways():
    sc = _scene("E/out/tree2 | W/in/tree2", 3)
    for band in (0, 1):
        for a, b in flowing_pairs(sc, band):
            fwd = challenge_candidate(sc, QuestionSpec(family=Family.FLOW, src=a, dst=b))
            bwd = challenge_candidate(sc, QuestionSpec(family=Family.FLOW, src=b, dst=a))
            assert fwd.answer is True and bwd.answer is False
            assert "reverse_direction" in fwd.traps and "reverse_direction" in bwd.traps
            assert "ignore_direction" in bwd.traps


# ---------------------------------------------------------------- reconstruction stays strict
def test_reconstruct_attaches_top_and_bottom_ports_only_for_vertical_symbols():
    sc = _scene("S/out/chain")
    rg = reconstruct_svg(to_svg(build_display_list(sc)))
    assert len(rg.edges) == len(sc.pipes)


# ---------------------------------------------------------------- full build: validate, determinism, gate
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    out = tmp_path_factory.mktemp("challenge")
    m = build_dataset(load_config(CFG), out)
    return out, m


def test_challenge_build_validates_and_is_balanced(built):
    out, m = built
    assert m["counts"]["tasks_quarantined"] == 0
    assert 20 <= m["counts"]["tasks_accepted"] <= 40
    rep = validate_dataset(out)
    assert rep["summary"]["ok"], rep["issues"][:5]
    recs = [json.loads(x) for x in (out / "private/tasks.jsonl").read_text().splitlines()]
    flows = [r for r in recs if r["family"] == "flow"]
    assert sum(r["reference"] is True for r in flows) * 2 == len(flows)
    counts = [r for r in recs if r["family"] == "count"]
    assert counts and all("above the legend" in r["question"] for r in counts)
    kinds = {r["pair"]["mutation"] for r in recs if r["pair"]}
    assert kinds == {"reverse_pipe", "reorient"}
    for r in recs:
        if r["pair"] and r["pair"]["mutation"] == "reverse_pipe":
            assert r["validation"]["localised"] is True


def test_challenge_build_is_deterministic(built, tmp_path):
    out, m = built
    m2 = build_dataset(load_config(CFG), tmp_path / "again")
    assert m["hashes"] == m2["hashes"]


def test_shortcut_gate_passes(built):
    spec = importlib.util.spec_from_file_location("challenge_gate", ROOT / "scripts" / "challenge_gate.py")
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)  # type: ignore[union-attr]
    res = gate.run(built[0])
    assert res["gate"]["pass"], res["gate"]["failures"]
    for b in (
        "layout_E",
        "layout_W",
        "layout_S",
        "layout_N",
        "undirected",
        "majority_dev",
        "always_no_or_none",
    ):
        assert res["direction_sensitive"][b]["accuracy"] <= 0.6
