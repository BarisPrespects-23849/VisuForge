# ruff: noqa: B023  (every lambda below is called immediately inside _answer, never stored)
"""Shortcut gate for the Directional Shortcut Challenge (docs/challenge-direction.md, ADR-010).

usage: uv run python scripts/challenge_gate.py outputs/challenge_direction [--out PATH]

Runs deterministic, arrow-ignoring readers and constant-answer readers on the challenge set's own files and REJECTS
the build (exit 1) if any of them scores above chance on the direction-sensitive tasks, or if the reference answers
are unbalanced. Uses ``visuforge.shortcuts.shortcut_report`` (methodology 11b.3 item 3) for the shared baselines and
adds what the challenge needs on top: the layout prior in each of the four orientations, a per-scene best-orientation
reader, a "lone tank is the source" reader, always-yes / always-no, and pair-level scores.

These are idealised readers run on scene files: dataset properties, never model results.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import networkx as nx

from visuforge.evaluate.parse import is_correct
from visuforge.scene import NodeType, Scene, passes_flow
from visuforge.shortcuts import shortcut_report
from visuforge.shortcuts.baselines import load_dataset, solve_on_graph

GRAPH = ("flow", "reach_set", "isolation", "route_gates", "bottleneck")
CHANCE = 0.5  # every direction-sensitive item has a yes/no twin or a balanced set answer (see docs)
TOL = 0.10  # "near chance": accuracy <= 0.60 on the direction-sensitive subset
GATED = (
    "layout_E",
    "layout_W",
    "layout_S",
    "layout_N",
    "ltr_ignore_closed",
    "undirected",
    "spatial_proximity",
    "dominant_arrow_direction",
    "lone_tank_source",
    "majority_dev",
    "majority_in_sample",
    "question_only",
    "always_yes_or_nonempty",
    "always_no_or_none",
)
# reported, not gated: reads one arrowhead per subsystem (so it is not an arrow-ignoring reader); an upper bound
# per_scene_best_orientation picks the orientation with hindsight (from the references), which is trivially right on
# one-task pair scenes, so it is an optimistic ceiling rather than a reader.
REPORTED_ONLY = ("per_band_orientation_oracle", "per_scene_best_orientation")

AXIS = {"E": (0, 1), "W": (0, -1), "S": (1, 1), "N": (1, -1)}  # (coordinate index, sign of downstream)


def oriented_graph(scene: Scene, orient_of, closed_extra: str | None = None) -> nx.DiGraph:
    """Arrow-blind graph: each pipe runs from its upstream end to its downstream end under the orientation
    assigned to it; ties (equal coordinate) run both ways; valve/pump states are read correctly."""
    nodes = {n.id: n for n in scene.nodes}
    g = nx.DiGraph()
    g.add_nodes_from(sorted(nodes))
    for p in sorted(scene.pipes, key=lambda p: p.id):
        a, b = nodes[p.src], nodes[p.dst]
        o = orient_of(p)
        if o is None:
            es = [(a.id, b.id), (b.id, a.id)]
        else:
            i, sgn = AXIS[o]
            da, db = sgn * a.pos[i], sgn * b.pos[i]
            es = [(a.id, b.id)] if da < db else [(b.id, a.id)] if da > db else [(a.id, b.id), (b.id, a.id)]
        for u, v in es:
            if u != closed_extra and passes_flow(nodes[u]):
                g.add_edge(u, v)
    return g


def _components(scene: Scene) -> dict[str, int]:
    und = nx.Graph()
    und.add_nodes_from(n.id for n in scene.nodes)
    und.add_edges_from((p.src, p.dst) for p in scene.pipes)
    comps = sorted((sorted(c) for c in nx.connected_components(und)), key=lambda c: c[0])
    return {n: i for i, c in enumerate(comps) for n in c}


def lone_tank_orientation(scene: Scene, comp_nodes: list[str]) -> str | None:
    """Guess a subsystem's direction without arrows: flow leaves the end that holds a single tank (fan-out prior).
    Returns None (read both ways) when no orientation has exactly one tank upstream and several downstream."""
    tanks = [scene.node(n) for n in comp_nodes if scene.node(n).type == NodeType.TANK]
    best = []
    for o, (i, sgn) in AXIS.items():
        vals = [sgn * t.pos[i] for t in tanks]
        lo, hi = min(vals), max(vals)
        n_up = sum(1 for v in vals if abs(v - lo) < 40)
        n_down = sum(1 for v in vals if abs(v - hi) < 40)
        if n_up == 1 and n_down >= 2:
            best.append(o)
    return best[0] if len(best) == 1 else None


def dominant_direction(scene: Scene) -> str:
    """The direction most arrowheads in the image point (glance reader); ties broken E, N, S, W."""
    nodes = {n.id: n for n in scene.nodes}
    votes = Counter()
    for p in scene.pipes:
        a, b = nodes[p.src].pos, nodes[p.dst].pos
        for o, (i, sgn) in AXIS.items():
            if sgn * a[i] < sgn * b[i]:
                votes[o] += 1
    return sorted(AXIS, key=lambda o: (-votes[o], o))[0]


def _answer(scene: Scene, task, build) -> Any:
    return solve_on_graph(scene, task.spec, build)


def extra_predictions(ds) -> dict[str, dict[str, Any]]:
    """task_id -> {baseline: prediction} for the challenge-specific readers (graph families only)."""
    out: dict[str, dict[str, Any]] = {}
    per_scene_best: dict[str, str] = {}
    for sid, scene in ds.scenes.items():
        tasks = [t for t in ds.tasks if t.scene_id == sid and t.family.value in GRAPH]
        score = {}
        for o in AXIS:
            score[o] = sum(
                bool(
                    is_correct(
                        _answer(scene, t, lambda ce, o=o: oriented_graph(scene, lambda p: o, ce)),
                        t.reference,
                        t.answer_type.value,
                        t.accepted,
                    )
                )
                for t in tasks
            )
        per_scene_best[sid] = max(sorted(AXIS), key=lambda o: score[o])  # hindsight: best for this scene
    for t in ds.tasks:
        if t.family.value not in GRAPH:
            continue
        scene = ds.scenes[t.scene_id]
        comp = _components(scene)
        members: dict[int, list[str]] = defaultdict(list)
        for n, c in comp.items():
            members[c].append(n)
        lone = {c: lone_tank_orientation(scene, ns) for c, ns in members.items()}
        true_orient = {n.id: n.orient or "E" for n in scene.nodes}
        band_orient = {
            c: Counter(true_orient[n] for n in ns if scene.node(n).type != NodeType.JUNCTION).most_common(1)[
                0
            ][0]
            for c, ns in members.items()
        }
        preds: dict[str, Any] = {}
        for o in AXIS:
            preds[f"layout_{o}"] = _answer(scene, t, lambda ce, o=o: oriented_graph(scene, lambda p: o, ce))
        dom = dominant_direction(scene)
        preds["dominant_arrow_direction"] = _answer(
            scene, t, lambda ce, o=dom: oriented_graph(scene, lambda p: o, ce)
        )
        best = per_scene_best[t.scene_id]
        preds["per_scene_best_orientation"] = _answer(
            scene, t, lambda ce, o=best: oriented_graph(scene, lambda p: o, ce)
        )
        lone_of = {p.id: lone[comp[p.src]] for p in scene.pipes}
        band_of = {p.id: band_orient[comp[p.src]] for p in scene.pipes}
        preds["lone_tank_source"] = _answer(
            scene, t, lambda ce, m=lone_of: oriented_graph(scene, lambda p: m[p.id], ce)
        )
        preds["per_band_orientation_oracle"] = _answer(
            scene, t, lambda ce, m=band_of: oriented_graph(scene, lambda p: m[p.id], ce)
        )
        ref = t.reference
        if t.answer_type.value == "bool":
            preds["always_yes_or_nonempty"], preds["always_no_or_none"] = True, False
        else:
            preds["always_no_or_none"] = []
            preds["always_yes_or_nonempty"] = None  # no single non-empty constant exists for label sets
        out[t.task_id] = {"preds": preds, "reference": ref}
    return out


def _acc(vals: list[bool | None]) -> dict[str, Any]:
    app = [v for v in vals if v is not None]
    return {"n": len(app), "correct": sum(app), "accuracy": round(sum(app) / len(app), 4) if app else None}


def run(dataset: Path) -> dict[str, Any]:
    ds = load_dataset(dataset)
    rep_dev = shortcut_report(dataset)  # majority / question_only fitted on outputs/dev (out-of-sample)
    rep_in = shortcut_report(dataset, majority_from=dataset)  # fitted on the challenge itself (optimistic)
    extra = extra_predictions(ds)
    shared = {"ltr_ignore_closed", "undirected", "spatial_proximity", "question_only"}

    rows = []
    for t in ds.tasks:
        if t.family.value not in GRAPH:
            continue
        ds_flag = "reverse_direction" in t.traps or "ignore_direction" in t.traps
        correct: dict[str, bool | None] = {}
        for b in shared:
            correct[b] = rep_dev["per_task"][t.task_id]["correct"][b]
        correct["majority_dev"] = rep_dev["per_task"][t.task_id]["correct"]["majority"]
        correct["majority_in_sample"] = rep_in["per_task"][t.task_id]["correct"]["majority"]
        for b, p in extra[t.task_id]["preds"].items():
            correct[b] = (
                None
                if p is None and b == "always_yes_or_nonempty"
                else bool(is_correct(p, t.reference, t.answer_type.value, t.accepted))
            )
        ch = t.derivation.get("challenge", {})
        rows.append(
            {
                "task_id": t.task_id,
                "family": t.family.value,
                "direction_sensitive": ds_flag,
                "ignore_direction_tag": "ignore_direction" in t.traps,
                "reference": t.reference,
                "reverse_pair": ch.get("reverse_pair"),
                "pair": t.pair.model_dump() if t.pair else None,
                "band_orient": ch.get("band_orient"),
                "correct": correct,
            }
        )
    names = list(GATED) + list(REPORTED_ONLY)
    dsens = [r for r in rows if r["direction_sensitive"]]
    idir = [r for r in rows if r["ignore_direction_tag"]]
    res: dict[str, Any] = {
        "role": "Challenge shortcut gate: idealised readers on scene files; dataset properties, NOT model results.",
        "dataset": str(dataset),
        "n_tasks": len(ds.tasks),
        "n_graph_tasks": len(rows),
        "n_direction_sensitive": len(dsens),
        "definition_direction_sensitive": "graph-family task tagged reverse_direction (answer changes if every "
        "arrow is reversed) or ignore_direction (answer changes if pipes are read both ways)",
        "chance": CHANCE,
        "threshold": CHANCE + TOL,
        "direction_sensitive": {b: _acc([r["correct"][b] for r in dsens]) for b in names},
        "all_graph_tasks": {b: _acc([r["correct"][b] for r in rows]) for b in names},
        "ignore_direction_tagged_only": {b: _acc([r["correct"][b] for r in idir]) for b in names},
        "by_band_orientation": {
            o: {b: _acc([r["correct"][b] for r in dsens if r["band_orient"] == o]) for b in names}
            for o in ("E", "W", "S", "N")
        },
    }
    # pair level: a reader "solves" a reverse pair / counterfactual pair only if both members are right
    groups: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        key = r["reverse_pair"] or (r["pair"]["pair_id"] if r["pair"] else None)
        if key:
            groups[key].append(r)
    res["pairs_both_correct"] = {
        b: {
            "n_pairs": len(groups),
            "both_correct": sum(
                1 for g in groups.values() if len(g) == 2 and all(m["correct"][b] for m in g)
            ),
        }
        for b in names
    }
    # per-task reader correctness (used by scripts/challenge_analysis.py for behavioural agreement)
    res["per_task"] = {
        r["task_id"]: {
            "group": r["reverse_pair"] or (r["pair"]["pair_id"] if r["pair"] else None),
            **r["correct"],
        }
        for r in rows
    }
    # balance
    flows = [t for t in ds.tasks if t.family.value == "flow"]
    yes = sum(1 for t in flows if t.reference is True)
    sizes = Counter(
        min(len(t.reference), 2) for t in ds.tasks if t.family.value in ("reach_set", "isolation")
    )
    counts = Counter(t.reference for t in ds.tasks if t.family.value == "count")
    dflows = [r for r in dsens if r["family"] == "flow"]
    res["balance"] = {
        "flow_yes": yes,
        "flow_no": len(flows) - yes,
        "direction_sensitive_flow_yes": sum(1 for r in dflows if r["reference"] is True),
        "direction_sensitive_flow_no": sum(1 for r in dflows if r["reference"] is False),
        "set_answer_sizes_0_1_2plus": [sizes.get(0, 0), sizes.get(1, 0), sizes.get(2, 0)],
        "count_answers": dict(sorted((str(k), v) for k, v in counts.items())),
    }
    # the gate
    fails = []
    for b in GATED:
        a = res["direction_sensitive"][b]
        if a["n"] and a["accuracy"] > CHANCE + TOL:
            fails.append(f"{b}: {a['correct']}/{a['n']} = {a['accuracy']} > {CHANCE + TOL}")
    bal = res["balance"]
    if flows and not 0.45 <= yes / len(flows) <= 0.55:
        fails.append(f"flow yes share {yes}/{len(flows)} outside [0.45, 0.55]")
    if dflows and not 0.45 <= bal["direction_sensitive_flow_yes"] / len(dflows) <= 0.55:
        fails.append("direction-sensitive flow yes share outside [0.45, 0.55]")
    if sizes and max(sizes.values()) / sum(sizes.values()) > 0.5:
        fails.append(f"set-answer sizes unbalanced {dict(sizes)}")
    if counts and max(counts.values()) / sum(counts.values()) > 0.5:
        fails.append(f"count answers unbalanced {dict(counts)}")
    res["gate"] = {"pass": not fails, "failures": fails}
    res["shortcut_report_summary"] = {
        "majority_from_dev": rep_dev.get("summary"),
        "majority_in_sample": rep_in.get("summary"),
    }
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("dataset", type=Path)
    ap.add_argument("--out", type=Path, default=None, help="default: <dataset>/../<name>_gate.json")
    a = ap.parse_args()
    res = run(a.dataset)
    out = a.out or a.dataset.parent / f"{a.dataset.name}_gate.json"
    out.write_text(json.dumps(res, indent=2, sort_keys=True, default=str) + "\n")
    print(f"direction-sensitive tasks: {res['n_direction_sensitive']} (graph tasks {res['n_graph_tasks']})")
    for b in list(GATED) + list(REPORTED_ONLY):
        a_ = res["direction_sensitive"][b]
        p = res["pairs_both_correct"][b]
        tag = "" if b in GATED else "  (reported only)"
        print(
            f"  {b:28s} {a_['correct']:>3}/{a_['n']:<3} = {a_['accuracy']}   pairs both right "
            f"{p['both_correct']}/{p['n_pairs']}{tag}"
        )
    print("balance:", json.dumps(res["balance"]))
    print("GATE", "PASS" if res["gate"]["pass"] else "FAIL", *res["gate"]["failures"], sep="\n  ")
    print(f"-> {out}")
    raise SystemExit(0 if res["gate"]["pass"] else 1)


if __name__ == "__main__":
    main()
