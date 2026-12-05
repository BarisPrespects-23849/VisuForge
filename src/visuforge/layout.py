"""Deterministic placement + orthogonal lattice routing.

Design: nodes sit on a lattice (spacing ``grid`` px). Pipes are routed one at a time by A* over
(vertex, direction) states. Drawing conventions (docs/semantics.md R4/R5) are enforced *by
construction*:

* pipes never share a lattice edge (no collinear overlap);
* a pipe may cross another only perpendicularly, straight-through for both, away from nodes,
  bends and other crossings;
* a pipe never touches another pipe at a bend or endpoint (so no T-contact without a dot);
* component pipes leave from the right port and enter at the left port (flow left->right
  through a symbol); junction arms use distinct sides.

The independent geometry validator (validate/geometry.py) re-checks these properties from the
emitted SVG, so a router bug cannot silently produce an ambiguous image.
"""

from __future__ import annotations

import heapq
from dataclasses import dataclass, field

import networkx as nx
import numpy as np

from visuforge.scene import Crossing, Node, NodeType, Pipe, Point

DIRS = {"E": (1, 0), "W": (-1, 0), "N": (0, -1), "S": (0, 1)}
OPP = {"E": "W", "W": "E", "N": "S", "S": "N"}

# footprint half-extents in lattice units: (half_width, rows_above, rows_below)
FOOTPRINT = {
    NodeType.TANK: (2, 2, 3),
    NodeType.VALVE: (2, 1, 2),
    NodeType.PUMP: (2, 1, 2),
    NodeType.JUNCTION: (0, 0, 0),
}


# Directional Shortcut Challenge (ADR-010): footprint of a symbol whose flow axis is vertical (orient N/S), in the
# *placement* frame used by ``place`` on a transposed lattice: (half extent along the flow axis, cells to the left,
# cells to the right). The label sits to the right of the symbol, upright, so the right side reserves its width.
FOOTPRINT_V = {
    NodeType.TANK: (2, 2, 6),
    NodeType.VALVE: (2, 1, 5),
    NodeType.PUMP: (2, 1, 5),
    NodeType.JUNCTION: (0, 0, 0),
}


class LayoutError(Exception):
    pass


@dataclass
class Lattice:
    cols: int
    rows: int
    grid: int
    margin: int = 2


@dataclass
class _Occ:
    """Router occupancy bookkeeping."""

    edges: set[tuple[tuple[int, int], tuple[int, int]]] = field(default_factory=set)
    # vertex -> (pipe_id, axis) where axis is 'H'/'V' for straight passes, None for bends/ends
    verts: dict[tuple[int, int], tuple[str, str | None]] = field(default_factory=dict)
    no_cross: set[tuple[int, int]] = field(default_factory=set)  # crossing exclusion zone
    no_bend: set[tuple[int, int]] = field(default_factory=set)  # around crossings
    reserved: dict[tuple[int, int], str] = field(default_factory=dict)  # vertex -> owning node id
    crossings: list[tuple[tuple[str, str], tuple[int, int]]] = field(default_factory=list)
    near: set[tuple[int, int]] = field(default_factory=set)  # vertices adjacent to committed pipes
    jring: dict[tuple[int, int], str] = field(default_factory=dict)  # junction arm vertices -> junction
    # vertices within 2 cells beyond a committed segment's end, on its line: a foreign pipe must not start or end
    # a collinear segment there (it would read as a broken-but-connected pipe; audit F1)
    near_axis: dict[tuple[int, int], set[str]] = field(default_factory=dict)


def _ring(v: tuple[int, int], r: int = 1) -> list[tuple[int, int]]:
    return [(v[0] + dx, v[1] + dy) for dx in range(-r, r + 1) for dy in range(-r, r + 1)]


# --------------------------------------------------------------------------- placement
def assign_layers(g: nx.DiGraph, back_edges: set[tuple[str, str]]) -> dict[str, int]:
    dag = nx.DiGraph()
    dag.add_nodes_from(g.nodes)
    dag.add_edges_from(e for e in g.edges if e not in back_edges)
    if not nx.is_directed_acyclic_graph(dag):
        raise LayoutError("graph minus back edges is not a DAG")
    layer: dict[str, int] = {}
    for n in nx.topological_sort(dag):
        preds = list(dag.predecessors(n))
        layer[n] = 0 if not preds else max(layer[p] for p in preds) + 1
    return layer


