"""Deterministic shortcut baselines (methodology 11b.3 item 3). EXPLORATORY: dataset properties, not model results.

Every baseline is a pure function ``(scene, task) -> answer`` (fitted baselines are built by a factory first). The
answer is in the parsed/canonical form that ``evaluate.parse.normalise`` produces (bool, int, label, sorted label
list, ordered label list) and is scored with the frozen ``evaluate.parse.is_correct``: the same rule that scores a
model. Two sentinels:

- ``None``: the reader gives no usable answer (e.g. it finds no unique route); scored wrong.
- ``NA``: the baseline is not defined for this family (e.g. a graph reader on a count question); the task is
  left out of that baseline's denominator. ``n_applicable`` is always reported.

Baselines (names are the keys of ``BASELINES``):

- ``layout_prior``: ignores every arrowhead; each pipe flows from its western endpoint to its eastern one
  (vertical-only pipes both ways). Reads valve/pump states, junctions and crossings correctly (audit C1, a7).
- ``ltr_ignore_closed``: the same west-to-east traversal, and it also treats every valve/pump as passing.
  The hypothetical closure in an isolation question is still applied.
- ``undirected``: every pipe both ways, states and crossings read correctly. Identical to Solver A's
  ``ignore_direction`` misreading operator (``solvers.primary.flow_graph``), which the tests cross-check.
- ``spatial_proximity``: no line tracing. flow = yes iff dst lies east of src and no closed valve / stopped pump
  lies in their bounding box (x strictly between, y within the box +- 60 px; audit a2). Analogues: reach_set = the
  tanks t for which flow(src, t) = yes; isolation = those tanks whose box with src contains the gate;
  route_gates = the valves/pumps in the src-dst box, west to east; bottleneck = the open valve in the box nearest
  the box centre; count = N/A.
- ``majority``: the most frequent reference per family, FITTED ON A SEPARATE DATASET (default: the dev split
  ``outputs/dev``) and applied unchanged, so it is not fitted to the references it is scored on. Ties are broken
  by the sorted JSON form of the answer. If no separate dataset is available the report flags it as in-sample.
- ``question_only``: reads only the question text. flow -> no; reach_set, isolation, route_gates -> none;
  count -> the per-target mode of the fitting dataset (the target is recognised from the exact question wording);
  bottleneck -> N/A (the question names no valve).
- ``legend_inclusive``: count only. reference + 1 if the counted class is drawn in the legend of this scene's
  SVG (found from the legend captions in ``private/svg``), else the reference. Other families N/A.

Reads only dataset files: ``private/tasks.jsonl``, ``private/scenes/*.json``, ``private/svg/*.svg`` and
``manifest.json``. It never reads an evaluation run.
"""

from __future__ import annotations

import hashlib
import html
import itertools
import json
import re
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import networkx as nx

from visuforge.dataset import TaskRecord
from visuforge.evaluate.parse import canonical_reference, is_correct
from visuforge.metrics import mcnemar_exact, wilson_ci
from visuforge.questions import COUNT_TARGETS, LABEL_RE, Family, QuestionSpec, render_question
from visuforge.scene import GATE_STATES, Node, NodeType, Scene, State, passes_flow
from visuforge.solvers.primary import flow_graph

ROLE = "EXPLORATORY: deterministic shortcut baselines (methodology 11b.3 item 3). Idealised readers run on the scene files; dataset properties, NOT model results. Agreement with a model is behavioural agreement only."
BBOX_Y_MARGIN = 60  # px, spatial-proximity heuristic (as in the audit's a2_stats.py)
GRAPH_FAMILIES = ("flow", "reach_set", "isolation", "route_gates", "bottleneck")


class _NotApplicable:
    _inst: _NotApplicable | None = None

    def __new__(cls) -> _NotApplicable:
        if cls._inst is None:
            cls._inst = super().__new__(cls)
        return cls._inst

    def __repr__(self) -> str:
        return "NA"


NA = _NotApplicable()
Baseline = Callable[[Scene, TaskRecord], Any]


