"""Hand-built scenes pin down the formal semantics (docs/semantics.md) for both solvers."""

from __future__ import annotations

from visuforge.questions import Family, QuestionSpec
from visuforge.reconstruct import reconstruct_svg
from visuforge.render.primitives import build_display_list
from visuforge.render.svg import to_svg
from visuforge.scene import Crossing, Node, NodeType, Pipe, Scene, State
from visuforge.solvers import independent, primary


def _scene(nodes, pipes, crossings=()):
    return Scene(scene_id="t", seed=0, layout_seed=0, nodes=nodes, pipes=pipes, crossings=list(crossings))


def T(i, label, x, y):
    return Node(id=i, type=NodeType.TANK, label=label, pos=(x, y))


def V(i, label, x, y, closed=False):
    return Node(
        id=i, type=NodeType.VALVE, label=label, state=State.CLOSED if closed else State.OPEN, pos=(x, y)
    )


def P(pid, s, d, route):
    return Pipe(id=pid, src=s, dst=d, route=route)


def chain(closed: bool):
    # TK-100 -> XV-200 -> TK-300, drawn left to right
    return _scene(
        [T("a", "TK-100", 100, 200), V("v", "XV-200", 300, 200, closed), T("b", "TK-300", 500, 200)],
        [P("e0", "a", "v", [(132, 200), (282, 200)]), P("e1", "v", "b", [(318, 200), (468, 200)])],
    )


def both(scene, q):
    rg = reconstruct_svg(to_svg(build_display_list(scene)))
    return primary.solve(scene, q), independent.solve(rg, q)


def test_open_valve_passes_flow():
    q = QuestionSpec(family=Family.FLOW, src="TK-100", dst="TK-300")
    assert both(chain(False), q) == (True, True)


def test_closed_valve_blocks_flow():
    q = QuestionSpec(family=Family.FLOW, src="TK-100", dst="TK-300")
    assert both(chain(True), q) == (False, False)


def test_direction_matters():
    q = QuestionSpec(family=Family.FLOW, src="TK-300", dst="TK-100")
    assert both(chain(False), q) == (False, False)


def test_blocked_gate_is_reached_but_not_passed():
    # a closed valve can be *reached*; it just does not pass flow onward
    s = chain(True)
    g = primary.flow_graph(s)
    assert g.has_edge("a", "v") and not g.has_edge("v", "b")


def test_crossing_does_not_connect_but_misreading_does():
    # two independent lines crossing at (300, 300): TK-1 -> TK-2 horizontal, TK-3 -> TK-4 vertical-ish
    nodes = [
        T("a", "TK-101", 100, 300),
        T("b", "TK-102", 500, 300),
        T("c", "TK-103", 100, 100),
        T("d", "TK-104", 500, 500),
    ]
    pipes = [
        P("e0", "a", "b", [(132, 300), (468, 300)]),
        P("e1", "c", "d", [(132, 100), (300, 100), (300, 500), (468, 500)]),
    ]
    s = _scene(nodes, pipes, [Crossing(pipes=("e0", "e1"), at=(300, 300))])
    q = QuestionSpec(family=Family.FLOW, src="TK-103", dst="TK-102")
    assert both(s, q) == (False, False)
    assert primary.solve(s, q, misreading="crossing_as_junction") is True


def test_count_closed_valves():
    q = QuestionSpec(family=Family.COUNT, target="closed_valves")
    assert both(chain(True), q) == (1, 1)
    assert both(chain(False), q) == (0, 0)


def test_route_lists_gates_in_order():
    q = QuestionSpec(family=Family.ROUTE, src="TK-100", dst="TK-300")
    assert both(chain(False), q) == (("XV-200",), ("XV-200",))


def test_bottleneck_unique_open_valve():
    q = QuestionSpec(family=Family.BOTTLENECK, src="TK-100", dst="TK-300")
    assert both(chain(False), q) == ("XV-200", "XV-200")


def test_isolation_set():
    q = QuestionSpec(family=Family.ISOLATION, src="TK-100", gate="XV-200")
    assert both(chain(False), q) == (("TK-300",), ("TK-300",))
