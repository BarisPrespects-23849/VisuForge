"""Failure analysis of gemini_light final rows (scratch; read-only on the repo except the declared outputs)."""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import networkx as nx

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _paths import ROOT, WORK  # noqa: E402

from visuforge.evaluate.hypotheses import merge_runs
from visuforge.evaluate.parse import extract_final, is_correct
from visuforge.scene import NodeType, passes_flow
from visuforge.shortcuts.baselines import (
    NA,
    build_baselines,
    load_dataset,
    solve_on_graph,
)

RUNS = ROOT / "outputs/runs/test/gemini_light"
IMG_STEPS = [
    "step1_image_tierA_matched",
    "step2_image_tierA_pairs",
    "step4_image_textB",
    "step5_image_levels",
]
TXT_STEP = "step3_text_only_textB"
CH_RUN = ROOT / "outputs/runs/supp/gemini_light/challenge_direction_image"
OPS = ("crossing_as_junction", "ignore_direction", "ignore_state")


def load(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()]


def final_rows(run: Path) -> tuple[list[dict], dict]:
    """Last response line per task_id; cross-checked against scored.jsonl."""
    resp = load(run / "responses.jsonl")
    last: dict[str, dict] = {}
    attempts = Counter()
    for r in resp:
        last[r["task_id"]] = r
        attempts[r["status"]] += 1
    scored = load(run / "scored.jsonl")
    for s in scored:
        lr = last[s["task_id"]]
        assert lr["raw_text"] == s["raw_text"] and lr["status"] == s["status"], s["task_id"]
    assert set(last) == {s["task_id"] for s in scored}
    return scored, {"response_lines": dict(attempts), "final_rows": dict(Counter(s["status"] for s in scored))}


def combo_graph(scene, flags: set[str], closed_extra=None) -> nx.DiGraph:
    nodes = {n.id: n for n in scene.nodes}
    raw = [(p.src, p.dst) for p in scene.pipes]
    if "reverse" in flags:
        raw = [(v, u) for u, v in raw]
    if "crossing_as_junction" in flags:
        pipes = {p.id: p for p in scene.pipes}
        for c in scene.crossings:
            a, b = pipes[c.pipes[0]], pipes[c.pipes[1]]
            raw += [(a.src, b.dst), (b.src, a.dst)]
    if "ignore_direction" in flags:
        raw += [(v, u) for u, v in raw]
    g = nx.DiGraph()
    g.add_nodes_from(nodes)
    for u, v in raw:
        if u == v or u == closed_extra:
            continue
        if "ignore_state" not in flags and not passes_flow(nodes[u]):
            continue
        g.add_edge(u, v)
    return g


def alt_answers(ds, baselines, t) -> dict:
    scene = ds.scenes[t.scene_id]
    out: dict = {}
    for k, v in (t.misread_answers or {}).items():
        out[f"op:{k}"] = v
    if t.family.value != "count":
        combos = {
            "op:crossing+direction": {"crossing_as_junction", "ignore_direction"},
            "op:crossing+state": {"crossing_as_junction", "ignore_state"},
            "op:direction+state": {"ignore_direction", "ignore_state"},
            "op:all_three": set(OPS),
        }
        if "op:reverse_direction" not in out:
            combos["op:reverse_direction"] = {"reverse"}
        for name, fl in combos.items():
            out[name] = solve_on_graph(scene, t.spec, lambda ce, fl=fl: combo_graph(scene, fl, ce))
    for name, fn in baselines.items():
        p = fn(scene, t)
        if p is not NA:
            out[f"reader:{name}"] = p
    if t.family.value == "isolation":
        s = scene.by_label(t.spec.src).id
        gid = scene.by_label(t.spec.gate).id
        lab = lambda ids: sorted(scene.node(i).label for i in ids if scene.node(i).type == NodeType.TANK)  # noqa
        out["iso:reach_now"] = lab(nx.descendants(combo_graph(scene, set()), s) - {s})
        out["iso:reach_after"] = lab(nx.descendants(combo_graph(scene, set(), gid), s) - {s})
    return out


def same(parsed, alt, atype) -> bool:
    if alt is None or alt == "N/A":
        return False
    return bool(is_correct(parsed, alt, atype, []))


