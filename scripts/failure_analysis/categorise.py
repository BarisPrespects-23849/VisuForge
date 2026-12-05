"""Stage 2: categories, pair analysis, pre-stated example selection. Reads fa_raw.json (stage 1)."""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

import networkx as nx

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _paths import ROOT, WORK  # noqa: E402
from fa import combo_graph  # noqa: E402

from visuforge.scene import NodeType  # noqa: E402
from visuforge.shortcuts.baselines import load_dataset  # noqa: E402

SINGLE_OPS = ("crossing_as_junction", "ignore_direction", "ignore_state")
CH_SINGLE_OPS = SINGLE_OPS + ("reverse_direction",)

CATEGORY_DEFS = {
    "answer_format_error": "Final row not status ok (no parsable FINAL line, truncated, refusal).",
    "hallucinated_component": "Answer names at least one label that is not drawn in the scene.",
    "count_legend_plus_one": "Count answer = reference + 1 and the counted class has an exemplar in the legend "
    "(consistent with counting the legend symbol; methodology 11b.3 item 4).",
    "count_other": "Count answer wrong and not legend-consistent (over- or under-count).",
    "op_crossing_as_junction": "Answer equals the answer under crossing_as_junction only "
    "(crossings without a dot read as connections).",
    "op_ignore_direction": "Answer equals the answer under ignore_direction only (pipes read as two-way). On the "
    "frozen benchmark this is 'bidirectional reading', NOT arrow misreading (11b.3 item 1).",
    "op_ignore_state": "Answer equals the answer under ignore_state only (closed valves / stopped pumps read as passing).",
    "op_reverse_direction": "Challenge only: answer equals the answer with every arrow reversed (stored operator).",
    "multiple_operators": "Answer equals the answer under two or more single operators; attribution ambiguous.",
    "combined_operators": "Answer equals the answer only when two or more operators are applied together.",
    "isolation_gate_downstream": "Isolation: answer equals the set of tanks downstream of the named valve, "
    "although the source does not (or not only through that valve) feed them; no single operator explains it.",
    "flow_false_no_unexplained": "Flow: reference yes, model no (a valid directed path was missed). No operator "
    "can produce this (operators only add connectivity); descriptive 'multi-hop connectivity' error.",
    "flow_false_yes_unexplained": "Flow: reference no, model yes, not explained by any tested operator.",
    "reach_set_over_inclusion_unexplained": "reach_set: answer is a strict superset of the reference; "
    "no tested operator gives it exactly.",
    "reach_set_under_inclusion_unexplained": "reach_set: answer is a strict subset (incl. empty) of the reference; "
    "no tested operator gives it.",
    "reach_set_substitution_unexplained": "reach_set: answer and reference are disjoint or partially overlapping.",
    "isolation_over_inclusion_unexplained": "Isolation: strict superset of the reference, no operator/pattern fits.",
    "isolation_under_inclusion_unexplained": "Isolation: strict subset (usually empty) of the reference, no "
    "operator/pattern fits.",
    "isolation_substitution_unexplained": "Isolation: answer and reference partly overlap / are disjoint.",
    "route_gates_unexplained": "route_gates: wrong gate list, no tested operator gives it.",
    "bottleneck_unexplained": "bottleneck: wrong valve, no tested operator gives it.",
}
TIER = {
    "answer_format_error": "format",
    "hallucinated_component": "content",
    "count_legend_plus_one": "pattern-consistent",
    "count_other": "unexplained",
    "isolation_gate_downstream": "pattern-consistent",
}


def tier(cat: str) -> str:
    if cat in TIER:
        return TIER[cat]
    if cat.startswith("op_") or cat in ("multiple_operators", "combined_operators"):
        return "operator-consistent"
    return "unexplained"


def jdump(x) -> str:
    return json.dumps(x, sort_keys=True)


def enrich(rows, ds):
    tasks = {t.task_id: t for t in ds.tasks}
    for r in rows:
        t = tasks[r["task_id"]]
        sc = ds.scenes[t.scene_id]
        if r["family"] == "isolation":
            gid = sc.by_label(t.spec.gate).id
            lab = lambda ids: sorted(sc.node(i).label for i in ids if sc.node(i).type == NodeType.TANK)  # noqa
            r["alt_answers"]["iso:gate_downstream"] = lab(nx.descendants(combo_graph(sc, set()), gid))
            r["iso_gate_reached_from_source"] = gid in nx.descendants(combo_graph(sc, set()), sc.by_label(t.spec.src).id)
        if r["family"] == "flow" and r["reference"] is True:
            g = combo_graph(sc, set())
            r["true_path_hops"] = nx.shortest_path_length(g, sc.by_label(t.spec.src).id, sc.by_label(t.spec.dst).id)


def eq(a, b, atype):
    if b is None or b == "N/A":
        return False
    if atype == "label_set":
        return sorted(a) == sorted(b)
    return a == b


