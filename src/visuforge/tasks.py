"""Question enumeration, trap tagging and deterministic, balanced selection.

Trap taxonomy (each tag is computed, never hand-assigned):
* crossing_as_junction - answer flips if unconnected crossings are read as joints
* ignore_direction     - answer flips if arrowheads are ignored
* ignore_state         - answer flips if closed valves / stopped pumps are read as passing
* proximity            - FLOW=no although the two tanks are drawn close together
* disconnected         - endpoints lie in different drawn subsystems
"""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass, field

import networkx as nx
import numpy as np

from visuforge.generate import derive_seed
from visuforge.questions import ANSWER_TYPE, COUNT_TARGETS, Answer, Family, QuestionSpec, canonical
from visuforge.scene import GATE_STATES, NodeType, Scene
from visuforge.solvers import primary

PROXIMITY_PX = 260


@dataclass
class Candidate:
    spec: QuestionSpec
    answer: Answer
    traps: list[str] = field(default_factory=list)
    misread_answers: dict[str, Answer | None] = field(default_factory=dict)
    match: dict | None = None  # {"group_id", "operator", "role": trap|control} for matched trap-control pairs


def enumerate_candidates(scene: Scene, families: list[Family]) -> list[Candidate]:
    tanks = sorted(n.label for n in scene.tanks())  # type: ignore[type-var]
    valves = sorted(n.label for n in scene.nodes if n.type == NodeType.VALVE)  # type: ignore[type-var]
    und = nx.Graph()
    und.add_nodes_from(n.id for n in scene.nodes)
    und.add_edges_from((p.src, p.dst) for p in scene.pipes)
    comp = {n: i for i, c in enumerate(nx.connected_components(und)) for n in c}
    specs: list[QuestionSpec] = []
    for f in families:
        if f == Family.COUNT:
            present = {n.type for n in scene.nodes}
            for t in COUNT_TARGETS:
                if "pump" in t and NodeType.PUMP not in present:
                    continue
                specs.append(QuestionSpec(family=f, target=t))
        elif f == Family.REACH:
            specs += [QuestionSpec(family=f, src=a) for a in tanks if _has_out(scene, a)]
        elif f == Family.ISOLATION:
            specs += [
                QuestionSpec(family=f, src=a, gate=v) for a in tanks if _has_out(scene, a) for v in valves
            ]
        else:
            specs += [
                QuestionSpec(family=f, src=a, dst=b)
                for a in tanks
                for b in tanks
                if a != b and _has_out(scene, a) and _has_in(scene, b)
            ]
    out: list[Candidate] = []
    for q in specs:
        ans = primary.solve(scene, q)
        if ans is None:
            continue
        if q.family == Family.BOTTLENECK and not _has_decoy_valve(scene, q, ans):
            continue  # otherwise "the only open valve on the route" answers it without cut reasoning
        if q.family == Family.ISOLATION:
            gate = scene.by_label(q.gate)
            if gate.state != GATE_STATES[gate.type][0]:
                continue  # only ask about currently-open valves
        atype = ANSWER_TYPE[q.family]
        c = Candidate(q, canonical(ans, atype))
        if q.family != Family.COUNT:
            for m in primary.MISREADINGS:
                ma = primary.solve(scene, q, misreading=m)
                ma = canonical(ma, atype) if ma is not None else None
                c.misread_answers[m] = ma
                if (
                    ma is not None and ma != c.answer
                ):  # a trap needs a specific wrong answer, not an ill-posed one
                    c.traps.append(m)
        if q.family == Family.FLOW and q.src and q.dst:
            a, b = scene.by_label(q.src), scene.by_label(q.dst)
            if not c.answer and math.dist(a.pos, b.pos) < PROXIMITY_PX:
                c.traps.append("proximity")
            if comp[a.id] != comp[b.id]:
                c.traps.append("disconnected")
        out.append(c)
    return out