def place(
    g: nx.DiGraph,
    types: dict[str, NodeType],
    back_edges: set[tuple[str, str]],
    lat: Lattice,
    rng: np.random.Generator,
    shuffle: float,
    footprint: dict[NodeType, tuple[int, int, int]] | None = None,
) -> dict[str, tuple[int, int]]:
    """Return lattice coordinates (col, row) for every node (layers run along columns, west to east).

    ``footprint`` defaults to FOOTPRINT; the challenge generator passes FOOTPRINT_V when it places a vertical
    subsystem on a transposed lattice (ADR-010).
    """
    fp = footprint or FOOTPRINT
    layer = assign_layers(g, back_edges)
    n_layers = max(layer.values()) + 1
    usable = lat.cols - 2 * lat.margin - 4
    spacing = min(7, usable // max(1, n_layers - 1)) if n_layers > 1 else 0
    if n_layers > 1 and spacing < 5:
        raise LayoutError(f"too many layers ({n_layers}) for canvas")
    x0 = lat.margin + 2 + (usable - spacing * (n_layers - 1)) // 2

    columns: dict[int, list[str]] = {}
    for n in sorted(layer, key=lambda k: (layer[k], k)):
        columns.setdefault(layer[n], []).append(n)

    pos_row: dict[str, float] = {}
    top, bottom = lat.margin + 3, lat.rows - lat.margin - 4
    for li in range(n_layers):
        col = columns.get(li, [])
        # barycentre ordering with controllable noise (noise creates crossings on purpose)
        keyed = []
        for n in col:
            preds = [p for p in g.predecessors(n) if p in pos_row]
            bary = float(np.mean([pos_row[p] for p in preds])) if preds else float(rng.uniform(top, bottom))
            keyed.append((bary + float(rng.normal(0, shuffle)), n))
        keyed.sort()
        ordered = [n for _, n in keyed]
        needed = sum(fp[types[n]][1] + fp[types[n]][2] + 3 for n in ordered) - 1
        span = bottom - top
        if needed > span + 3:
            raise LayoutError(f"column {li} too crowded")
        slack = span - needed
        # distribute slack randomly between items, deterministic given rng
        cuts = sorted(rng.uniform(0, max(slack, 0), size=len(ordered))) if ordered else []
        y = top
        prev_cut = 0.0
        for n, c in zip(ordered, cuts, strict=True):
            _, up, down = fp[types[n]]
            y += int(round(c - prev_cut))
            prev_cut = c
            y_c = y + up + 1
            pos_row[n] = y_c
            y = y_c + down + 2
    pos: dict[str, tuple[int, int]] = {}
    for n in g.nodes:
        pos[n] = (x0 + layer[n] * spacing, int(pos_row[n]))
    return pos


# --------------------------------------------------------------------------- routing
def _extent(t: NodeType, orient: str | None) -> tuple[int, int, int, int]:
    """(left, right, up, down) reserved lattice cells around a symbol centre."""
    if orient in ("N", "S"):
        along, left, right = FOOTPRINT_V[t]
        return left, right, along, along
    hw, up, down = FOOTPRINT[t]
    return hw, hw, up, down


def _reserve(occ: _Occ, nid: str, t: NodeType, c: tuple[int, int], orient: str | None = None) -> None:
    left, right, up, down = _extent(t, orient)
    for dx in range(-left, right + 1):
        for dy in range(-up, down + 1):
            occ.reserved[(c[0] + dx, c[1] + dy)] = nid
    # no crossings in the ring around any symbol or junction
    for dx in range(-left - 1, right + 2):
        for dy in range(-up - 1, down + 2):
            occ.no_cross.add((c[0] + dx, c[1] + dy))
    if t == NodeType.JUNCTION:
        for v in _ring(c, 2):
            occ.no_cross.add(v)
        for v in _ring(c, 1):
            if v == c:
                continue
            if v[0] == c[0] or v[1] == c[1]:
                occ.jring[v] = nid  # arm vertex: only pipes incident to this junction
            else:
                occ.reserved[v] = nid  # diagonal: nobody


def _ports(t: NodeType, c: tuple[int, int]) -> tuple[tuple[int, int], tuple[int, int]]:
    hw = FOOTPRINT[t][0]
    return (c[0] - hw, c[1]), (c[0] + hw, c[1])


def _astar(
    lat: Lattice,
    occ: _Occ,
    start: tuple[int, int],
    start_dirs: list[str],
    goal: tuple[int, int],
    goal_dirs: set[str],
    src: str,
    dst: str,
    bend_cost: float,
    cross_cost: float,
    near_cost: float = 4.0,
) -> list[tuple[int, int]] | None:
    """A* over (vertex, dir, lock). Returns the vertex path or None."""

    def h(v: tuple[int, int]) -> int:
        return abs(v[0] - goal[0]) + abs(v[1] - goal[1])

    counter = 0
    openq: list = []
    best: dict = {}
    for d in start_dirs:
        dx, dy = DIRS[d]
        nv = (start[0] + dx, start[1] + dy)
        if not _can_enter(lat, occ, start, nv, d, d, src, dst, goal):
            continue
        cross = nv in occ.verts
        if nv == goal:
            if d in goal_dirs:
                return [start, nv]
            continue
        st = (nv, d, 2 if cross else 0)
        g0 = 1 + (cross_cost if cross else 0) + (near_cost if nv in occ.near else 0)
        counter += 1
        heapq.heappush(openq, (g0 + h(nv), counter, g0, st, (start,)))
    while openq:
        _, _, gc, (v, d, lock), path = heapq.heappop(openq)
        key = (v, d, lock)
        if best.get(key, 1e18) <= gc:
            continue
        best[key] = gc
        if len(path) > 400:
            continue
        for nd in DIRS:
            if nd == OPP[d]:
                continue
            if lock and nd != d:
                continue
            bend = nd != d
            if bend and (v in occ.no_bend or v in occ.verts):
                continue
            if bend and ({_axis(d), _axis(nd)} & occ.near_axis.get(v, set())):
                continue
            dx, dy = DIRS[nd]
            nv = (v[0] + dx, v[1] + dy)
            if nv in path or nv == v:
                continue
            if not _can_enter(lat, occ, v, nv, d, nd, src, dst, goal):
                continue
            if nv == goal:
                if nd in goal_dirs:
                    return [*path, v, nv]
                continue
            cross = nv in occ.verts
            ng = gc + 1 + (bend_cost if bend else 0) + (cross_cost if cross else 0)
            ng += near_cost if nv in occ.near else 0
            st = (nv, nd, 2 if cross else max(0, lock - 1))
            if best.get(st, 1e18) <= ng:
                continue
            counter += 1
            heapq.heappush(openq, (ng + h(nv), counter, ng, st, (*path, v)))
    return None


def _can_enter(lat, occ, v, nv, d, nd, src, dst, goal) -> bool:
    if not (0 <= nv[0] < lat.cols and 0 <= nv[1] < lat.rows):
        return False
    if (v, nv) in occ.edges or (nv, v) in occ.edges:
        return False
    if nv == goal:
        return True
    if nv in occ.reserved:
        return False
    if nv in occ.jring and occ.jring[nv] not in (src, dst):
        return False
    if nv in occ.verts:
        _, axis = occ.verts[nv]
        my_axis = "H" if nd in ("E", "W") else "V"
        if axis is None or axis == my_axis:
            return False
        if nv in occ.no_cross:
            return False
        if nd != d:  # must arrive straight
            return False
    return True


def _axis(d: str) -> str:
    return "H" if d in ("E", "W") else "V"


def _mark_collinear_zone(occ: _Occ, path: list[tuple[int, int]]) -> None:
    on_path = set(path)
    for i, v in enumerate(path):
        axes = set()
        for j in (i - 1, i + 1):
            if 0 <= j < len(path):
                axes.add("H" if path[j][1] == v[1] else "V")
        for ax in axes:
            ux, uy = (1, 0) if ax == "H" else (0, 1)
            for k in (1, 2):
                for sgn in (1, -1):
                    w = (v[0] + sgn * k * ux, v[1] + sgn * k * uy)
                    if w not in on_path:
                        occ.near_axis.setdefault(w, set()).add(ax)


def _commit(occ: _Occ, pid: str, path: list[tuple[int, int]]) -> None:
    _mark_collinear_zone(occ, path)
    for a, b in zip(path, path[1:], strict=False):
        occ.edges.add((a, b))
    for v in path:
        for dx, dy in DIRS.values():
            occ.near.add((v[0] + dx, v[1] + dy))
    for i, v in enumerate(path):
        if i == 0 or i == len(path) - 1:
            occ.verts.setdefault(v, (pid, None))
            continue
        else:
            a, b = path[i - 1], path[i + 1]
            if a[1] == v[1] == b[1]:
                axis = "H"
            elif a[0] == v[0] == b[0]:
                axis = "V"
            else:
                axis = None
                for r in _ring(v, 1):
                    occ.no_cross.add(r)
        if v in occ.verts:
            other, _ = occ.verts[v]
            occ.crossings.append(((other, pid), v))
            for r in _ring(v, 1):
                occ.no_cross.add(r)
                occ.no_bend.add(r)
            occ.verts[v] = ("*", "X")  # crossing vertex: nobody else may use it
            occ.no_cross.add(v)
        else:
            occ.verts[v] = (pid, axis)


def _simplify(points: list[Point]) -> list[Point]:
    out: list[Point] = []
    for p in points:
        if out and out[-1] == p:
            continue
        if len(out) >= 2:
            a, b = out[-2], out[-1]
            if (a[0] == b[0] == p[0]) or (a[1] == b[1] == p[1]):
                out[-1] = p
                continue
        out.append(p)
    return out


def route_all(
    nodes: list[Node],
    edges: list[tuple[str, str, str]],
    lattice_pos: dict[str, tuple[int, int]],
    lat: Lattice,
    bend_cost: float = 2.0,
    cross_cost: float = 3.0,
    symbol_half_width: dict[NodeType, int] | None = None,
    orient: dict[str, str] | None = None,
    symbol_half_height: dict[NodeType, int] | None = None,
) -> tuple[list[Pipe], list[Crossing]]:
    """Route every edge. ``orient`` (challenge only, ADR-010) gives each component's flow direction through its
    symbol: the outlet port is on that side and the inlet port opposite. None keeps the frozen west-in/east-out
    convention bit for bit."""
    occ = _Occ()
    types = {n.id: n.type for n in nodes}
    ori = orient or {}
    for n in nodes:
        if orient is None:
            _reserve(occ, n.id, n.type, lattice_pos[n.id])
        else:
            _reserve(occ, n.id, n.type, lattice_pos[n.id], ori.get(n.id))
    jarms: dict[str, set[str]] = {n.id: set() for n in nodes if n.type == NodeType.JUNCTION}

    def port_spec(nid: str, outgoing: bool):
        t = types[nid]
        c = lattice_pos[nid]
        if t == NodeType.JUNCTION:
            free = [d for d in ("E", "N", "S", "W") if d not in jarms[nid]]
            return c, free
        o = ori.get(nid)
        if o in ("W", "N", "S"):
            hw = FOOTPRINT[t][0] if o == "W" else FOOTPRINT_V[t][0]
            dx, dy = DIRS[o]
            if outgoing:
                return (c[0] + dx * hw, c[1] + dy * hw), [o]
            return (c[0] - dx * hw, c[1] - dy * hw), [o]
        lp, rp = _ports(t, c)
        return (rp, ["E"]) if outgoing else (lp, ["E"])

    order = sorted(
        edges,
        key=lambda e: (
            abs(lattice_pos[e[1]][0] - lattice_pos[e[2]][0])
            + abs(lattice_pos[e[1]][1] - lattice_pos[e[2]][1]),
            e[0],
        ),
    )
    g = lat.grid
    pipes: list[Pipe] = []
    for pid, s, t in order:
        start, sdirs = port_spec(s, True)
        goal, gd = port_spec(t, False)
        if types[t] == NodeType.JUNCTION:
            gdirs = {OPP[d] for d in gd}  # arriving moving `x` occupies side OPP[x]
        else:
            gdirs = set(gd)
        path = _astar(lat, occ, start, sdirs, goal, gdirs, s, t, bend_cost, cross_cost)
        if path is None:
            raise LayoutError(f"cannot route {pid} {s}->{t}")
        if types[s] == NodeType.JUNCTION:
            first = path[1]
            jarms[s].add(next(d for d, (dx, dy) in DIRS.items() if (start[0] + dx, start[1] + dy) == first))
        if types[t] == NodeType.JUNCTION:
            last = path[-2]
            jarms[t].add(next(d for d, (dx, dy) in DIRS.items() if (goal[0] + dx, goal[1] + dy) == last))
        _commit(occ, pid, path)
        pts: list[Point] = [(v[0] * g, v[1] * g) for v in path]
        # stubs from symbol edge to lattice port so the line visibly touches the symbol
        shw = (symbol_half_width or {}).get
        if orient is not None and (ori.get(s) in ("W", "N", "S") or ori.get(t) in ("W", "N", "S")):
            shh = (symbol_half_height or {}).get
            for nid, outgoing in ((s, True), (t, False)):
                if types[nid] == NodeType.JUNCTION:
                    continue
                o = ori.get(nid) or "E"
                dx, dy = DIRS[o]
                sign = 1 if outgoing else -1
                cx, cy = lattice_pos[nid][0] * g, lattice_pos[nid][1] * g
                if o in ("E", "W"):
                    edge = (cx + sign * dx * shw(types[nid], 0), pts[0][1] if outgoing else pts[-1][1])
                else:
                    edge = (pts[0][0] if outgoing else pts[-1][0], cy + sign * dy * shh(types[nid], 0))
                if outgoing:
                    pts.insert(0, edge)
                else:
                    pts.append(edge)
        else:
            if types[s] != NodeType.JUNCTION:
                cx = lattice_pos[s][0] * g
                pts.insert(0, (cx + shw(types[s], 0), pts[0][1]))
            if types[t] != NodeType.JUNCTION:
                cx = lattice_pos[t][0] * g
                pts.append((cx - shw(types[t], 0), pts[-1][1]))
        pipes.append(Pipe(id=pid, src=s, dst=t, route=_simplify(pts)))
    crossings = [
        Crossing(pipes=tuple(sorted(pp)), at=(v[0] * g, v[1] * g))  # type: ignore[arg-type]
        for pp, v in occ.crossings
    ]
    pipes.sort(key=lambda p: p.id)
    crossings.sort(key=lambda c: (c.at, c.pipes))
    return pipes, crossings