def categorise(r, challenge: bool):
    atype = r["answer_type"]
    alts = r["alt_answers"]
    P = r["parsed"]
    ops = CH_SINGLE_OPS if challenge else SINGLE_OPS
    single = [o for o in ops if eq(P, alts.get(f"op:{o}"), atype)]
    combos = [k[3:] for k in ("op:crossing+direction", "op:crossing+state", "op:direction+state", "op:all_three")
              if eq(P, alts.get(k), atype)]
    readers = sorted(k[7:] for k in alts if k.startswith("reader:") and eq(P, alts[k], atype))
    consistent = [f"op_{o}" for o in single] + [f"combo_{c}" for c in combos]
    gate_down = r["family"] == "isolation" and eq(P, alts.get("iso:gate_downstream"), atype) and len(P) > 0
    if gate_down:
        consistent.append("isolation_gate_downstream")
    if r["status"] != "ok":
        prim = "answer_format_error"
    elif r.get("hallucinated_labels"):
        prim = "hallucinated_component"
    elif r["family"] == "count":
        legend = r["desc"].get("target_in_legend") and r["desc"].get("count_diff") == 1
        prim = "count_legend_plus_one" if legend else "count_other"
        if legend:
            consistent.append("count_legend_plus_one")
    elif len(single) == 1:
        prim = f"op_{single[0]}"
    elif len(single) > 1:
        prim = "multiple_operators"
    elif combos:
        prim = "combined_operators"
    elif gate_down:
        prim = "isolation_gate_downstream"
    else:
        f = r["family"]
        rel = r["desc"].get("set_relation")
        if f == "flow":
            prim = "flow_false_no_unexplained" if r["reference"] is True else "flow_false_yes_unexplained"
        elif f in ("reach_set", "isolation"):
            kind = {"superset": "over_inclusion", "subset": "under_inclusion", "empty_answer": "under_inclusion"}.get(
                rel, "substitution")
            prim = f"{f}_{kind}_unexplained"
        else:
            prim = f"{f}_unexplained"
    if r["family"] == "flow" and r["reference"] is True and r["parsed"] is False:
        consistent.append("flow_false_no")
    if r["family"] in ("reach_set", "isolation"):
        rel = r["desc"].get("set_relation")
        consistent.append({"superset": f"{r['family']}_over_inclusion", "subset": f"{r['family']}_under_inclusion",
                           "empty_answer": f"{r['family']}_under_inclusion"}.get(rel, f"{r['family']}_substitution"))
    # partial operator consistency for over-inclusions: ref < parsed <= M-answer
    partial = []
    if atype == "label_set" and r["desc"].get("set_relation") == "superset":
        for o in ops:
            m = alts.get(f"op:{o}")
            if isinstance(m, list) and set(P) <= set(m) and o not in single:
                partial.append(o)
    return prim, consistent, single, combos, readers, partial


def pairs_analysis(rows, key_fn):
    groups = defaultdict(list)
    for r in rows:
        k = key_fn(r)
        if k:
            groups[k[0]].append((k[1], r))
    out = []
    for gid in sorted(groups):
        mem = groups[gid]
        kind = mem[0][0]
        rs = sorted((m[1] for m in mem), key=lambda r: (r["pair"] or {}).get("role", "") != "base")
        if len(rs) != 2:
            continue
        a, b = rs
        identical = a["status"] == "ok" and b["status"] == "ok" and jdump(a["parsed"]) == jdump(b["parsed"])
        nc = sum(x["correct"] for x in rs)
        out.append({
            "pair_id": gid, "kind": kind, "mutation": (a["pair"] or {}).get("mutation"),
            "task_ids": [a["task_id"], b["task_id"]], "family": a["family"],
            "references": [a["reference"], b["reference"]], "parsed": [a["parsed"], b["parsed"]],
            "correct": [a["correct"], b["correct"]], "n_correct": nc, "identical_answers": identical,
            "flag": ("insensitive_to_truth_changing_edit" if kind in ("sensitivity", "reverse_pipe", "reverse_query") and identical
                     else "changed_under_truth_preserving_edit" if kind in ("invariance", "reorient") and not identical
                     else None),
        })
    return out


def main():
    d = json.loads((WORK / "fa_raw.json").read_text())
    bench = load_dataset(ROOT / "outputs/benchmark")
    chal = load_dataset(ROOT / "outputs/challenge_direction")
    enrich(d["image"], bench)
    enrich(d["text_only"], bench)
    enrich(d["challenge"], chal)
    for key in ("image", "challenge", "text_only"):
        for r in d[key]:
            if not r["correct"]:
                prim, cons, single, combos, readers, partial = categorise(r, key == "challenge")
                r.update(category=prim, category_tier=tier(prim), categories_consistent=sorted(set(cons)),
                         operators_matched=single, operator_combinations_matched=combos,
                         readers_matched=readers, partially_consistent_operators=partial)
    # pairs
    bpairs = pairs_analysis(d["image"], lambda r: (r["pair"]["pair_id"], r["pair"]["kind"]) if r["pair"] else None)
    cpairs = pairs_analysis(
        d["challenge"],
        lambda r: (r["pair"]["pair_id"], r["pair"]["mutation"]) if r["pair"]
        else ((r["reverse_pair"], "reverse_query") if r["reverse_pair"] else None))
    pair_of = {}
    for p in bpairs + cpairs:
        a, b = p["task_ids"]
        pair_of[a], pair_of[b] = (b, p), (a, p)
    mg = defaultdict(list)
    for r in d["image"]:
        if r["match"]:
            mg[r["match"]["group_id"]].append(r["task_id"])
    for key in ("image", "challenge"):
        for r in d[key]:
            cp = pair_of.get(r["task_id"])
            r["counterpart_task_id"] = None
            r["counterpart_relation"] = None
            if cp:
                r["counterpart_task_id"] = cp[0]
                r["counterpart_relation"] = f"pair:{cp[1]['kind']}" + (f"/{cp[1]['mutation']}" if cp[1]['mutation'] else "")
                if not r["correct"] and cp[1]["flag"]:
                    r["categories_consistent"] = sorted(set(r["categories_consistent"]) | {cp[1]["flag"]})
            elif r["match"]:
                others = [x for x in mg[r["match"]["group_id"]] if x != r["task_id"]]
                r["counterpart_task_id"] = others[0] if others else None
                r["counterpart_relation"] = f"matched_group:{r['match']['operator']}"
    (WORK / "fa_cat.json").write_text(json.dumps({**d, "bench_pairs": bpairs, "chal_pairs": cpairs}, indent=1, default=str))


if __name__ == "__main__":
    main()
