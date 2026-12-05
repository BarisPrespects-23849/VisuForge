"""Procedural scene generation: logical graph -> placement -> routing -> Scene.

Determinism: every random draw comes from a numpy Generator seeded from an explicit integer.
Nothing depends on dict/set iteration order of unsorted collections or on Python's hash().
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

import networkx as nx
import numpy as np

from visuforge.layout import FOOTPRINT, FOOTPRINT_V, Lattice, LayoutError, place, route_all
from visuforge.scene import (
    GATE_STATES,
    Difficulty,
    Distractor,
    Node,
    NodeType,
    RenderConfig,
    Scene,
)

# half widths of drawn symbols in px (renderer uses the same constants)
SYMBOL_HALF_WIDTH = {NodeType.TANK: 32, NodeType.VALVE: 18, NodeType.PUMP: 18, NodeType.JUNCTION: 0}
# Directional Shortcut Challenge (ADR-010): for a symbol whose flow axis is vertical (orient N/S), half extent along
# that axis (where pipes attach) and half extent across it (where the upright label starts).
SYMBOL_HALF_HEIGHT_V = {NodeType.TANK: 22, NodeType.VALVE: 18, NodeType.PUMP: 18, NodeType.JUNCTION: 0}
SYMBOL_HALF_ACROSS_V = {NodeType.TANK: 32, NodeType.VALVE: 12, NodeType.PUMP: 18, NodeType.JUNCTION: 0}


@dataclass(frozen=True)
class LevelSpec:
    level: int
    branch_depth: tuple[int, int]
    gates_per_segment: tuple[int, int]
    p_pump: float
    p_buffer_tank: float
    p_merge: float
    p_three_way: float
    n_sources: tuple[int, int]
    n_cycles: int
    n_disconnected: int
    n_distractors: tuple[int, int]
    blocking_fraction: tuple[float, float]
    shuffle: float  # placement noise -> crossings
    max_components: int


LEVELS: dict[int, LevelSpec] = {
    1: LevelSpec(1, (1, 1), (1, 1), 0.0, 0.0, 0.0, 0.0, (1, 1), 0, 0, (0, 0), (0.0, 0.5), 2.0, 7),
    2: LevelSpec(2, (1, 2), (1, 1), 0.3, 0.0, 0.3, 0.0, (1, 1), 0, 0, (0, 0), (0.2, 0.5), 3.0, 13),
    3: LevelSpec(3, (2, 2), (1, 1), 0.3, 0.15, 0.4, 0.1, (1, 1), 0, 0, (1, 1), (0.2, 0.5), 4.0, 17),
    4: LevelSpec(4, (2, 2), (1, 1), 0.3, 0.1, 0.5, 0.1, (1, 1), 1, 0, (1, 2), (0.25, 0.5), 5.0, 18),
    5: LevelSpec(5, (1, 2), (1, 1), 0.35, 0.1, 0.6, 0.1, (2, 2), 1, 1, (2, 2), (0.3, 0.5), 6.0, 22),
}


class GenerationError(Exception):
    pass


def derive_seed(*parts: object) -> int:
    h = hashlib.sha256("|".join(str(p) for p in parts).encode()).digest()
    return int.from_bytes(h[:8], "big") & ((1 << 63) - 1)


class _Builder:
    def __init__(self, rng: np.random.Generator, spec: LevelSpec):
        self.rng = rng
        self.spec = spec
        self.g = nx.DiGraph()
        self.types: dict[str, NodeType] = {}
        self.role: dict[str, str] = {}
        self.counter = 0
        self.merge_points: list[str] = []
        self.back_edges: set[tuple[str, str]] = set()

    def new(self, t: NodeType, role: str = "") -> str:
        nid = f"n{self.counter}"
        self.counter += 1
        self.g.add_node(nid)
        self.types[nid] = t
        self.role[nid] = role
        return nid

    def degree(self, n: str) -> int:
        return self.g.in_degree(n) + self.g.out_degree(n)

    def gate(self) -> str:
        t = NodeType.PUMP if self.rng.random() < self.spec.p_pump else NodeType.VALVE
        return self.new(t)

    def grow(self, prev: str, depth: int) -> None:
        cur = prev
        lo, hi = self.spec.gates_per_segment
        for _ in range(int(self.rng.integers(lo, hi + 1))):
            g = self.gate()
            self.g.add_edge(cur, g)
            cur = g
        if self.rng.random() < self.spec.p_buffer_tank and depth > 0:
            b = self.new(NodeType.TANK, "buffer")
            self.g.add_edge(cur, b)
            cur = b
            g = self.gate()
            self.g.add_edge(cur, g)
            cur = g
        if depth > 0:
            j = self.new(NodeType.JUNCTION)
            self.g.add_edge(cur, j)
            n_br = 3 if self.rng.random() < self.spec.p_three_way else 2
            for _ in range(n_br):
                self.grow(j, depth - 1)
            return
        open_merges = [m for m in self.merge_points if self.degree(m) < 4 and not nx.has_path(self.g, m, cur)]
        if open_merges and self.rng.random() < self.spec.p_merge:
            m = open_merges[int(self.rng.integers(len(open_merges)))]
            self.g.add_edge(cur, m)
            return
        t = self.new(NodeType.TANK, "dest")
        if self.rng.random() < self.spec.p_merge:
            m = self.new(NodeType.JUNCTION)
            self.g.add_edge(m, t)
            self.g.add_edge(cur, m)
            self.merge_points.append(m)
        else:
            self.g.add_edge(cur, t)

    def tap(self, u: str, v: str) -> str:
        j = self.new(NodeType.JUNCTION)
        self.g.remove_edge(u, v)
        self.g.add_edge(u, j)
        self.g.add_edge(j, v)
        return j

    def add_cycle(self) -> bool:
        edges = sorted(self.g.edges)
        cand = []
        for c, d in edges:
            if self.types[c] == NodeType.JUNCTION or self.types[d] == NodeType.JUNCTION:
                continue
            down = nx.descendants(self.g, d) | {d}
            for a, b in edges:
                if (a, b) == (c, d) or a not in down:
                    continue
                if NodeType.JUNCTION in (self.types[a], self.types[b]) or a == d:
                    continue
                cand.append((c, d, a, b))
        if not cand:
            return False
        c, d, a, b = cand[int(self.rng.integers(len(cand)))]
        j2 = self.tap(c, d)
        j1 = self.tap(a, b)
        v = self.new(NodeType.VALVE, "recycle")
        self.g.add_edge(j1, v)
        self.g.add_edge(v, j2)
        self.back_edges.add((v, j2))
        return True

    def contract_degree2_junctions(self) -> None:
        for n in sorted(self.g.nodes):
            if self.types[n] == NodeType.JUNCTION and self.degree(n) == 2:
                (p,) = self.g.predecessors(n)
                (s,) = self.g.successors(n)
                self.g.remove_node(n)
                if not self.g.has_edge(p, s):
                    self.g.add_edge(p, s)
                if (n, s) in self.back_edges:
                    self.back_edges.discard((n, s))
                    self.back_edges.add((p, s))


def _labels(rng: np.random.Generator, n: int) -> list[int]:
    nums = rng.choice(np.arange(100, 1000), size=n, replace=False)
    return [int(x) for x in nums]


PREFIX = {NodeType.TANK: "TK", NodeType.VALVE: "XV", NodeType.PUMP: "P"}
INSTR_PREFIX = ("PI", "FI", "LI", "TI")


def build_graph(seed: int, level: int) -> _Builder:
    spec = LEVELS[level]
    rng = np.random.default_rng(seed)
    b = _Builder(rng, spec)
    n_src = int(rng.integers(spec.n_sources[0], spec.n_sources[1] + 1))
    for _ in range(n_src):
        s = b.new(NodeType.TANK, "source")
        depth = int(rng.integers(spec.branch_depth[0], spec.branch_depth[1] + 1))
        b.grow(s, depth)
    for _ in range(spec.n_cycles):
        b.add_cycle()
    for _ in range(spec.n_disconnected):
        s = b.new(NodeType.TANK, "source")
        g = b.gate()
        t = b.new(NodeType.TANK, "dest")
        b.g.add_edge(s, g)
        b.g.add_edge(g, t)
    b.contract_degree2_junctions()
    return b


def generate_scene(
    seed: int,
    level: int,
    render: RenderConfig | None = None,
    max_layout_tries: int = 25,
    layout_offset: int = 0,
) -> Scene:
    """Generate one validated-by-construction scene. Raises GenerationError if it cannot."""
    render = render or RenderConfig()
    spec = LEVELS[level]
    b = build_graph(seed, level)
    comps = [n for n in b.g.nodes if b.types[n] != NodeType.JUNCTION]
    if len(comps) > spec.max_components:
        raise GenerationError(f"too many components ({len(comps)})")
    rng = np.random.default_rng(derive_seed(seed, "attrs"))

    # states: choose a blocking fraction of gates
    gates = sorted(n for n in b.g.nodes if b.types[n] in GATE_STATES)
    frac = float(rng.uniform(*spec.blocking_fraction))
    n_block = int(round(frac * len(gates)))
    blocked = set(rng.choice(gates, size=n_block, replace=False).tolist()) if gates and n_block else set()

    # labels: random 3-digit tags so numbering never encodes topology
    order = sorted(comps)
    nums = _labels(rng, len(order) + 4)
    labels = {n: f"{PREFIX[b.types[n]]}-{nums[i]}" for i, n in enumerate(order)}

    canvas_w, canvas_h = render.canvas
    lat = Lattice(
        cols=canvas_w // render.grid, rows=(canvas_h - render.legend_height) // render.grid, grid=render.grid
    )
    edges = [(f"e{i}", u, v) for i, (u, v) in enumerate(sorted(b.g.edges))]

    last_err: Exception | None = None
    for attempt in range(layout_offset, layout_offset + max_layout_tries):
        layout_seed = derive_seed(seed, "layout", attempt)
        lrng = np.random.default_rng(layout_seed)
        try:
            lpos = place(b.g, b.types, b.back_edges, lat, lrng, spec.shuffle)
            nodes = [
                Node(
                    id=n,
                    type=b.types[n],
                    label=labels.get(n),
                    state=(GATE_STATES[b.types[n]][1] if n in blocked else GATE_STATES[b.types[n]][0])
                    if b.types[n] in GATE_STATES
                    else None,
                    pos=(lpos[n][0] * render.grid, lpos[n][1] * render.grid),
                )
                for n in sorted(b.g.nodes, key=lambda k: int(k[1:]))
            ]
            pipes, crossings = route_all(nodes, edges, lpos, lat, symbol_half_width=SYMBOL_HALF_WIDTH)
        except LayoutError as e:
            last_err = e
            continue
        distractors = _distractors(lrng, spec, nodes, pipes, render, nums[len(order) :])
        scene = Scene(
            scene_id="",
            seed=seed,
            layout_seed=layout_seed,
            nodes=nodes,
            pipes=pipes,
            crossings=crossings,
            distractors=distractors,
            render=render,
        )
        scene.difficulty = compute_difficulty(scene, level, b.back_edges)
        scene.scene_id = scene_hash(scene)
        return scene
    raise GenerationError(f"layout failed after {max_layout_tries} tries: {last_err}")


def _distractors(rng, spec: LevelSpec, nodes: list[Node], pipes, render: RenderConfig, nums: list[int]):
    """Instrument bubbles with a dashed signal line down to a gate actuator (never a pipe)."""
    lo, hi = spec.n_distractors
    k = int(rng.integers(lo, hi + 1)) if hi else 0
    if not k:
        return []
    gates = [n for n in nodes if n.type in GATE_STATES]
    out: list[Distractor] = []
    taken: list[tuple[int, int]] = []
    occupied = _occupied_boxes(nodes, pipes)
    for i in rng.permutation(len(gates)).tolist():
        if len(out) >= k:
            break
        gnode = gates[i]
        bx, by = gnode.pos[0], gnode.pos[1] - 80
        bubble_box = (bx - 26, by - 26, bx + 26, by + 26)
        line_box = (bx - 4, by + 22, bx + 4, gnode.pos[1] - 14)
        if by < 40 or any(_overlap(bubble_box, o) or _overlap(line_box, o) for o in occupied):
            continue
        if any(abs(bx - x) < 80 and abs(by - y) < 80 for x, y in taken):
            continue
        taken.append((bx, by))
        out.append(
            Distractor(
                id=f"d{len(out)}",
                label=f"{INSTR_PREFIX[int(rng.integers(len(INSTR_PREFIX)))]}-{nums[len(out)]}",
                pos=(bx, by),
                signal_to=(bx, gnode.pos[1] - 14),
            )
        )
        occupied.append(bubble_box)
    return out


def _overlap(a, b) -> bool:
    return not (a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1])


def _occupied_boxes(nodes: list[Node], pipes) -> list[tuple[int, int, int, int]]:
    boxes = []
    for n in nodes:
        if n.type == NodeType.JUNCTION:
            boxes.append((n.pos[0] - 10, n.pos[1] - 10, n.pos[0] + 10, n.pos[1] + 10))
        else:
            hw = SYMBOL_HALF_WIDTH[n.type]
            # symbol + label below, excluding the top area of the node's own actuator
            boxes.append((n.pos[0] - max(hw, 38), n.pos[1] - 10, n.pos[0] + max(hw, 38), n.pos[1] + 50))
            if n.type == NodeType.TANK:
                boxes.append((n.pos[0] - hw, n.pos[1] - 26, n.pos[0] + hw, n.pos[1]))
    for p in pipes:
        for a, b in zip(p.route, p.route[1:], strict=False):
            boxes.append((min(a[0], b[0]) - 6, min(a[1], b[1]) - 6, max(a[0], b[0]) + 6, max(a[1], b[1]) + 6))
    return boxes


def compute_difficulty(scene: Scene, level: int, back_edges=frozenset()) -> Difficulty:
    g = nx.DiGraph()
    g.add_nodes_from(n.id for n in scene.nodes)
    g.add_edges_from((p.src, p.dst) for p in scene.pipes)
    gates = scene.gates()
    try:
        depth = nx.dag_longest_path_length(g) if nx.is_directed_acyclic_graph(g) else -1
    except nx.NetworkXException:
        depth = -1
    if depth < 0:
        dag = g.copy()
        dag.remove_edges_from(back_edges)
        depth = nx.dag_longest_path_length(dag) if nx.is_directed_acyclic_graph(dag) else 0
    return Difficulty(
        level=level,
        n_components=sum(1 for n in scene.nodes if n.type != NodeType.JUNCTION),
        n_pipes=len(scene.pipes),
        n_gates=len(gates),
        n_blocking=sum(1 for n in gates if n.state in (GATE_STATES[n.type][1],)),
        n_junctions=sum(1 for n in scene.nodes if n.type == NodeType.JUNCTION),
        n_crossings=len(scene.crossings),
        n_distractors=len(scene.distractors),
        has_cycle=not nx.is_directed_acyclic_graph(g),
        max_depth=int(depth),
    )


def scene_hash(scene: Scene) -> str:
    payload = scene.model_dump_json(exclude={"scene_id"})
    return "sc_" + hashlib.sha256(payload.encode()).hexdigest()[:12]


# --------------------------------------------------------------------------- Directional Shortcut Challenge
# Opt-in generator for the supplementary challenge set (docs/challenge-direction.md, ADR-010). Nothing above this line
# calls it; the frozen benchmark and dev splits never reach this code.
#
# A scene is one or two independent subsystems ("bands"). Each band has
#   orient : flow direction of the band, E (left to right), W (right to left, mirrored), S (top to bottom) or
#            N (bottom to top; S and N are rotated layouts, labels stay upright to the right of each symbol);
#   fan    : "out" (one source tank branching to several destinations) or "in" (several sources merging into one
#            destination: the same graph with every pipe reversed), so "the lone tank is the source" is no cue;
#   shape  : "tree2" (tank-gate-junction, two gate-tank branches), "tree3" (three branches; horizontal bands only)
#            or "chain" (tank-gate-tank-gate-tank).
# Layout is the frozen layered placement on a (possibly transposed) band lattice, followed by a lattice transform
# (mirror / transpose) before routing, so the router enforces the same drawing conventions in every orientation.

CHALLENGE_SHAPES = ("tree2", "tree3", "chain")
CHALLENGE_FANS = ("out", "in")
CHALLENGE_P_PUMP = 0.35
CHALLENGE_P_BLOCK = 0.3


def parse_plan(plan: str) -> list[tuple[str, str, str]]:
    """'E/out/tree2 | W/in/chain' -> [("E","out","tree2"), ("W","in","chain")]."""
    bands = []
    for part in plan.split("|"):
        o, fan, shape = (x.strip() for x in part.strip().split("/"))
        if o not in ("E", "W", "N", "S") or fan not in CHALLENGE_FANS or shape not in CHALLENGE_SHAPES:
            raise ValueError(f"bad band spec {part!r}")
        if shape == "tree3" and o in ("N", "S"):
            raise ValueError("tree3 does not fit a vertical band")
        bands.append((o, fan, shape))
    if not 1 <= len(bands) <= 2:
        raise ValueError("a plan has one or two bands")
    return bands


def format_plan(bands: list[tuple[str, str, str]]) -> str:
    return " | ".join("/".join(b) for b in bands)


def _challenge_graph(seed: int, bands: list[tuple[str, str, str]]) -> tuple[_Builder, list[list[str]]]:
    """Logical graph of every band. Depends on (seed, fan, shape) only, never on orientation, so a re-oriented
    copy of a scene has the identical graph, labels and states (invariance pairs)."""
    rng = np.random.default_rng(derive_seed(seed, "challenge-graph"))
    b = _Builder(rng, LEVELS[1])
    members: list[list[str]] = []
    for _o, fan, shape in bands:
        start = b.counter

        def gate() -> str:
            return b.new(NodeType.PUMP if rng.random() < CHALLENGE_P_PUMP else NodeType.VALVE)

        src = b.new(NodeType.TANK, "source")
        g0 = gate()
        b.g.add_edge(src, g0)
        if shape == "chain":
            mid = b.new(NodeType.TANK, "buffer")
            b.g.add_edge(g0, mid)
            g1 = gate()
            b.g.add_edge(mid, g1)
            b.g.add_edge(g1, b.new(NodeType.TANK, "dest"))
        else:
            j = b.new(NodeType.JUNCTION)
            b.g.add_edge(g0, j)
            for _ in range(3 if shape == "tree3" else 2):
                gi = gate()
                b.g.add_edge(j, gi)
                b.g.add_edge(gi, b.new(NodeType.TANK, "dest"))
        ids = [f"n{i}" for i in range(start, b.counter)]
        if fan == "in":
            rev = [(u, v) for u, v in b.g.edges if u in ids]
            b.g.remove_edges_from(rev)
            b.g.add_edges_from((v, u) for u, v in rev)
            for n in ids:
                b.role[n] = {"source": "dest", "dest": "source"}.get(b.role[n], b.role[n])
        members.append(ids)
    return b, members


def _band_positions(
    sub: nx.DiGraph,
    types: dict[str, NodeType],
    orient: str,
    x_off: int,
    band_cols: int,
    lat: Lattice,
    rng: np.random.Generator,
    shuffle: float,
) -> dict[str, tuple[int, int]]:
    """Layered placement in the band's own frame, then the orientation's lattice transform."""
    if orient in ("E", "W"):
        vl = Lattice(cols=band_cols, rows=lat.rows, grid=lat.grid)
        p = place(sub, types, set(), vl, rng, shuffle)
        if orient == "E":
            return {n: (x_off + c, r) for n, (c, r) in p.items()}
        return {n: (x_off + band_cols - c, r) for n, (c, r) in p.items()}  # mirror
    vl = Lattice(cols=lat.rows, rows=band_cols, grid=lat.grid)
    p = place(sub, types, set(), vl, rng, shuffle, footprint=FOOTPRINT_V)
    if orient == "S":
        return {n: (x_off + r, c) for n, (c, r) in p.items()}  # transpose: layers run downwards
    return {n: (x_off + r, lat.rows - c) for n, (c, r) in p.items()}  # transpose + flip: layers run upwards


def generate_challenge_scene(
    seed: int,
    plan: str,
    render: RenderConfig | None = None,
    max_layout_tries: int = 25,
    layout_offset: int = 0,
    level: int = 2,
    shuffle: float = 2.0,
    max_crossings: int = 0,
) -> Scene:
    """Directional Shortcut Challenge scene (opt-in; ADR-010). Raises GenerationError if it cannot be laid out.

    Layout attempts whose routing needs more than ``max_crossings`` crossings are discarded: the challenge isolates
    direction reading, and the router's self-crossing detours (audit m8) only add clutter."""
    render = render or RenderConfig()
    bands = parse_plan(plan)
    b, members = _challenge_graph(seed, bands)
    comps = [n for n in b.g.nodes if b.types[n] != NodeType.JUNCTION]
    rng = np.random.default_rng(derive_seed(seed, "challenge-attrs"))
    gates = sorted((n for n in b.g.nodes if b.types[n] in GATE_STATES), key=lambda k: int(k[1:]))
    blocked = {n for n in gates if rng.random() < CHALLENGE_P_BLOCK}
    order = sorted(comps, key=lambda k: int(k[1:]))
    nums = _labels(rng, len(order))
    labels = {n: f"{PREFIX[b.types[n]]}-{nums[i]}" for i, n in enumerate(order)}

    canvas_w, canvas_h = render.canvas
    lat = Lattice(
        cols=canvas_w // render.grid, rows=(canvas_h - render.legend_height) // render.grid, grid=render.grid
    )
    band_cols = lat.cols // len(bands)
    orient = {n: o for (o, _f, _s), ids in zip(bands, members, strict=True) for n in ids}
    edges = [
        (f"e{i}", u, v)
        for i, (u, v) in enumerate(sorted(b.g.edges, key=lambda e: (int(e[0][1:]), int(e[1][1:]))))
    ]
    last_err: Exception | None = None
    for attempt in range(layout_offset, layout_offset + max_layout_tries):
        layout_seed = derive_seed(seed, "challenge-layout", plan, attempt)
        lrng = np.random.default_rng(layout_seed)
        try:
            lpos: dict[str, tuple[int, int]] = {}
            for k, ((o, _f, _s), ids) in enumerate(zip(bands, members, strict=True)):
                sub = b.g.subgraph(ids).copy()
                lpos.update(_band_positions(sub, b.types, o, k * band_cols, band_cols, lat, lrng, shuffle))
            nodes = [
                Node(
                    id=n,
                    type=b.types[n],
                    label=labels.get(n),
                    state=(GATE_STATES[b.types[n]][1] if n in blocked else GATE_STATES[b.types[n]][0])
                    if b.types[n] in GATE_STATES
                    else None,
                    pos=(lpos[n][0] * render.grid, lpos[n][1] * render.grid),
                    orient=orient[n] if b.types[n] != NodeType.JUNCTION else None,
                )
                for n in sorted(b.g.nodes, key=lambda k: int(k[1:]))
            ]
            pipes, crossings = route_all(
                nodes,
                edges,
                lpos,
                lat,
                symbol_half_width=SYMBOL_HALF_WIDTH,
                orient={n.id: n.orient for n in nodes if n.orient},
                symbol_half_height=SYMBOL_HALF_HEIGHT_V,
            )
            if len(crossings) > max_crossings:
                raise LayoutError(f"{len(crossings)} crossings > {max_crossings}")
        except LayoutError as e:
            last_err = e
            continue
        scene = Scene(
            scene_id="",
            seed=seed,
            layout_seed=layout_seed,
            nodes=nodes,
            pipes=pipes,
            crossings=crossings,
            distractors=[],
            render=render,
            layout_plan=format_plan(bands),
        )
        scene.difficulty = compute_difficulty(scene, level, b.back_edges)
        scene.scene_id = scene_hash(scene)
        return scene
    raise GenerationError(f"challenge layout failed after {max_layout_tries} tries: {last_err}")


__all__ = [
    "FOOTPRINT",
    "LEVELS",
    "GenerationError",
    "derive_seed",
    "generate_challenge_scene",
    "generate_scene",
    "parse_plan",
    "scene_hash",
]
