"""Cross-solver guard used for code mutation testing (mutmut) of the answer engines.

For a fixed set of generated scenes, every well-formed question is answered by Solver A (scene,
networkx) and Solver B (SVG reconstruction, Warshall). Any behavioural change to either solver
shows up as a disagreement — this is the property that makes the dual-solver design worth having.
"""

from __future__ import annotations

import functools

import pytest

from visuforge.generate import GenerationError, generate_scene
from visuforge.questions import ANSWER_TYPE, COUNT_TARGETS, Family, QuestionSpec, canonical
from visuforge.reconstruct import reconstruct_svg
from visuforge.render.primitives import build_display_list
from visuforge.render.svg import to_svg
from visuforge.scene import NodeType
from visuforge.solvers import independent, primary

SEEDS = [(11, 1), (12, 2), (13, 3), (14, 3), (15, 4), (16, 4), (17, 5), (21, 2), (22, 3), (23, 5)]


@functools.cache
def _scenes():
    out = []
    for seed, level in SEEDS:
        for k in range(20):
            try:
                s = generate_scene(seed * 100 + k, level)
                out.append((s, reconstruct_svg(to_svg(build_display_list(s)))))
                break
            except GenerationError:
                continue
    return out


def _specs(scene):
    tanks = sorted(n.label for n in scene.tanks())
    valves = sorted(n.label for n in scene.nodes if n.type == NodeType.VALVE)
    specs = [QuestionSpec(family=Family.COUNT, target=t) for t in COUNT_TARGETS]
    for a in tanks:
        specs.append(QuestionSpec(family=Family.REACH, src=a))
        specs += [QuestionSpec(family=Family.ISOLATION, src=a, gate=v) for v in valves]
        for b in tanks:
            if a != b:
                specs += [
                    QuestionSpec(family=f, src=a, dst=b)
                    for f in (Family.FLOW, Family.ROUTE, Family.BOTTLENECK)
                ]
    return specs


def _c(ans, fam):
    return canonical(ans, ANSWER_TYPE[fam]) if ans is not None else None


def test_fixture_is_rich_enough():
    scenes = _scenes()
    assert len(scenes) >= 8
    fams = {
        q.family
        for s, rg in scenes
        for q in _specs(s)
        if q.family in (Family.ROUTE, Family.BOTTLENECK) and primary.solve(s, q) is not None
    }
    assert fams == {Family.ROUTE, Family.BOTTLENECK}


@pytest.mark.parametrize("idx", range(len(SEEDS)))
def test_solvers_agree(idx):
    scenes = _scenes()
    if idx >= len(scenes):
        pytest.skip("scene not generated")
    s, rg = scenes[idx]
    for q in _specs(s):
        a, b = _c(primary.solve(s, q), q.family), _c(independent.solve(rg, q), q.family)
        assert a == b, (q, a, b)


# ---------------------------------------------------------------- misreading operators (trap tagging)
# Each misreading is re-implemented here *independently* as a transformation of the reconstructed graph
# and answered by Solver B; Solver A's built-in misreading mode must agree.
def _misread_rg(rg, scene, m):
    import copy

    r = copy.deepcopy(rg)
    if m == "ignore_state":
        for n in r.nodes.values():
            if n.kind == "valve":
                n.state = "open"
            elif n.kind == "pump":
                n.state = "running"
    elif m == "ignore_direction":
        r.edges = r.edges | {(v, u) for u, v in r.edges}
    elif m == "crossing_as_junction":
        key = {n.id: scene.key(n) for n in scene.nodes}
        pipes = {p.id: p for p in scene.pipes}
        for c in scene.crossings:
            a, b = pipes[c.pipes[0]], pipes[c.pipes[1]]
            r.edges |= {(key[a.src], key[b.dst]), (key[b.src], key[a.dst])}
    return r


@pytest.mark.parametrize("m", primary.MISREADINGS)
def test_misreading_operators_match_independent_transform(m):
    checked = differing = 0
    for s, rg in _scenes():
        mrg = _misread_rg(rg, s, m)
        for q in _specs(s):
            if q.family == Family.COUNT:
                continue
            a = _c(primary.solve(s, q, misreading=m), q.family)
            b = _c(independent.solve(mrg, q), q.family)
            assert a == b, (m, q, a, b)
            checked += 1
            differing += a != _c(primary.solve(s, q), q.family)
    assert checked > 100
    assert differing > 0  # the operator really changes some answers


def test_route_needs_exactly_one_path():
    # two parallel open routes -> undefined; Solver B must not stop at the first path it finds
    from visuforge.reconstruct import ReconGraph, RNode

    rg = ReconGraph()
    for k, kind, st in [
        ("TK-1", "tank", None),
        ("TK-2", "tank", None),
        ("XV-1", "valve", "open"),
        ("XV-2", "valve", "open"),
    ]:
        rg.nodes[k] = RNode(k, kind, st, (0, 0), (0, 0, 0, 0))
    rg.edges = {("TK-1", "XV-1"), ("TK-1", "XV-2"), ("XV-1", "TK-2"), ("XV-2", "TK-2")}
    q = QuestionSpec(family=Family.ROUTE, src="TK-1", dst="TK-2")
    assert independent.solve(rg, q) is None
    rg.nodes["XV-2"].state = "closed"
    assert independent.solve(rg, q) == ("XV-1",)
