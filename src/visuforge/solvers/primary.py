"""Solver A: reference answers computed with networkx directly on the Scene model.

Also computes answers under *misreading operators* (trap analysis). Must not import
visuforge.solvers.independent or visuforge.reconstruct.
"""

from __future__ import annotations

import itertools

import networkx as nx

from visuforge.questions import Answer, Family, QuestionSpec
from visuforge.scene import GATE_STATES, NodeType, Scene, State, passes_flow

MISREADINGS = ("crossing_as_junction", "ignore_direction", "ignore_state")


def flow_graph(scene: Scene, misreading: str | None = None, closed_extra: str | None = None) -> nx.DiGraph:
    """Directed graph whose edges carry flow: an edge u->v exists iff pipe u->v and u passes flow."""
    nodes = {n.id: n for n in scene.nodes}

    def passes(nid: str) -> bool:
        if nid == closed_extra:
            return False
        if misreading == "ignore_state":
            return True
        return passes_flow(nodes[nid])

    g = nx.DiGraph()
    g.add_nodes_from(nodes)
    raw = [(p.src, p.dst) for p in scene.pipes]
    if misreading == "crossing_as_junction":
        pipes = {p.id: p for p in scene.pipes}
        for c in scene.crossings:
            a, b = pipes[c.pipes[0]], pipes[c.pipes[1]]
            raw += [(a.src, b.dst), (b.src, a.dst)]
    if misreading == "ignore_direction":
        raw += [(v, u) for u, v in raw]
    for u, v in raw:
        if u != v and passes(u):
            g.add_edge(u, v)
    return g


def _tank_labels(scene: Scene, ids) -> tuple[str, ...]:
    return tuple(sorted(scene.node(i).label for i in ids if scene.node(i).type == NodeType.TANK))  # type: ignore[misc]


def solve(scene: Scene, q: QuestionSpec, misreading: str | None = None) -> Answer | None:
    """Return the answer, or None if the question is ill-posed for this scene (not unique, etc.)."""
    f = q.family
    if f == Family.COUNT:
        return _count(scene, q.target or "")
    g = flow_graph(scene, misreading)
    s = scene.by_label(q.src).id if q.src else None
    t = scene.by_label(q.dst).id if q.dst else None
    if f == Family.FLOW:
        return nx.has_path(g, s, t)
    if f == Family.REACH:
        return _tank_labels(scene, nx.descendants(g, s) - {s})
    if f == Family.ROUTE:
        if not nx.has_path(g, s, t):
            return None
        paths = list(itertools.islice(nx.all_simple_paths(g, s, t), 2))
        if len(paths) != 1:
            return None
        return tuple(
            scene.node(n).label
            for n in paths[0]
            if scene.node(n).type in GATE_STATES  # type: ignore[misc]
        )
    if f == Family.BOTTLENECK:
        if not nx.has_path(g, s, t):
            return None
        dom = nx.immediate_dominators(g, s)
        chain = []
        cur = t
        while cur != s:
            cur = dom[cur]
            chain.append(cur)
        cands = [
            n for n in chain if scene.node(n).type == NodeType.VALVE and scene.node(n).state == State.OPEN
        ]
        if misreading == "ignore_state":
            cands = [n for n in chain if scene.node(n).type == NodeType.VALVE]
        if len(cands) != 1:
            return None
        return scene.node(cands[0]).label
    if f == Family.ISOLATION:
        gid = scene.by_label(q.gate).id
        before = nx.descendants(g, s)
        after = nx.descendants(flow_graph(scene, misreading, closed_extra=gid), s)
        return _tank_labels(scene, before - after - {s})
    raise ValueError(f)


def _count(scene: Scene, target: str) -> int:
    def c(t: NodeType, st: State | None = None) -> int:
        return sum(1 for n in scene.nodes if n.type == t and (st is None or n.state == st))

    return {
        "closed_valves": lambda: c(NodeType.VALVE, State.CLOSED),
        "open_valves": lambda: c(NodeType.VALVE, State.OPEN),
        "stopped_pumps": lambda: c(NodeType.PUMP, State.STOPPED),
        "running_pumps": lambda: c(NodeType.PUMP, State.RUNNING),
        "tanks": lambda: c(NodeType.TANK),
        "junctions": lambda: c(NodeType.JUNCTION),
    }[target]()