def _has_decoy_valve(scene: Scene, q: QuestionSpec, answer) -> bool:
    """True if some open valve other than the answer lies on a flowing route from src to dst."""
    g = primary.flow_graph(scene)
    s, t = scene.by_label(q.src).id, scene.by_label(q.dst).id
    on_routes = (nx.descendants(g, s) | {s}) & (nx.ancestors(g, t) | {t})
    if not any(scene.node(n).type == NodeType.VALVE and scene.node(n).label != answer for n in on_routes):
        on_routes = nx.descendants(g, s)  # fall back: a decoy open valve reachable from the source
    return any(
        scene.node(n).type == NodeType.VALVE
        and scene.node(n).state.value == "open"
        and scene.node(n).label != answer
        for n in on_routes
    )


def _gate_distance(scene: Scene, c: Candidate) -> int:
    """Pipe hops from the source tank to the valve in an isolation question (0 for other families)."""
    if c.spec.family != Family.ISOLATION:
        return 0
    g = nx.DiGraph((p.src, p.dst) for p in scene.pipes)
    try:
        return nx.shortest_path_length(g, scene.by_label(c.spec.src).id, scene.by_label(c.spec.gate).id)
    except (nx.NetworkXNoPath, nx.NodeNotFound):
        return 99


def _has_out(scene: Scene, label: str) -> bool:
    nid = scene.by_label(label).id
    return any(p.src == nid for p in scene.pipes)


def _has_in(scene: Scene, label: str) -> bool:
    nid = scene.by_label(label).id
    return any(p.dst == nid for p in scene.pipes)


class Balancer:
    """Deterministic quota tracker so the dataset is balanced across answers and trap status."""

    def __init__(self) -> None:
        self.flow_yes = 0
        self.flow_no = 0
        self.trap = 0
        self.control = 0
        self.empty_sets = 0
        self.nonempty_sets = 0
        self.family_counts: dict[Family, int] = {}
        self.trap_types: dict[str, int] = {}
        self.match_counts: dict[str, int] = {}
        self.match_family_counts: dict[Family, int] = {}

    def record_matched(self, c: Candidate) -> None:
        """Keep global answer/family counters honest for items added by the matched slot."""
        f = c.spec.family
        self.family_counts[f] = self.family_counts.get(f, 0) + 1
        if f == Family.FLOW:
            if c.answer:
                self.flow_yes += 1
            else:
                self.flow_no += 1
        if f in (Family.REACH, Family.ISOLATION):
            if len(c.answer) == 0:  # type: ignore[arg-type]
                self.empty_sets += 1
            else:
                self.nonempty_sets += 1
        for t in c.traps:
            self.trap_types[t] = self.trap_types.get(t, 0) + 1

    def pick(self, family: Family, cands: list[Candidate], rng: np.random.Generator) -> Candidate | None:
        if not cands:
            return None
        pool = cands
        # Balance order: (1) trap vs control, (2) answer distribution, (3) trap *type*.
        # Answer balance comes before trap type so that no constant-answer strategy can exploit the benchmark.
        # FLOW: every misreading only *adds* connectivity, so flow traps are always "no". Balancing trap
        # status first would skew flow answers towards "no"; for FLOW the yes/no balance therefore wins,
        # and flow traps enter the trap analysis only through within-scene matched groups (ADR-008).
        if family == Family.FLOW:
            want_yes = self.flow_yes <= self.flow_no
            pool = [c for c in pool if bool(c.answer) == want_yes] or pool
        if family != Family.COUNT:
            want_trap = self.trap <= self.control
            pool = [c for c in pool if bool(c.traps) == want_trap] or pool
        if family in (Family.REACH, Family.ISOLATION):
            want_empty = self.empty_sets * 2 < self.nonempty_sets
            pool = [c for c in pool if (len(c.answer) == 0) == want_empty] or pool  # type: ignore[arg-type]
        if family != Family.COUNT and any(c.traps for c in pool):
            present = sorted({t for c in pool for t in c.traps}, key=lambda t: (self.trap_types.get(t, 0), t))
            pool = [c for c in pool if present[0] in c.traps]
        c = pool[int(rng.integers(len(pool)))]
        self.family_counts[family] = self.family_counts.get(family, 0) + 1
        if family == Family.FLOW:
            if c.answer:
                self.flow_yes += 1
            else:
                self.flow_no += 1
        if family in (Family.REACH, Family.ISOLATION):
            if len(c.answer) == 0:  # type: ignore[arg-type]
                self.empty_sets += 1
            else:
                self.nonempty_sets += 1
        if family != Family.COUNT:
            if c.traps:
                self.trap += 1
                for t in c.traps:
                    self.trap_types[t] = self.trap_types.get(t, 0) + 1
            else:
                self.control += 1
        return c