# ---------------------------------------------------------------- dataset loading
@dataclass
class DatasetFiles:
    root: Path
    split: str | None
    tasks: list[TaskRecord]  # sorted by task_id
    scenes: dict[str, Scene]
    legend_targets: dict[str, tuple[str, ...]] = field(
        default_factory=dict
    )  # scene_id -> count targets in legend
    tasks_sha256: str = ""


_TEXT_RE = re.compile(r"<text\b[^>]*>([^<]*)</text>")


def legend_count_targets(svg: str) -> tuple[str, ...]:
    """Count targets whose class has a legend exemplar, recognised from the legend captions in the SVG text.

    Component labels (TK-/XV-/P-nnn) and other captions are ignored. Matching is on words, so a reworded caption
    such as "Pump (stopped)" is still recognised.
    """
    found: set[str] = set()
    for raw in _TEXT_RE.findall(svg):
        t = html.unescape(raw).strip()
        if not t or LABEL_RE.search(t):
            continue
        low = t.lower()
        if re.match(r"^tanks?\b", low):
            found.add("tanks")
        if "valve" in low and "open" in low:
            found.add("open_valves")
        if "valve" in low and "closed" in low:
            found.add("closed_valves")
        if "pump" in low and "running" in low:
            found.add("running_pumps")
        if "pump" in low and "stopped" in low:
            found.add("stopped_pumps")
        if "junction" in low:
            found.add("junctions")
    return tuple(t for t in COUNT_TARGETS if t in found)


def load_dataset(root: Path) -> DatasetFiles:
    root = Path(root)
    raw = (root / "private/tasks.jsonl").read_bytes()
    tasks = sorted(
        (TaskRecord.model_validate_json(x) for x in raw.decode().splitlines() if x.strip()),
        key=lambda r: r.task_id,
    )
    scene_ids = sorted({t.scene_id for t in tasks})
    scenes = {
        sid: Scene.model_validate_json((root / "private/scenes" / f"{sid}.json").read_text())
        for sid in scene_ids
    }
    legend: dict[str, tuple[str, ...]] = {}
    for sid in scene_ids:
        p = root / "private/svg" / f"{sid}.svg"
        if p.exists():
            legend[sid] = legend_count_targets(p.read_text())
    split = None
    if (root / "manifest.json").exists():
        split = json.loads((root / "manifest.json").read_text()).get("split")
    return DatasetFiles(root, split, tasks, scenes, legend, hashlib.sha256(raw).hexdigest())


# ---------------------------------------------------------------- graph readers
def layout_graph(scene: Scene, read_states: bool = True, closed_extra: str | None = None) -> nx.DiGraph:
    """Arrow-blind west-to-east graph: pipe u-v becomes west->east by node position; equal x gives both ways."""
    nodes = {n.id: n for n in scene.nodes}
    g = nx.DiGraph()
    g.add_nodes_from(sorted(nodes))
    for p in sorted(scene.pipes, key=lambda p: p.id):
        a, b = nodes[p.src], nodes[p.dst]
        if a.pos[0] < b.pos[0]:
            edges = [(a.id, b.id)]
        elif a.pos[0] > b.pos[0]:
            edges = [(b.id, a.id)]
        else:
            edges = [(a.id, b.id), (b.id, a.id)]
        for u, v in edges:
            if u == closed_extra:
                continue
            if read_states and not passes_flow(nodes[u]):
                continue
            g.add_edge(u, v)
    return g


def _tank_labels(scene: Scene, ids: Iterable[str]) -> list[str]:
    return sorted(scene.node(i).label for i in ids if scene.node(i).type == NodeType.TANK)  # type: ignore[misc]


