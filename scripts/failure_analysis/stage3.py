"""Stage 3 (exploratory, added after reading model reasoning): single-element misreadings, drawn-connection check,
and a heuristic check of component states asserted in the model's reasoning text."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import networkx as nx

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _paths import ROOT, WORK  # noqa: E402

from visuforge.scene import NodeType, State  # noqa: E402
from visuforge.shortcuts.baselines import load_dataset, solve_on_graph  # noqa: E402

OPEN_LIKE = {State.OPEN, State.RUNNING}


def graph(sc, flip_gate=None, rev_pipe=None, closed_extra=None):
    nodes = {n.id: n for n in sc.nodes}

    def passes(nid):
        if nid == closed_extra:
            return False
        n = nodes[nid]
        if n.type not in (NodeType.VALVE, NodeType.PUMP):
            return True
        ok = n.state in OPEN_LIKE
        return (not ok) if nid == flip_gate else ok

    g = nx.DiGraph()
    g.add_nodes_from(nodes)
    for p in sc.pipes:
        u, v = (p.dst, p.src) if p.id == rev_pipe else (p.src, p.dst)
        if u != v and passes(u):
            g.add_edge(u, v)
    return g


def eq(a, b, atype):
    if b is None or b == "N/A":
        return False
    if atype == "label_set":
        return isinstance(a, list) and isinstance(b, list) and sorted(a) == sorted(b)
    return a == b


def count_with_flip(sc, target, gid):
    want = {"open_valves": (NodeType.VALVE, True), "closed_valves": (NodeType.VALVE, False),
            "running_pumps": (NodeType.PUMP, True), "stopped_pumps": (NodeType.PUMP, False)}.get(target)
    if want is None:
        return None
    c = 0
    for n in sc.nodes:
        if n.type != want[0]:
            continue
        ok = n.state in OPEN_LIKE
        if n.id == gid:
            ok = not ok
        c += ok == want[1]
    return c


POS = {"open", "opened", "outlined", "hollow", "running"}
NEG = {"closed", "solid", "filled", "stopped"}
PRE = re.compile(r"\b(open|closed|running|stopped)\W{0,4}(?:valve|pump)\W{0,4}$", re.I)
SUF = re.compile(r"^\W{0,6}(?:\(|:|,)?\W{0,3}(?:which\s+)?(?:is|are)?\s*(?:currently\s+|also\s+|now\s+)?\W{0,3}"
                 r"(open|opened|closed|running|stopped|solid|outlined|hollow|filled)\b", re.I)
LABEL = re.compile(r"\b(XV|P)-\d{3}\b")


def reasoning_state_claims(text, sc, exclude=None):
    """Heuristic, tight: a state is attributed to a gate label only when a state word stands immediately before
    ('closed valve XV-123') or immediately after it ('XV-123 is closed', 'XV-123: Open (outlined)', 'XV-123 (closed)').
    Returns [(label, claimed_passes, true_passes)], first claim per label; the isolation question's gate is skipped."""
    out = []
    if not text:
        return out
    t = text.replace("*", "")
    for m in LABEL.finditer(t):
        lab = m.group(0)
        if lab == exclude:
            continue
        words = []
        pm = PRE.search(t[max(0, m.start() - 30):m.start()])
        if pm:
            words.append(pm.group(1).lower())
        sm = SUF.search(t[m.end():m.end() + 40])
        if sm:
            words.append(sm.group(1).lower())
        if not words:
            continue
        pol = {w in POS for w in words}
        if len(pol) != 1:
            continue
        try:
            n = sc.by_label(lab)
        except Exception:
            continue
        if n.type not in (NodeType.VALVE, NodeType.PUMP):
            continue
        if n.type == NodeType.PUMP and words == ["filled"]:
            continue
        out.append((lab, pol.pop(), n.state in OPEN_LIKE))
    seen, uniq = set(), []
    for c in out:
        if c[0] not in seen:
            seen.add(c[0])
            uniq.append(c)
    return uniq