MATCH_OPERATORS = ("crossing_as_junction", "ignore_direction", "ignore_state")
MATCH_FAMILIES = (Family.FLOW, Family.REACH, Family.ISOLATION, Family.ROUTE)


def _size(c: Candidate) -> int:
    a = c.answer
    if isinstance(a, tuple):
        return len(a)
    return int(bool(a)) if isinstance(a, bool) else 0


def find_matched_pair(
    scene: Scene, cands: list[Candidate], balancer: Balancer, taken: set
) -> list[Candidate] | None:
    """Within-scene matched trap-control pair for one misreading operator M.

    trap:    M flips its answer.
    control: same scene (identical image, graph size, level), same family, M does NOT flip its answer, and its
             trap tags equal the trap's tags minus M exactly, so M is the only difference in misreading exposure.
             FLOW controls must also have the same answer as the trap (flow traps are always "no").
    Among valid controls prefer: similar answer size, similar source-to-valve distance (isolation), same source tank.
    The operator / family least represented so far is tried first (deterministic).
    """
    ops = sorted(MATCH_OPERATORS, key=lambda m: (balancer.match_counts.get(m, 0), m))
    fams = sorted(MATCH_FAMILIES, key=lambda f: (balancer.match_family_counts.get(f, 0), f.value))
    for m in ops:
        for fam in fams:
            pool = [c for c in cands if c.spec.family == fam and c.spec not in taken]
            best = None
            for t in pool:
                if m not in t.traps:
                    continue
                others = set(t.traps) - {m}
                for c in pool:
                    if c is t or m in c.traps or set(c.traps) != others:  # exact: only M differs
                        continue
                    if fam == Family.FLOW and c.answer != t.answer:
                        continue
                    score = (
                        abs(_size(t) - _size(c)),
                        abs(_gate_distance(scene, t) - _gate_distance(scene, c)),
                        0 if t.spec.src == c.spec.src else 1,
                        t.spec.model_dump_json(),
                        c.spec.model_dump_json(),
                    )
                    if best is None or score < best[0]:
                        best = (score, t, c)
            if best is not None:
                _, t, c = best
                gid = (
                    "mg_"
                    + hashlib.sha256(
                        f"{scene.scene_id}|{m}|{t.spec.model_dump_json()}|{c.spec.model_dump_json()}".encode()
                    ).hexdigest()[:12]
                )
                t.match = {"group_id": gid, "operator": m, "role": "trap"}
                c.match = {"group_id": gid, "operator": m, "role": "control"}
                balancer.match_counts[m] = balancer.match_counts.get(m, 0) + 1
                balancer.match_family_counts[fam] = balancer.match_family_counts.get(fam, 0) + 1
                return [t, c]
    return None