def solve_on_graph(
    scene: Scene, spec: QuestionSpec, build: Callable[[str | None], nx.DiGraph], any_valve: bool = False
) -> Any:
    """Answer a graph question on the graph a reader perceives (same family rules as Solver A).

    ``build(closed_extra)`` returns the perceived graph; ``any_valve`` makes every valve a bottleneck candidate
    (a reader that does not see valve states). Returns the parsed answer form, None when the reader has no
    unique answer, NA for count questions.
    """
    f = spec.family
    if f == Family.COUNT:
        return NA
    g = build(None)
    s = scene.by_label(spec.src).id  # type: ignore[arg-type]
    if f == Family.FLOW:
        return bool(nx.has_path(g, s, scene.by_label(spec.dst).id))  # type: ignore[arg-type]
    if f == Family.REACH:
        return _tank_labels(scene, nx.descendants(g, s) - {s})
    if f == Family.ISOLATION:
        gid = scene.by_label(spec.gate).id  # type: ignore[arg-type]
        return _tank_labels(scene, nx.descendants(g, s) - nx.descendants(build(gid), s) - {s})
    t = scene.by_label(spec.dst).id  # type: ignore[arg-type]
    if not nx.has_path(g, s, t):
        return None
    if f == Family.ROUTE:
        paths = list(itertools.islice(nx.all_simple_paths(g, s, t), 2))
        if len(paths) != 1:
            return None
        return [scene.node(n).label for n in paths[0] if scene.node(n).type in GATE_STATES]
    if f == Family.BOTTLENECK:
        dom = nx.immediate_dominators(g, s)
        chain, cur = [], t
        while cur != s:
            cur = dom[cur]
            chain.append(cur)
        cands = [
            n
            for n in chain
            if scene.node(n).type == NodeType.VALVE and (any_valve or scene.node(n).state == State.OPEN)
        ]
        return scene.node(cands[0]).label if len(cands) == 1 else None
    raise ValueError(f)


def layout_prior(scene: Scene, task: TaskRecord) -> Any:
    return solve_on_graph(scene, task.spec, lambda ce: layout_graph(scene, True, ce))


def ltr_ignore_closed(scene: Scene, task: TaskRecord) -> Any:
    return solve_on_graph(scene, task.spec, lambda ce: layout_graph(scene, False, ce), any_valve=True)


def undirected(scene: Scene, task: TaskRecord) -> Any:
    return solve_on_graph(scene, task.spec, lambda ce: flow_graph(scene, "ignore_direction", closed_extra=ce))


# ---------------------------------------------------------------- spatial proximity (no tracing)
def _in_box(n: Node, a: Node, b: Node) -> bool:
    (ax, ay), (bx, by), (x, y) = a.pos, b.pos, n.pos
    return min(ax, bx) < x < max(ax, bx) and min(ay, by) - BBOX_Y_MARGIN <= y <= max(ay, by) + BBOX_Y_MARGIN


def _blocking(n: Node) -> bool:
    return n.type in GATE_STATES and not passes_flow(n)


def _prox_flow(scene: Scene, a: Node, b: Node) -> bool:
    return b.pos[0] > a.pos[0] and not any(_blocking(n) and _in_box(n, a, b) for n in scene.nodes)


def spatial_proximity(scene: Scene, task: TaskRecord) -> Any:
    q = task.spec
    if q.family == Family.COUNT:
        return NA
    a = scene.by_label(q.src)  # type: ignore[arg-type]
    if q.family == Family.FLOW:
        return _prox_flow(scene, a, scene.by_label(q.dst))  # type: ignore[arg-type]
    reach = [t for t in scene.tanks() if t.id != a.id and _prox_flow(scene, a, t)]
    if q.family == Family.REACH:
        return sorted(t.label for t in reach)  # type: ignore[misc]
    if q.family == Family.ISOLATION:
        gate = scene.by_label(q.gate)  # type: ignore[arg-type]
        return sorted(t.label for t in reach if _in_box(gate, a, t))  # type: ignore[misc]
    b = scene.by_label(q.dst)  # type: ignore[arg-type]
    inbox = sorted(
        (n for n in scene.nodes if n.type in GATE_STATES and _in_box(n, a, b)),
        key=lambda n: (n.pos[0], n.pos[1], n.label),
    )
    if q.family == Family.ROUTE:
        return [n.label for n in inbox]
    if q.family == Family.BOTTLENECK:
        cx, cy = (a.pos[0] + b.pos[0]) / 2, (a.pos[1] + b.pos[1]) / 2
        opn = [n for n in inbox if n.type == NodeType.VALVE and n.state == State.OPEN]
        if not opn:
            return None
        return min(opn, key=lambda n: ((n.pos[0] - cx) ** 2 + (n.pos[1] - cy) ** 2, n.label)).label
    raise ValueError(q.family)


