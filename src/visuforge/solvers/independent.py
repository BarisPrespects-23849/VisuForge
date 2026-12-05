"""Solver B: independent answers computed on the graph *reconstructed from the rendered SVG*.

Independence contract (enforced by tests/unit/test_independence.py):
* never imports networkx, visuforge.scene, visuforge.generate or visuforge.solvers.primary;
* different input (ReconGraph built from drawn geometry, not the generator's Scene);
* different algorithms (bitset transitive closure, explicit DFS enumeration, brute-force cuts).
"""

from __future__ import annotations

from visuforge.questions import Answer, Family, QuestionSpec
from visuforge.reconstruct import ReconGraph

_PASS = {"valve": "open", "pump": "running"}


class _Index:
    def __init__(self, rg: ReconGraph, force_closed: str | None = None):
        self.rg = rg
        self.keys = sorted(rg.nodes)
        self.idx = {k: i for i, k in enumerate(self.keys)}
        self.force_closed = force_closed
        n = len(self.keys)
        self.adj = [0] * n  # bitsets
        self.succ: list[list[int]] = [[] for _ in range(n)]
        for u, v in sorted(rg.edges):
            if self.passes(u):
                self.adj[self.idx[u]] |= 1 << self.idx[v]
                self.succ[self.idx[u]].append(self.idx[v])

    def passes(self, key: str) -> bool:
        if key == self.force_closed:
            return False
        node = self.rg.nodes[key]
        need = _PASS.get(node.kind)
        return need is None or node.state == need

    def closure(self) -> list[int]:
        """Warshall transitive closure over bitsets: R[i] has bit j iff j reachable from i."""
        r = list(self.adj)
        n = len(r)
        for k in range(n):
            bk = 1 << k
            rk = r[k]
            for i in range(n):
                if r[i] & bk:
                    r[i] |= rk
        return r

    def reach(self, key: str) -> set[str]:
        bits = self.closure()[self.idx[key]]
        return {k for k, i in self.idx.items() if bits >> i & 1}

    def simple_paths(self, s: str, t: str, limit: int = 2) -> list[list[str]]:
        out: list[list[str]] = []
        si, ti = self.idx[s], self.idx[t]
        stack: list[tuple[int, list[int]]] = [(si, [si])]
        while stack and len(out) < limit:
            v, path = stack.pop()
            if v == ti:
                out.append([self.keys[i] for i in path])
                continue
            for w in reversed(self.succ[v]):
                if w not in path:
                    stack.append((w, [*path, w]))
        return out


def solve(rg: ReconGraph, q: QuestionSpec) -> Answer | None:
    f = q.family
    if f == Family.COUNT:
        return _count(rg, q.target or "")
    ix = _Index(rg)
    if f == Family.FLOW:
        return q.dst in ix.reach(q.src)  # type: ignore[arg-type]
    if f == Family.REACH:
        return tuple(sorted(k for k in ix.reach(q.src) if rg.nodes[k].kind == "tank" and k != q.src))  # type: ignore[arg-type]
    if f == Family.ROUTE:
        paths = ix.simple_paths(q.src, q.dst)  # type: ignore[arg-type]
        if len(paths) != 1:
            return None
        return tuple(k for k in paths[0] if rg.nodes[k].kind in _PASS)
    if f == Family.BOTTLENECK:
        if q.dst not in ix.reach(q.src):  # type: ignore[arg-type]
            return None
        cuts = []
        for k, node in sorted(rg.nodes.items()):
            if node.kind == "valve" and node.state == "open":
                if q.dst not in _Index(rg, force_closed=k).reach(q.src):  # type: ignore[arg-type]
                    cuts.append(k)
        return cuts[0] if len(cuts) == 1 else None
    if f == Family.ISOLATION:
        before = ix.reach(q.src)  # type: ignore[arg-type]
        after = _Index(rg, force_closed=q.gate).reach(q.src)  # type: ignore[arg-type]
        return tuple(sorted(k for k in before - after if rg.nodes[k].kind == "tank" and k != q.src))
    raise ValueError(f)


def _count(rg: ReconGraph, target: str) -> int:
    kind, _, state = {
        "closed_valves": ("valve", "", "closed"),
        "open_valves": ("valve", "", "open"),
        "stopped_pumps": ("pump", "", "stopped"),
        "running_pumps": ("pump", "", "running"),
        "tanks": ("tank", "", None),
        "junctions": ("junction", "", None),
    }[target]
    return sum(1 for n in rg.nodes.values() if n.kind == kind and (state is None or n.state == state))