def select_tasks(
    scene: Scene, families: list[Family], per_scene: int, balancer: Balancer, matched_slot: bool = False
) -> list[Candidate]:
    rng = np.random.default_rng(derive_seed(scene.seed, "tasks", scene.scene_id))
    cands = enumerate_candidates(scene, families)
    by_family: dict[Family, list[Candidate]] = {}
    for c in cands:
        by_family.setdefault(c.spec.family, []).append(c)
    tie = rng.permutation(len(families)).tolist()
    # least-represented families first, so rare families (route, bottleneck) are not starved
    order = sorted(
        (f for f in families if by_family.get(f)),
        key=lambda f: (balancer.family_counts.get(f, 0), tie[families.index(f)]),
    )
    chosen: list[Candidate] = []
    for f in order:
        if len(chosen) >= per_scene:
            break
        c = balancer.pick(f, by_family.get(f, []), rng)
        if c is not None:
            chosen.append(c)
    if matched_slot:
        taken = {c.spec for c in chosen}
        pair = find_matched_pair(scene, cands, balancer, taken)
        if pair is not None:
            for c in pair:
                balancer.record_matched(c)
            chosen.extend(pair)
            # flow traps (and their matched controls) are always "no"; restore the global yes/no balance with
            # genuine "yes" flow questions on the same image, preferring untagged ones
            if pair[0].spec.family == Family.FLOW:
                taken = {c.spec for c in chosen}
                yes = sorted(
                    (
                        c
                        for c in cands
                        if c.spec.family == Family.FLOW and c.answer is True and c.spec not in taken
                    ),
                    key=lambda c: (len(c.traps), c.spec.model_dump_json()),
                )
                need = max(0, balancer.flow_no - balancer.flow_yes)
                for c in yes[: min(3, need)]:
                    balancer.record_matched(c)
                    chosen.append(c)
    return chosen


# --------------------------------------------------------------------------- Directional Shortcut Challenge (ADR-010)
# Opt-in task selection for the supplementary challenge set. The frozen benchmark never calls anything below.
#
# Direction-sensitive core: for each band (subsystem) one *reverse pair* of flow questions on the same image,
# flow(A, B) = yes and flow(B, A) = no, where every gate on the A-B route passes. Any reader that ignores arrowheads
# (undirected, a fixed layout prior in any orientation, a constant answer) gives both members the same answer or
# follows a layout that runs one way in half of the bands and the other way in the other half.
#
# Extra tag ``reverse_direction``: the answer changes if every pipe's arrow is reversed. Under ``ignore_direction``
# flow answers can only gain connectivity, so ignore_direction-tagged flow items are always "no"; reverse_direction
# also tags the "yes" twin, which keeps the direction-sensitive subset balanced.

CHALLENGE_COUNT_ORDER = (
    "tanks",
    "closed_valves",
    "open_valves",
    "junctions",
    "running_pumps",
    "stopped_pumps",
)


def reversed_scene(scene: Scene) -> Scene:
    """Same scene with every pipe's direction reversed (used only to compute the reverse_direction tag)."""
    s = scene.model_copy(deep=True)
    s.pipes = [p.model_copy(update={"src": p.dst, "dst": p.src}) for p in scene.pipes]
    return s


def challenge_candidate(scene: Scene, spec: QuestionSpec) -> Candidate | None:
    ans = primary.solve(scene, spec)
    if ans is None:
        return None
    atype = ANSWER_TYPE[spec.family]
    c = Candidate(spec, canonical(ans, atype))
    if spec.family == Family.COUNT:
        return c
    for m in primary.MISREADINGS:
        ma = primary.solve(scene, spec, misreading=m)
        ma = canonical(ma, atype) if ma is not None else None
        c.misread_answers[m] = ma
        if ma is not None and ma != c.answer:
            c.traps.append(m)
    ra = primary.solve(reversed_scene(scene), spec)
    ra = canonical(ra, atype) if ra is not None else None
    c.misread_answers["reverse_direction"] = ra
    if ra is not None and ra != c.answer:
        c.traps.append("reverse_direction")
    return c


def challenge_band(scene: Scene, node_id: str) -> int:
    """Band index of a node: 0 for single-band plans, else 0 = left half, 1 = right half."""
    plan = scene.layout_plan or ""
    if "|" not in plan:
        return 0
    return int(scene.node(node_id).pos[0] >= scene.render.canvas[0] / 2)