# ---------------------------------------------------------------- fitted / text-only baselines
def _key(v: Any) -> str:
    return json.dumps(v, sort_keys=True)


def _mode(values: list[Any]) -> Any:
    c = Counter(_key(v) for v in values)
    best = sorted(c.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
    return json.loads(best)


def _ref(task: TaskRecord) -> Any:
    return canonical_reference(task.reference, task.answer_type.value)


def fit_majority(tasks: list[TaskRecord]) -> dict[str, Any]:
    by: dict[str, list[Any]] = defaultdict(list)
    for t in tasks:
        by[t.family.value].append(_ref(t))
    return {f: _mode(v) for f, v in sorted(by.items())}


def make_majority(table: dict[str, Any]) -> Baseline:
    def majority(scene: Scene, task: TaskRecord) -> Any:
        return table.get(task.family.value, NA)

    return majority


def fit_count_modes(tasks: list[TaskRecord]) -> dict[str, int]:
    by: dict[str, list[Any]] = defaultdict(list)
    for t in tasks:
        if t.family == Family.COUNT:
            by[t.spec.target or ""].append(_ref(t))
    pooled = [v for k in sorted(by) for v in by[k]]
    out = {k: int(_mode(v)) for k, v in sorted(by.items())}
    if pooled:
        out["_pooled"] = int(_mode(pooled))
    return out


def _count_question_map() -> dict[str, str]:
    """Exact count-question wording -> target, for every question-template version the code knows."""
    from visuforge import questions

    out = {}
    for tpl in getattr(questions, "TEMPLATES", (None,)):
        for t in COUNT_TARGETS:
            kw = {"template": tpl} if tpl is not None else {}
            out[render_question(QuestionSpec(family=Family.COUNT, target=t, **kw))] = t
    return out


_COUNT_QUESTION = _count_question_map()


def question_only_answer(question: str, count_modes: dict[str, int]) -> Any:
    """Deterministic answer from the question text alone (no image, no scene)."""
    q = question.strip()
    if q in _COUNT_QUESTION:
        tgt = _COUNT_QUESTION[q]
        v = count_modes.get(tgt, count_modes.get("_pooled"))
        return NA if v is None else v
    if q.startswith("How many"):  # a count wording this code does not know: pooled count mode
        return count_modes.get("_pooled", NA)
    if q.startswith("Can material flow from"):
        return False
    if "Which other tanks can it reach" in q or q.startswith("Suppose valve") or "exactly one route" in q:
        return []
    return NA  # bottleneck (no valve named in the question) or an unknown template


def make_question_only(count_modes: dict[str, int]) -> Baseline:
    def question_only(scene: Scene, task: TaskRecord) -> Any:
        return question_only_answer(task.question, count_modes)

    return question_only


def make_legend_inclusive(legend_targets: dict[str, tuple[str, ...]]) -> Baseline:
    def legend_inclusive(scene: Scene, task: TaskRecord) -> Any:
        if task.family != Family.COUNT:
            return NA
        if scene.scene_id not in legend_targets:
            return NA
        return int(task.reference) + (1 if task.spec.target in legend_targets[scene.scene_id] else 0)

    return legend_inclusive


BASELINES = (
    "layout_prior",
    "ltr_ignore_closed",
    "undirected",
    "spatial_proximity",
    "majority",
    "question_only",
    "legend_inclusive",
)


def build_baselines(fit: DatasetFiles, target: DatasetFiles) -> dict[str, Baseline]:
    return {
        "layout_prior": layout_prior,
        "ltr_ignore_closed": ltr_ignore_closed,
        "undirected": undirected,
        "spatial_proximity": spatial_proximity,
        "majority": make_majority(fit_majority(fit.tasks)),
        "question_only": make_question_only(fit_count_modes(fit.tasks)),
        "legend_inclusive": make_legend_inclusive(target.legend_targets),
    }


# ---------------------------------------------------------------- evaluation and aggregation
def predict(baselines: dict[str, Baseline], ds: DatasetFiles) -> list[dict[str, Any]]:
    rows = []
    for t in ds.tasks:
        scene = ds.scenes[t.scene_id]
        row: dict[str, Any] = {
            "task_id": t.task_id,
            "scene_id": t.scene_id,
            "family": t.family.value,
            "level": t.level,
            "target": t.spec.target,
            "traps": sorted(t.traps),
            "match": t.match.model_dump() if t.match else None,
            "pair": t.pair.model_dump() if t.pair else None,
            "reference": _ref(t),
            "pred": {},
            "correct": {},
        }
        for name in BASELINES:
            p = baselines[name](scene, t)
            if p is NA:
                row["pred"][name], row["correct"][name] = "N/A", None
            else:
                row["pred"][name] = p
                row["correct"][name] = bool(is_correct(p, t.reference, t.answer_type.value, t.accepted))
        rows.append(row)
    return rows


def _acc(rows: list[dict[str, Any]], b: str) -> dict[str, Any]:
    app = [r for r in rows if r["correct"][b] is not None]
    k = sum(1 for r in app if r["correct"][b])
    return {
        "n": len(rows),
        "n_applicable": len(app),
        "correct": k,
        "accuracy": k / len(app) if app else None,
        "ci95_wilson": wilson_ci(k, len(app)),
    }


def _table(rows: list[dict[str, Any]], key: Callable[[dict[str, Any]], Iterable[str]]) -> dict[str, Any]:
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        for k in key(r):
            groups[k].append(r)
    return {k: {b: _acc(v, b) for b in BASELINES} for k, v in sorted(groups.items())}


def _has_non_eastward_pipe(scene: Scene) -> bool:
    nodes = {n.id: n for n in scene.nodes}
    return any(nodes[p.src].pos[0] >= nodes[p.dst].pos[0] for p in scene.pipes)


def _matched(rows: list[dict[str, Any]]) -> dict[str, Any]:
    groups: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for r in rows:
        if r["match"]:
            groups[r["match"]["group_id"]][r["match"]["role"]] = r
    complete = {g: v for g, v in sorted(groups.items()) if set(v) == {"trap", "control"}}

    def summarise(gs: dict[str, dict[str, dict[str, Any]]]) -> dict[str, Any]:
        out = {}
        for b in BASELINES:
            app = {
                g: v
                for g, v in gs.items()
                if v["trap"]["correct"][b] is not None and v["control"]["correct"][b] is not None
            }
            tr = sum(v["trap"]["correct"][b] for v in app.values())
            co = sum(v["control"]["correct"][b] for v in app.values())
            bb = sum(1 for v in app.values() if v["control"]["correct"][b] and not v["trap"]["correct"][b])
            cc = sum(1 for v in app.values() if v["trap"]["correct"][b] and not v["control"]["correct"][b])
            both = sum(1 for v in app.values() if v["trap"]["correct"][b] and v["control"]["correct"][b])
            out[b] = {
                "n_groups": len(gs),
                "n_groups_applicable": len(app),
                "members_correct": tr + co,
                "members_applicable": 2 * len(app),
                "member_accuracy": (tr + co) / (2 * len(app)) if app else None,
                "trap_correct": tr,
                "control_correct": co,
                "both_correct": both,
                "b_control_right_trap_wrong": bb,
                "c_trap_right_control_wrong": cc,
                "mcnemar_exact_p": mcnemar_exact(bb, cc) if app else None,
            }
        return out

    by_op: dict[str, dict[str, dict[str, dict[str, Any]]]] = defaultdict(dict)
    for g, v in complete.items():
        by_op[v["trap"]["match"]["operator"]][g] = v
    idir = {g: v for g, v in complete.items() if v["trap"]["match"]["operator"] == "ignore_direction"}
    other = {g: v for g, v in complete.items() if v["trap"]["match"]["operator"] != "ignore_direction"}
    return {
        "n_groups": len(complete),
        "incomplete_groups": sorted(g for g in groups if g not in complete),
        "all": summarise(complete),
        "ignore_direction": summarise(idir),
        "not_ignore_direction": summarise(other),
        "by_operator": {op: summarise(gs) for op, gs in sorted(by_op.items())},
        "per_group": [
            {
                "group_id": g,
                "operator": v["trap"]["match"]["operator"],
                "family": v["trap"]["family"],
                "level": v["trap"]["level"],
                "trap_task": v["trap"]["task_id"],
                "control_task": v["control"]["task_id"],
                "trap_correct": {b: v["trap"]["correct"][b] for b in BASELINES},
                "control_correct": {b: v["control"]["correct"][b] for b in BASELINES},
            }
            for g, v in complete.items()
        ],
    }


def _pairs(rows: list[dict[str, Any]]) -> dict[str, Any]:
    pairs: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for r in rows:
        if r["pair"]:
            pairs[r["pair"]["pair_id"]][r["pair"]["role"]] = r
    complete = {p: v for p, v in sorted(pairs.items()) if set(v) == {"base", "variant"}}
    keyed: dict[str, list[dict[str, dict[str, Any]]]] = defaultdict(list)
    for v in complete.values():
        kind, mut = v["base"]["pair"]["kind"], v["base"]["pair"]["mutation"]
        keyed[kind].append(v)
        keyed[f"{kind}/{mut}"].append(v)
    out: dict[str, Any] = {}
    for k, vs in sorted(keyed.items()):
        out[k] = {}
        for b in BASELINES:
            app = [
                v
                for v in vs
                if v["base"]["correct"][b] is not None and v["variant"]["correct"][b] is not None
            ]
            m = sum(v["base"]["correct"][b] + v["variant"]["correct"][b] for v in app)
            out[k][b] = {
                "n_pairs": len(vs),
                "n_pairs_applicable": len(app),
                "member_accuracy": m / (2 * len(app)) if app else None,
                "both_correct": sum(1 for v in app if v["base"]["correct"][b] and v["variant"]["correct"][b]),
                "identical_answers": sum(1 for v in app if v["base"]["pred"][b] == v["variant"]["pred"][b]),
            }
    return out


def run_baselines(dataset_dir: Path, majority_from: Path | None = None) -> dict[str, Any]:
    """Run every baseline on ``dataset_dir``; fitted baselines use ``majority_from`` (default: repo outputs/dev)."""
    dataset_dir = Path(dataset_dir)
    target = load_dataset(dataset_dir)
    shown = str(majority_from)
    if majority_from is None:
        dflt = Path(__file__).resolve().parents[3] / "outputs" / "dev"
        found = (dflt / "private/tasks.jsonl").exists()
        majority_from = dflt if found else dataset_dir
        shown = "outputs/dev (default)" if found else f"{dataset_dir} (no dev split found)"
    fit = (
        target
        if Path(majority_from).resolve() == dataset_dir.resolve()
        else load_dataset(Path(majority_from))
    )
    in_sample = fit is target or fit.tasks_sha256 == target.tasks_sha256
    rows = predict(build_baselines(fit, target), target)
    graph_rows = [r for r in rows if r["family"] in GRAPH_FAMILIES]
    report: dict[str, Any] = {
        "role": ROLE,
        "dataset": {
            "path": str(dataset_dir),
            "split": target.split,
            "n_tasks": len(rows),
            "n_scenes": len(target.scenes),
            "private_tasks_sha256": target.tasks_sha256,
        },
        "fitted_baselines_source": {
            "path": shown,
            "split": fit.split,
            "private_tasks_sha256": fit.tasks_sha256,
            "in_sample": in_sample,
            "majority_table": fit_majority(fit.tasks),
            "count_modes": fit_count_modes(fit.tasks),
            "note": "majority and question_only are fitted on this dataset and applied unchanged; "
            + ("IN-SAMPLE (fitted on the scored references): optimistic." if in_sample else "out-of-sample."),
        },
        "legend_targets_by_scene_distinct": sorted({",".join(v) for v in target.legend_targets.values()}),
        "baselines": list(BASELINES),
        "definitions": {
            "direction_sensitive": "task tagged ignore_direction (its answer changes if pipes are read both ways)",
            "scene_has_non_eastward_pipe": "the scene draws at least one pipe whose arrow does not point east "
            "(src x >= dst x)",
            "accuracy": "correct / n_applicable (N/A tasks excluded); a None answer (no unique answer) is wrong",
            "scoring": "visuforge.evaluate.parse.is_correct (frozen), with the task's accepted alternatives",
            "spatial_bbox_y_margin_px": BBOX_Y_MARGIN,
        },
        "overall": {b: _acc(rows, b) for b in BASELINES},
        "graph_families_overall": {b: _acc(graph_rows, b) for b in BASELINES},
        "by_family": _table(rows, lambda r: [r["family"]]),
        "by_level": _table(rows, lambda r: [str(r["level"])]),
        "by_family_level": _table(rows, lambda r: [f"{r['family']}/L{r['level']}"]),
        "by_trap_tag": _table(rows, lambda r: list(r["traps"]) or ["untagged"]),
        "by_count_target": _table(
            [r for r in rows if r["family"] == "count"],
            lambda r: [r["target"] or ""],
        ),
        "direction_sensitive": _table(
            graph_rows, lambda r: ["direction_sensitive" if "ignore_direction" in r["traps"] else "not"]
        ),
        "scene_has_non_eastward_pipe": _table(
            graph_rows,
            lambda r: ["yes" if _has_non_eastward_pipe(target.scenes[r["scene_id"]]) else "no"],
        ),
        "matched_groups": _matched(rows),
        "pairs": _pairs(rows),
        "per_task": {
            r["task_id"]: {"pred": r["pred"], "correct": r["correct"], "reference": r["reference"]}
            for r in rows
        },
    }
    report["summary"] = {
        b: {
            "overall": report["overall"][b]["accuracy"],
            "overall_n_applicable": report["overall"][b]["n_applicable"],
            "direction_sensitive": report["direction_sensitive"]
            .get("direction_sensitive", {})
            .get(b, {})
            .get("accuracy"),
            "direction_sensitive_n_applicable": report["direction_sensitive"]
            .get("direction_sensitive", {})
            .get(b, {})
            .get("n_applicable", 0),
            "flow": report["by_family"].get("flow", {}).get(b, {}).get("accuracy"),
        }
        for b in BASELINES
    }
    report["chance_reference"] = {
        "flow_bool": 0.5,
        "note": "uniform guessing on yes/no; set families have no simple chance level",
    }
    return report


def shortcut_report(dataset_dir: Path, majority_from: Path | None = None) -> dict[str, Any]:
    """Gate for a new (challenge) dataset: the full baseline report; ``["summary"]`` holds, per baseline, the
    accuracy overall and on direction-sensitive tasks (tagged ``ignore_direction``), plus flow accuracy."""
    return run_baselines(Path(dataset_dir), majority_from)


# ---------------------------------------------------------------- markdown
def _fmt(a: dict[str, Any] | None) -> str:
    if not a or not a.get("n_applicable"):
        return "N/A"
    return f"{a['correct']}/{a['n_applicable']} ({a['accuracy']:.2f})"


def _md_table(title: str, table: dict[str, dict[str, Any]]) -> list[str]:
    out = [f"### {title}", "", "| group | " + " | ".join(BASELINES) + " |", "|---|" + "---|" * len(BASELINES)]
    for k, row in table.items():
        out.append(f"| {k} | " + " | ".join(_fmt(row.get(b)) for b in BASELINES) + " |")
    return [*out, ""]


def to_markdown(rep: dict[str, Any]) -> str:
    d, fit = rep["dataset"], rep["fitted_baselines_source"]
    lines = [
        "# Shortcut baselines (EXPLORATORY)",
        "",
        f"> {rep['role']}",
        "",
        f"- Dataset: `{d['path']}` (split `{d['split']}`), {d['n_tasks']} tasks on {d['n_scenes']} scenes;"
        f" private tasks sha256 `{d['private_tasks_sha256'][:16]}…`.",
        f"- `majority` / `question_only` fitted on `{fit['path']}` (split `{fit['split']}`): {fit['note']}",
        f"- Legend classes found in the SVGs: {rep['legend_targets_by_scene_distinct']}.",
        "- Cells: correct / applicable (accuracy). N/A = baseline not defined for those tasks.",
        "- Definitions: see the module docstring of `src/visuforge/shortcuts/baselines.py` and `definitions` in the JSON.",
        "",
    ]
    lines += _md_table(
        "Overall", {"all tasks": rep["overall"], "graph families": rep["graph_families_overall"]}
    )
    lines += _md_table("By family", rep["by_family"])
    lines += _md_table("By level", rep["by_level"])
    lines += _md_table("By trap tag (tasks may carry several tags)", rep["by_trap_tag"])
    lines += _md_table("Direction-sensitive graph tasks (tag ignore_direction)", rep["direction_sensitive"])
    lines += _md_table(
        "Graph tasks by whether the scene draws a non-eastward pipe", rep["scene_has_non_eastward_pipe"]
    )
    lines += _md_table("Count tasks by target", rep["by_count_target"])
    m = rep["matched_groups"]
    lines += [
        f"### Matched groups ({m['n_groups']} complete)",
        "",
        "b = control right & trap wrong, c = trap right & control wrong (what the reader would contribute to the "
        "H3 McNemar test). Members = trap + control.",
        "",
        "| subset | baseline | members correct | both correct / groups | b | c |",
        "|---|---|---|---|---|---|",
    ]
    subsets = [
        ("all", m["all"]),
        ("ignore_direction", m["ignore_direction"]),
        ("other operators", m["not_ignore_direction"]),
    ]
    subsets += [(f"op={k}", v) for k, v in m["by_operator"].items()]
    for name, s in subsets:
        for b in BASELINES:
            x = s[b]
            if not x["n_groups_applicable"]:
                continue
            lines.append(
                f"| {name} ({x['n_groups']} groups) | {b} | {x['members_correct']}/{x['members_applicable']} | "
                f"{x['both_correct']}/{x['n_groups_applicable']} | {x['b_control_right_trap_wrong']} | "
                f"{x['c_trap_right_control_wrong']} |"
            )
    lines += [
        "",
        "### Counterfactual pairs",
        "",
        "| pair kind | baseline | member acc | both correct | identical answers |",
        "|---|---|---|---|---|",
    ]
    for k, row in rep["pairs"].items():
        for b in BASELINES:
            x = row[b]
            if not x["n_pairs_applicable"]:
                continue
            lines.append(
                f"| {k} ({x['n_pairs']}) | {b} | {x['member_accuracy']:.2f} | {x['both_correct']}/{x['n_pairs_applicable']} |"
                f" {x['identical_answers']}/{x['n_pairs_applicable']} |"
            )
    lines += [
        "",
        "Per-task predictions and per-group results are in the JSON (`per_task`, `matched_groups.per_group`).",
        "",
    ]
    return "\n".join(lines)


def write_report(rep: dict[str, Any], out_dir: Path, name: str = "baselines") -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    j, m = out_dir / f"{name}.json", out_dir / f"{name}.md"
    j.write_text(json.dumps(rep, indent=1, sort_keys=True) + "\n")
    m.write_text(to_markdown(rep))
    return j, m