def main():
    d = json.loads((WORK / "fa_cat.json").read_text())
    dss = {"image": load_dataset(ROOT / "outputs/benchmark"), "text_only": None,
           "challenge": load_dataset(ROOT / "outputs/challenge_direction")}
    dss["text_only"] = dss["image"]
    for key in ("image", "challenge", "text_only"):
        ds = dss[key]
        tasks = {t.task_id: t for t in ds.tasks}
        for r in d[key]:
            t = tasks[r["task_id"]]
            sc = ds.scenes[t.scene_id]
            gates = [n for n in sc.nodes if n.type in (NodeType.VALVE, NodeType.PUMP)]
            iso_gate = t.spec.gate if r["family"] == "isolation" else None
            claims = reasoning_state_claims(r["raw_text"], sc, exclude=iso_gate)
            r["reasoning_chars_before_final"] = len((r["raw_text"] or "").split("FINAL")[0].strip())
            r["reasoning_state_claims"] = len(claims)
            r["reasoning_state_misstatements"] = [
                {"label": c[0], "claimed": "passes" if c[1] else "blocks", "drawn": "passes" if c[2] else "blocks"}
                for c in claims if c[1] != c[2]]
            if r["correct"] or key == "text_only":
                continue
            atype = r["answer_type"]
            flips, revs = [], []
            for gnode in gates:
                if gnode.label == iso_gate:
                    continue
                if r["family"] == "count":
                    a = count_with_flip(sc, t.spec.target, gnode.id)
                else:
                    a = solve_on_graph(sc, t.spec, lambda ce, gid=gnode.id: graph(sc, flip_gate=gid, closed_extra=ce))
                if eq(r["parsed"], a, atype):
                    flips.append(f"{gnode.label}:{'open->closed' if gnode.state in OPEN_LIKE else 'closed->open'}")
            if r["family"] != "count":
                for p in sc.pipes:
                    a = solve_on_graph(sc, t.spec, lambda ce, pid=p.id: graph(sc, rev_pipe=pid, closed_extra=ce))
                    if eq(r["parsed"], a, atype):
                        revs.append(p.id)
            r["single_gate_flips_matching"] = flips
            r["single_pipe_reversals_matching"] = len(revs)
            # drawn-connection check: tanks in the answer with no drawn line to the source
            r["answer_tanks_without_drawn_connection"] = []
            if r["family"] in ("reach_set", "isolation") and t.spec.src:
                ug = nx.Graph()
                ug.add_nodes_from(n.id for n in sc.nodes)
                ug.add_edges_from((p.src, p.dst) for p in sc.pipes)
                pipes = {p.id: p for p in sc.pipes}
                for c in sc.crossings:  # crossings counted as connections too (most permissive reading)
                    a_, b_ = pipes[c.pipes[0]], pipes[c.pipes[1]]
                    ug.add_edges_from([(a_.src, b_.dst), (b_.src, a_.dst)])
                comp = nx.node_connected_component(ug, sc.by_label(t.spec.src).id)
                r["answer_tanks_without_drawn_connection"] = sorted(
                    x for x in r["parsed"] if sc.by_label(x).id not in comp)
            cons = set(r["categories_consistent"])
            if flips:
                cons.add("single_gate_state_flip")
            if r["single_pipe_reversals_matching"] and key == "challenge":
                cons.add("single_arrow_reversal")
            if r["answer_tanks_without_drawn_connection"]:
                cons.add("connection_not_drawn")
            if r["reasoning_state_misstatements"]:
                cons.add("reasoning_misstates_gate_state")
            r["categories_consistent"] = sorted(cons)
            if r["category"].endswith("_unexplained") and r["answer_tanks_without_drawn_connection"]:
                r["category"] = "connection_not_drawn"
                r["category_tier"] = "content"
    (WORK / "fa_final.json").write_text(json.dumps(d, indent=1, default=str))


if __name__ == "__main__":
    main()