def challenge_band_specs(scene: Scene) -> list[tuple[str, str, str]]:
    from visuforge.generate import parse_plan

    return parse_plan(scene.layout_plan or "")


def flowing_pairs(scene: Scene, band: int) -> list[tuple[str, str]]:
    """Ordered tank pairs (A, B) in one band with flow(A, B) = yes; sorted for determinism."""
    tanks = sorted(
        (n for n in scene.tanks() if challenge_band(scene, n.id) == band), key=lambda n: n.label or ""
    )
    out = []
    for a in tanks:
        for b in tanks:
            if a.id != b.id and primary.solve(
                scene, QuestionSpec(family=Family.FLOW, src=a.label, dst=b.label)
            ):
                out.append((a.label, b.label))
    return out  # type: ignore[return-value]


@dataclass
class ChallengeBalance:
    reach_sizes: dict[int, int] = field(default_factory=dict)
    count_next: int = 0


def select_challenge_tasks(scene: Scene, bal: ChallengeBalance) -> list[tuple[Candidate, dict]] | None:
    """Reverse pair per band + one reach_set + one scoped count. None if a band has no flowing tank pair."""
    rng = np.random.default_rng(derive_seed(scene.seed, "challenge-tasks", scene.scene_id))
    bands = challenge_band_specs(scene)
    out: list[tuple[Candidate, dict]] = []
    for k, (o, fan, shape) in enumerate(bands):
        pairs = flowing_pairs(scene, k)
        if not pairs:
            return None
        a, b = pairs[int(rng.integers(len(pairs)))]
        gid = "rv_" + hashlib.sha256(f"{scene.scene_id}|{a}|{b}".encode()).hexdigest()[:12]
        for role, (x, y) in (("forward", (a, b)), ("backward", (b, a))):
            c = challenge_candidate(scene, QuestionSpec(family=Family.FLOW, src=x, dst=y))
            if c is None or "reverse_direction" not in c.traps:
                return None
            out.append(
                (
                    c,
                    {
                        "reverse_pair": gid,
                        "role": role,
                        "band": k,
                        "band_orient": o,
                        "band_fan": fan,
                        "shape": shape,
                    },
                )
            )
    # reach_set: balance answer sizes 0 / 1 / 2+, prefer direction-sensitive candidates
    reach = [
        c
        for c in (
            challenge_candidate(scene, QuestionSpec(family=Family.REACH, src=n.label)) for n in scene.tanks()
        )
        if c is not None
    ]
    reach.sort(key=lambda c: c.spec.src or "")
    if reach:

        def size(c: Candidate) -> int:
            return min(len(c.answer), 2)  # type: ignore[arg-type]

        want = min((0, 1, 2), key=lambda s: (bal.reach_sizes.get(s, 0), s))
        pool = [c for c in reach if size(c) == want] or reach
        pool = [c for c in pool if "reverse_direction" in c.traps or "ignore_direction" in c.traps] or pool
        c = pool[int(rng.integers(len(pool)))]
        bal.reach_sizes[size(c)] = bal.reach_sizes.get(size(c), 0) + 1
        k = challenge_band(scene, scene.by_label(c.spec.src).id)
        o, fan, shape = bands[k]
        out.append((c, {"band": k, "band_orient": o, "band_fan": fan, "shape": shape}))
    # count with the scoped "c1" wording (excludes the legend), rotating through targets present in the image
    present = {n.type for n in scene.nodes}
    for i in range(len(CHALLENGE_COUNT_ORDER)):
        t = CHALLENGE_COUNT_ORDER[(bal.count_next + i) % len(CHALLENGE_COUNT_ORDER)]
        if "pump" in t and NodeType.PUMP not in present:
            continue
        bal.count_next = (bal.count_next + i + 1) % len(CHALLENGE_COUNT_ORDER)
        c = challenge_candidate(scene, QuestionSpec(family=Family.COUNT, target=t, template="c1"))
        if c is not None:
            out.append((c, {}))
        break
    return out