def analyse(rows, ds, baselines, dataset_name, image_prefix, txt=False):
    tasks = {t.task_id: t for t in ds.tasks}
    out = []
    for r in rows:
        t = tasks[r["task_id"]]
        scene = ds.scenes[t.scene_id]
        atype = t.answer_type.value
        alts = alt_answers(ds, baselines, t)
        matches = sorted(k for k, v in alts.items() if same(r["parsed"], v, atype))
        labels_in_scene = {n.label for n in scene.nodes if n.label} | {
            d.label for d in getattr(scene, "distractors", []) or [] if getattr(d, "label", None)
        }
        tank_labels = {n.label for n in scene.nodes if n.type == NodeType.TANK}
        desc = {}
        if atype == "label_set" and isinstance(r["parsed"], list):
            P, R = set(r["parsed"]), set(t.reference)
            desc["set_relation"] = (
                "equal" if P == R else "empty_answer" if not P else "superset" if P > R
                else "subset" if P < R else "disjoint" if not (P & R) else "mixed"
            )
            desc["missing"] = sorted(R - P)
            desc["extra"] = sorted(P - R)
            desc["non_tank_labels"] = sorted(x for x in P if x not in tank_labels)
        if atype == "int" and isinstance(r["parsed"], int):
            desc["count_diff"] = r["parsed"] - t.reference
            desc["target"] = t.spec.target
            desc["target_in_legend"] = t.spec.target in ds.legend_targets.get(t.scene_id, ())
        if atype == "label_seq" and isinstance(r["parsed"], list):
            desc["reversed_order"] = list(reversed(r["parsed"])) == list(t.reference)
            desc["missing"] = [x for x in t.reference if x not in r["parsed"]]
            desc["extra"] = [x for x in r["parsed"] if x not in t.reference]
        if atype == "label":
            g = scene.by_label(r["parsed"]) if isinstance(r["parsed"], str) and r["parsed"] in labels_in_scene else None
            desc["answer_node_type"] = g.type.value if g is not None else None
            desc["answer_state"] = (g.state.value if g is not None and g.state is not None else None)
        raw = r["raw_text"] or ""
        final_line = next(
            (ln.strip() for ln in reversed(raw.splitlines()) if "FINAL" in ln.upper()), None
        )
        out.append(
            {
                "task_id": t.task_id,
                "dataset": dataset_name,
                "condition": r["condition"],
                "scene_id": t.scene_id,
                "image": f"{image_prefix}/public/{t.image}",
                "question": t.question,
                "family": t.family.value,
                "level": t.level,
                "answer_type": atype,
                "trap_tags": sorted(t.traps),
                "match": t.match.model_dump() if t.match else None,
                "pair": t.pair.model_dump() if t.pair else None,
                "reverse_pair": (t.derivation or {}).get("challenge", {}).get("reverse_pair"),
                "reference": t.reference,
                "parsed": r["parsed"],
                "status": r["status"],
                "correct": bool(r["correct"]) and r["status"] == "ok",
                "raw_final_line": final_line,
                "extracted_final": extract_final(raw),
                "raw_text": raw,
                "hallucinated_labels": r.get("hallucinated_labels"),
                "solver_b_agree": (t.validation or {}).get("agree"),
                "solver_b_answer": (t.derivation or {}).get("solver_b_answer"),
                "alt_answers": alts,
                "alt_matches": matches,
                "desc": desc,
            }
        )
    return out


def main() -> None:
    WORK.mkdir(parents=True, exist_ok=True)
    out_path = WORK / "fa_raw.json"
    bench = load_dataset(ROOT / "outputs/benchmark")
    chal = load_dataset(ROOT / "outputs/challenge_direction")
    dev = load_dataset(ROOT / "outputs/dev")
    b_bl = build_baselines(dev, bench)
    c_bl = build_baselines(dev, chal)
    status = {}
    img_runs = []
    for s in IMG_STEPS:
        rows, st = final_rows(RUNS / s)
        status[s] = st
        img_runs.append(rows)
    img = merge_runs(img_runs)
    txt, status[TXT_STEP] = final_rows(RUNS / TXT_STEP)
    ch, status["challenge_direction_image"] = final_rows(CH_RUN)
    res = {
        "status": status,
        "n_image_unique": len(img),
        "image": analyse(img, bench, b_bl, "benchmark", "outputs/benchmark"),
        "text_only": analyse(txt, bench, b_bl, "benchmark", "outputs/benchmark", txt=True),
        "challenge": analyse(ch, chal, c_bl, "challenge_direction", "outputs/challenge_direction"),
    }
    Path(out_path).write_text(json.dumps(res, indent=1, default=str))


if __name__ == "__main__":
    main()
