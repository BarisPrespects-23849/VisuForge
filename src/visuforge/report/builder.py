"""Build the judge-facing static benchmark explorer (ADR-005).

Output layout (``out_dir``)::

    index.html      single page, CSS and JS inlined, no network access
    data.js         ``window.VF_DATA = {...};`` (compact, deterministic JSON)
    images/*.png    only the dataset PNGs the tasks reference, plus pair difference overlays

The report is a *private, judge-facing* view: it contains reference answers. It must never be written into a
dataset's ``public/`` directory, which models see.
"""

from __future__ import annotations

import json
import shutil
import statistics
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from visuforge.report.stats import mcnemar_exact, normalize, proportion

REPORT_SCHEMA = "visuforge-report/1"
DATA_PREFIX = "window.VF_DATA = "
STATIC = Path(__file__).parent / "static"
MISREAD_OPS = ("crossing_as_junction", "ignore_direction", "ignore_state")
EVIDENCE_TEXT_EXT = {".txt", ".log", ".md", ".csv", ".tsv", ".xml", ".out"}
EVIDENCE_MAX_BYTES = 200_000
RAW_TEXT_MAX = 4000
METRICS_MAX_BYTES = 300_000
SPEC_KEYS = ("src", "dst", "gate", "target")  # labels a question names; highlighted in the diagram inspector
MANIFEST_DROP = {"task_ids", "dataset"}  # bulky / machine-local; the dataset hash identifies the data

TRAP_INFO = {
    "crossing_as_junction": (
        "Two pipes cross without a dot. They are NOT connected (rule R5). A model that reads the crossing as a "
        "joint would let material jump between the two pipes and give a different answer."
    ),
    "ignore_direction": (
        "Every pipe has one arrowhead and flow follows it only (R1). A model that ignores the arrows and treats "
        "pipes as two-way would give a different answer."
    ),
    "ignore_state": (
        "A closed valve (solid bow-tie) or stopped pump (X) blocks flow (R2). A model that ignores component "
        "state and lets everything pass would give a different answer."
    ),
    "proximity": (
        "The answer is 'no flow', yet the two tanks are drawn close together (within 260 px). Tests whether the "
        "model judges by distance on the page instead of by connections."
    ),
    "disconnected": ("The two endpoints sit in separate drawn subsystems, which exchange no flow (R7)."),
}

PAIR_KIND_INFO = {
    "sensitivity": "The mutation changes the correct answer: a model should change its answer too.",
    "invariance": "The mutation leaves the correct answer unchanged: a model should give the same answer on both.",
}


# --------------------------------------------------------------------------------------------- loading


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text())


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    out = []
    for line in path.read_text().splitlines():
        line = line.strip()
        if line:
            out.append(json.loads(line))
    return out


def _is_within(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


# --------------------------------------------------------------------------------------------- dataset


def _dataset_section(
    dataset_dir: Path, tasks: list[dict[str, Any]], groups: list[dict[str, Any]], incomplete: dict[str, int]
) -> dict[str, Any]:
    manifest = _read_json(dataset_dir / "manifest.json") if (dataset_dir / "manifest.json").exists() else {}
    vpath = dataset_dir / "validation_report.json"
    vrep = _read_json(vpath) if vpath.exists() else {}
    accepted = [t for t in tasks if t.get("validation", {}).get("status") == "accepted"]
    trap_counts: Counter[str] = Counter()
    for t in accepted:
        for tag in t.get("traps") or []:
            trap_counts[tag] += 1
    pair_kinds: Counter[str] = Counter()
    seen_pairs: set[str] = set()
    for t in accepted:
        p = t.get("pair")
        if p and p.get("pair_id") not in seen_pairs:
            seen_pairs.add(p["pair_id"])
            pair_kinds[p.get("kind", "unknown")] += 1
    fam_level: dict[str, Counter[str]] = defaultdict(Counter)
    for t in accepted:
        fam_level[t["family"]][str(t["level"])] += 1
    cfg = manifest.get("config", {})
    return {
        "name": cfg.get("dataset", {}).get("name"),
        "split": manifest.get("split"),
        "schema_version": manifest.get("schema_version"),
        "generator_version": manifest.get("generator_version"),
        "git_sha": manifest.get("git_sha"),
        "python": manifest.get("python"),
        "master_seed": manifest.get("master_seed"),
        "seed_derivation": manifest.get("seed_derivation"),
        "config_sha256": manifest.get("config_sha256"),
        "config": cfg,
        "hashes": manifest.get("hashes", {}),
        "counts": manifest.get("counts", {}),
        "computed": {
            "tasks": len(tasks),
            "accepted": len(accepted),
            "with_traps": sum(1 for t in accepted if t.get("traps")),
            "by_trap": dict(sorted(trap_counts.items())),
            "pairs_by_kind": dict(sorted(pair_kinds.items())),
            "family_by_level": {f: dict(sorted(c.items())) for f, c in sorted(fam_level.items())},
            "matched_groups": dict(sorted(Counter(g["operator"] for g in groups).items())),
            "matched_incomplete": dict(sorted(incomplete.items())),
        },
        "validation": {
            "solver_agreement": vrep.get("solver_agreement", {}),
            "quarantined": vrep.get("quarantined_tasks", []),
            "scene_rejections": vrep.get("scene_rejections", manifest.get("scene_rejections", {})),
            "rejected_scene_examples": vrep.get("rejected_scene_examples", [])[:20],
        },
    }


def _task_row(t: dict[str, Any]) -> dict[str, Any]:
    val = t.get("validation", {})
    return {
        "id": t["task_id"],
        "scene": t.get("scene_id"),
        "level": t.get("level"),
        "family": t.get("family"),
        "atype": t.get("answer_type"),
        "q": t.get("question"),
        "ref": t.get("reference"),
        "acc": t.get("accepted") or [],
        "sb": t.get("derivation", {}).get("solver_b_answer"),
        "mis": t.get("misread_answers") or {},
        "traps": t.get("traps") or [],
        "img": t.get("image"),
        "diff": {k: v for k, v in (t.get("difficulty") or {}).items() if k != "level"},
        "spec": {
            k: v for k, v in (t.get("spec") or {}).items() if k in SPEC_KEYS and isinstance(v, str) and v
        },
        "pair": t.get("pair"),
        "match": t.get("match"),
        "val": {
            "status": val.get("status"),
            "agree": val.get("agree"),
            "labels_visible": val.get("labels_visible"),
            "render_issues": val.get("render_issues") or [],
        },
    }


# --------------------------------------------------------------------------------------------- runs


def _misread_matches(task: dict[str, Any], parsed: Any) -> list[str]:
    """Misreading operators whose answer equals the model's (wrong) parsed answer."""
    atype = task.get("answer_type")
    got = normalize(atype, parsed)
    if got is None:
        return []
    ref = normalize(atype, task.get("reference"))
    out = []
    for op in MISREAD_OPS:
        mis = (task.get("misread_answers") or {}).get(op)
        if mis is None:
            continue
        m = normalize(atype, mis)
        if m is not None and m != ref and m == got:
            out.append(op)
    return out


def _clip(s: Any) -> Any:
    if isinstance(s, str) and len(s) > RAW_TEXT_MAX:
        return s[:RAW_TEXT_MAX] + f"... [truncated, {len(s)} chars]"
    return s


def _r(x: Any, nd: int = 4) -> Any:
    return round(float(x), nd) if isinstance(x, int | float) and not isinstance(x, bool) else None


def _load_run(run_dir: Path, tasks_by_id: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Load one evaluation run directory into one or more *series* (provider, model, condition)."""
    manifest = _read_json(run_dir / "run_manifest.json") if (run_dir / "run_manifest.json").exists() else {}
    scored = _read_jsonl(run_dir / "scored.jsonl") if (run_dir / "scored.jsonl").exists() else []
    metrics = _read_json(run_dir / "metrics.json") if (run_dir / "metrics.json").exists() else None
    matched_metrics = metrics.get("matched_traps") if isinstance(metrics, dict) else None
    if metrics is not None and len(json.dumps(metrics)) > METRICS_MAX_BYTES:
        metrics = {k: v for k, v in metrics.items() if not isinstance(v, dict | list)} | {
            "_note": "truncated"
        }
    run_id = str(manifest.get("run_id") or run_dir.name)
    groups: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for line in scored:
        key = (
            str(line.get("provider") or manifest.get("provider") or "?"),
            str(line.get("model") or manifest.get("model") or "?"),
            str(line.get("condition") or manifest.get("condition") or "image"),
        )
        groups[key].append(line)
    if not groups:
        groups[
            (
                str(manifest.get("provider") or "?"),
                str(manifest.get("model") or "?"),
                str(manifest.get("condition") or "image"),
            )
        ] = []
    multi = len(groups) > 1
    series = []
    for (provider, model, condition), lines in sorted(groups.items()):
        mock = bool(manifest.get("mock")) or any(bool(x.get("mock")) for x in lines)
        results: dict[str, dict[str, Any]] = {}
        unmatched = 0
        for x in sorted(lines, key=lambda d: str(d.get("task_id"))):
            tid = str(x.get("task_id"))
            task = tasks_by_id.get(tid)
            if task is None:
                unmatched += 1
                continue
            correct = x.get("correct")
            rec = {
                "s": x.get("status", "ok"),
                "c": correct if isinstance(correct, bool) else None,
                "raw": _clip(x.get("raw_text")),
                "p": x.get("parsed"),
                "lat": _r(x.get("latency_s"), 3),
                "it": x.get("input_tokens"),
                "ot": x.get("output_tokens"),
                "cost": _r(x.get("cost_usd_est"), 6),
                "hall": x.get("hallucinated_labels"),
                "jac": _r(x.get("jaccard")),
                "mis": _misread_matches(task, x.get("parsed")) if correct is False else [],
                "err": _clip(x.get("error")) or None,
            }
            results[tid] = {k: v for k, v in rec.items() if v is not None}
        label = f"{model} · {condition}"
        sid = f"{run_id}|{provider}|{model}|{condition}" if multi else run_id
        series.append(
            {
                "id": sid,
                "run_id": run_id,
                "label": label,
                "provider": provider,
                "model": model,
                "condition": condition,
                "prompt_version": manifest.get("prompt_version"),
                "mock": mock,
                "manifest": {k: v for k, v in manifest.items() if k not in MANIFEST_DROP},
                "metrics": metrics,
                # metrics.json describes the whole run, so per-series reuse is only valid for single-series runs
                "matched_metrics": matched_metrics
                if (isinstance(matched_metrics, dict) and not multi)
                else None,
                "unmatched": unmatched,
                "results": results,
            }
        )
    return series


def _merge_series(series: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One series per (provider, model, condition, mock): a model's subset runs (run_plan.sh steps) are one series.

    Overlapping tasks come from the shared response cache; a row that is not `missing` wins over a missing one, and
    two different answers for one task raise (as in `hypotheses.merge_runs`). Run-level metrics.json blocks are
    dropped from merged series, because they describe a single run; the summary is recomputed from the rows.
    """
    by: dict[tuple, list[dict[str, Any]]] = defaultdict(list)
    for s in series:
        by[(s["provider"], s["model"], s["condition"], s["mock"])].append(s)
    out = []
    for key, group in by.items():
        if len(group) == 1:
            out.append(group[0])
            continue
        results: dict[str, dict[str, Any]] = {}
        for s in group:
            for tid, r in s["results"].items():
                prev = results.get(tid)
                if prev is not None and prev.get("s") != "missing" and r.get("s") != "missing":
                    if (prev.get("s"), prev.get("p")) != (r.get("s"), r.get("p")):
                        raise ValueError(f"task {tid} has different answers in two runs of {key[1]}")
                if prev is None or prev.get("s") == "missing":
                    results[tid] = r
        first = group[0]
        out.append(
            first
            | {
                "id": f"{first['provider']}|{first['model']}|{first['condition']}",
                "run_id": "+".join(s["run_id"] for s in group),
                "manifest": first["manifest"] | {"merged_runs": [s["run_id"] for s in group]},
                "metrics": None,
                "matched_metrics": None,
                "unmatched": sum(s["unmatched"] for s in group),
                "results": dict(sorted(results.items())),
            }
        )
    return out


def _group_acc(results: dict[str, dict[str, Any]], tasks_by_id, keyfn) -> dict[str, Any]:
    k: Counter[str] = Counter()
    n: Counter[str] = Counter()
    for tid, r in results.items():
        for key in keyfn(tasks_by_id[tid]):
            n[key] += 1
            if r.get("c") is True:
                k[key] += 1
    return {key: proportion(k[key], n[key]) for key in sorted(n)}


def _pair_outcome(kind: str, base: dict | None, var: dict | None, tb: dict, tv: dict) -> str:
    if base is None or var is None:
        return "missing"
    if base.get("c") is True and var.get("c") is True:
        return "both_correct"
    pb = normalize(tb.get("answer_type"), base.get("p"))
    pv = normalize(tv.get("answer_type"), var.get("p"))
    if kind == "sensitivity" and pb is not None and pb == pv:
        return "sensitivity_failure"
    if kind == "invariance" and pb is not None and pv is not None and pb != pv:
        return "invariance_failure"
    return "other_error"


def _series_summary(
    s: dict[str, Any], tasks_by_id, pairs: list[dict[str, Any]], groups: list[dict[str, Any]]
) -> dict[str, Any]:
    res = s["results"]
    total = proportion(sum(1 for r in res.values() if r.get("c") is True), len(res))
    lat = sorted(r["lat"] for r in res.values() if "lat" in r)
    costs = [r["cost"] for r in res.values() if "cost" in r]
    it = [r["it"] for r in res.values() if isinstance(r.get("it"), int)]
    ot = [r["ot"] for r in res.values() if isinstance(r.get("ot"), int)]
    outcomes: Counter[str] = Counter()
    for p in pairs:
        if p["base"] in res or p["variant"] in res:
            outcomes[
                _pair_outcome(
                    p["kind"],
                    res.get(p["base"]),
                    res.get(p["variant"]),
                    tasks_by_id[p["base"]],
                    tasks_by_id[p["variant"]],
                )
            ] += 1
    wrong = [(tid, r) for tid, r in res.items() if r.get("c") is False]
    explained: Counter[str] = Counter()
    for _tid, r in wrong:
        for op in r.get("mis", []):
            explained[op] += 1
    trap_ok = sum(1 for tid, r in res.items() if tasks_by_id[tid].get("traps") and r.get("c") is True)
    trap_n = sum(1 for tid in res if tasks_by_id[tid].get("traps"))
    ctl_ok = sum(1 for tid, r in res.items() if not tasks_by_id[tid].get("traps") and r.get("c") is True)
    return {
        "overall": total,
        "by_family": _group_acc(res, tasks_by_id, lambda t: [t["family"]]),
        "by_level": _group_acc(res, tasks_by_id, lambda t: [str(t["level"])]),
        "by_trap_tag": _group_acc(res, tasks_by_id, lambda t: t.get("traps") or ["(no trap)"]),
        "trap_vs_control": {
            "trap": proportion(trap_ok, trap_n),
            "control": proportion(ctl_ok, len(res) - trap_n),
        },
        "status": dict(sorted(Counter(r.get("s", "ok") for r in res.values()).items())),
        "latency": {
            "n": len(lat),
            "mean": _r(statistics.fmean(lat), 3) if lat else None,
            "median": _r(statistics.median(lat), 3) if lat else None,
            "p90": _r(lat[min(len(lat) - 1, int(0.9 * len(lat)))], 3) if lat else None,
        },
        "cost_usd": _r(sum(costs), 4) if costs else None,
        "input_tokens": sum(it) if it else None,
        "output_tokens": sum(ot) if ot else None,
        "pair_outcomes": dict(sorted(outcomes.items())),
        "wrong": len(wrong),
        "wrong_explained": sum(1 for _t, r in wrong if r.get("mis")),
        "explained_by": dict(sorted(explained.items())),
        "matched": matched_summary(res, groups),
    }


# --------------------------------------------------------------------------------------------- matched groups


def _matched_groups(tasks: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Within-scene matched trap-control groups (TaskRecord.match). Returns (complete groups, incomplete by op)."""
    by_gid: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))
    for t in tasks:
        m = t.get("match")
        if m and m.get("group_id"):
            by_gid[m["group_id"]][m.get("role", "?")].append(t)
    out: list[dict[str, Any]] = []
    incomplete: Counter[str] = Counter()
    for gid in sorted(by_gid):
        roles = by_gid[gid]
        anyt = next(iter(next(iter(roles.values()))))
        op = str(anyt["match"].get("operator"))
        if not roles.get("trap") or not roles.get("control"):
            incomplete[op] += 1
            continue
        trap = sorted(roles["trap"], key=lambda t: t["task_id"])[0]
        ctrl = sorted(roles["control"], key=lambda t: t["task_id"])[0]
        out.append(
            {
                "group_id": gid,
                "operator": op,
                "scene": trap.get("scene_id"),
                "same_scene": trap.get("scene_id") == ctrl.get("scene_id"),
                "trap": trap["task_id"],
                "control": ctrl["task_id"],
            }
        )
    out.sort(key=lambda g: (g["operator"], g["group_id"]))
    return out, dict(incomplete)


def matched_summary(results: dict[str, dict[str, Any]], groups: list[dict[str, Any]]) -> dict[str, Any]:
    """Per-operator paired trap/control accuracy over complete groups, computed from scored rows.

    Same definitions as ``visuforge.metrics.matched_trap_metrics``: b = control correct & trap wrong,
    c = trap correct & control wrong, exact two-sided McNemar p on (b, c). A group with only one member
    answered counts as incomplete and is not used.
    """
    acc: dict[str, dict[str, int]] = {}
    for g in groups:
        d = acc.setdefault(
            g["operator"], {"n": 0, "trap_ok": 0, "ctrl_ok": 0, "b": 0, "c": 0, "incomplete": 0}
        )
        rt, rc = results.get(g["trap"]), results.get(g["control"])
        if rt is None and rc is None:
            continue
        if rt is None or rc is None:
            d["incomplete"] += 1
            continue
        t_ok, c_ok = rt.get("c") is True, rc.get("c") is True
        d["n"] += 1
        d["trap_ok"] += t_ok
        d["ctrl_ok"] += c_ok
        d["b"] += c_ok and not t_ok
        d["c"] += t_ok and not c_ok
    if acc:  # confirmatory H3 = all operators pooled (ADR-008), mirrors metrics.matched_trap_metrics
        acc = {**acc, "_pooled": {k: sum(d[k] for d in acc.values()) for k in next(iter(acc.values()))}}
    out = {}
    for op, d in sorted(acc.items()):
        n = d["n"]
        out[op] = {
            **d,
            "trap": proportion(d["trap_ok"], n),
            "control": proportion(d["ctrl_ok"], n),
            "diff": round((d["ctrl_ok"] - d["trap_ok"]) / n, 4) if n else None,
            "p": round(mcnemar_exact(d["b"], d["c"]), 6) if n else None,
        }
    return out


# --------------------------------------------------------------------------------------------- pairs


def _pairs(tasks: list[dict[str, Any]], dataset_dir: Path) -> list[dict[str, Any]]:
    by_pid: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))
    for t in tasks:
        p = t.get("pair")
        if p and p.get("pair_id"):
            by_pid[p["pair_id"]][p.get("role", "?")].append(t)
    out = []
    for pid in sorted(by_pid):
        roles = by_pid[pid]
        if not roles.get("base") or not roles.get("variant"):
            continue
        base = sorted(roles["base"], key=lambda t: t["task_id"])[0]
        for var in sorted(roles["variant"], key=lambda t: t["task_id"]):
            p = var["pair"]
            out.append(
                {
                    "pair_id": pid,
                    "kind": p.get("kind") or base["pair"].get("kind"),
                    "mutation": p.get("mutation") or base["pair"].get("mutation"),
                    "mutation_target": p.get("mutation_target") or base["pair"].get("mutation_target"),
                    "base": base["task_id"],
                    "variant": var["task_id"],
                    "description": describe_mutation(dataset_dir, p, base, var),
                }
            )
    return out


def _scene(dataset_dir: Path, scene_id: str | None) -> dict[str, Any] | None:
    if not scene_id:
        return None
    p = dataset_dir / "private" / "scenes" / f"{scene_id}.json"
    return _read_json(p) if p.exists() else None


def _node_name(scene: dict[str, Any], node_id: str) -> str:
    n = next((x for x in scene.get("nodes", []) if x.get("id") == node_id), None)
    if n is None:
        return node_id
    return n.get("label") or f"a {n.get('type', 'node')}"


def describe_mutation(
    dataset_dir: Path, pair: dict[str, Any], base: dict[str, Any], var: dict[str, Any]
) -> str:
    """Plain-words description of a counterfactual mutation, using the private scene files."""
    kind, target = pair.get("mutation"), pair.get("mutation_target")
    bs = _scene(dataset_dir, base.get("scene_id")) or {}
    vs = _scene(dataset_dir, var.get("scene_id")) or {}
    try:
        if kind == "toggle_gate" and target:
            bn = next(x for x in bs["nodes"] if x["id"] == target)
            vn = next(x for x in vs["nodes"] if x["id"] == target)
            return f"{bn['type'].capitalize()} {bn.get('label') or target} switched from {bn['state']} to {vn['state']}."
        if kind in {"reverse_pipe", "remove_pipe"} and target:
            p = next(x for x in bs["pipes"] if x["id"] == target)
            a, b = _node_name(bs, p["src"]), _node_name(bs, p["dst"])
            if kind == "reverse_pipe":
                return f"The pipe from {a} to {b} was reversed (it now runs from {b} to {a})."
            return f"The pipe from {a} to {b} was removed."
    except (KeyError, StopIteration):
        pass
    if kind == "relayout":
        return "Same components, states and connections, drawn with a different layout."
    if kind == "restyle":
        style = (vs.get("render") or {}).get("style")
        return "Same diagram drawn in a different visual style" + (f" ({style})." if style else ".")
    return str(kind or "unknown mutation").replace("_", " ") + (f" (target {target})" if target else "")


def _diff_overlay(a_path: Path, b_path: Path, out_path: Path) -> int:
    """Write a pixel-difference overlay: faded variant in grey, changed pixels in vermillion. Returns #changed."""
    a = Image.open(a_path).convert("RGB")
    b = Image.open(b_path).convert("RGB")
    w, h = max(a.width, b.width), max(a.height, b.height)
    ca = Image.new("RGB", (w, h), (255, 255, 255))
    cb = Image.new("RGB", (w, h), (255, 255, 255))
    ca.paste(a, (0, 0))
    cb.paste(b, (0, 0))
    xa = np.asarray(ca, dtype=np.int16)
    xb = np.asarray(cb, dtype=np.int16)
    changed = np.abs(xa - xb).max(axis=2) > 24
    grey = np.asarray(cb.convert("L"), dtype=np.float32)
    faded = (255 - (255 - grey) * 0.25).astype(np.uint8)
    rgb = np.stack([faded, faded, faded], axis=2)
    # grow the mask by one pixel so thin strokes are visible
    grown = changed.copy()
    grown[1:, :] |= changed[:-1, :]
    grown[:-1, :] |= changed[1:, :]
    grown[:, 1:] |= changed[:, :-1]
    grown[:, :-1] |= changed[:, 1:]
    rgb[grown] = (213, 94, 0)
    Image.fromarray(rgb).save(out_path, format="PNG", optimize=False)
    return int(changed.sum())


def scene_geometry(scene: dict[str, Any]) -> dict[str, Any]:
    """Compact drawing geometry of one scene for the inspector overlays (pixel coordinates of the PNG).

    Presentation only: positions, labels, states, pipe routes and crossings, copied from the private scene file.
    """
    canvas = (scene.get("render") or {}).get("canvas") or [1280, 960]
    return {
        "c": list(canvas),
        "n": [
            [n["id"], n.get("type"), n.get("label"), n.get("state"), *n["pos"]]
            for n in scene.get("nodes", [])
            if n.get("pos")
        ],
        "p": [
            [p["id"], p.get("src"), p.get("dst"), [c for pt in p.get("route") or [] for c in pt]]
            for p in scene.get("pipes", [])
        ],
        "x": [[*c["at"], *c.get("pipes", [])] for c in scene.get("crossings", []) if c.get("at")],
    }


def _scenes(dataset_dir: Path, tasks: list[dict[str, Any]]) -> dict[str, Any]:
    out = {}
    for sid in sorted({t["scene_id"] for t in tasks if t.get("scene_id")}):
        sc = _scene(dataset_dir, sid)
        if sc is not None:
            out[sid] = scene_geometry(sc)
    return out


# --------------------------------------------------------------------------------------------- evidence


def _evidence(evidence_dir: Path | None) -> list[dict[str, Any]]:
    if evidence_dir is None or not evidence_dir.is_dir():
        return []
    items = []
    for p in sorted(evidence_dir.rglob("*")):
        if not p.is_file() or p.name.startswith("."):
            continue
        rel = p.relative_to(evidence_dir).as_posix()
        size = p.stat().st_size
        ext = p.suffix.lower()
        if any("DO_NOT_OPEN" in part.upper() for part in p.relative_to(evidence_dir).parts):
            # e.g. a blind human-audit answer key: list it, never embed its contents
            items.append({"name": rel, "kind": "withheld", "size": size})
            continue
        if ext == ".json":
            if size > EVIDENCE_MAX_BYTES:
                items.append(
                    {
                        "name": rel,
                        "kind": "text",
                        "content": p.read_text(errors="replace")[:EVIDENCE_MAX_BYTES],
                        "truncated": True,
                    }
                )
                continue
            try:
                items.append({"name": rel, "kind": "json", "content": _read_json(p)})
            except json.JSONDecodeError as e:
                items.append(
                    {
                        "name": rel,
                        "kind": "text",
                        "content": f"(invalid JSON: {e})\n"
                        + p.read_text(errors="replace")[:EVIDENCE_MAX_BYTES],
                    }
                )
        elif ext == ".jsonl":
            text = p.read_text(errors="replace")[:EVIDENCE_MAX_BYTES]
            items.append(
                {"name": rel, "kind": "text", "content": text, "truncated": size > EVIDENCE_MAX_BYTES}
            )
        elif ext in EVIDENCE_TEXT_EXT:
            text = p.read_text(errors="replace")
            items.append(
                {
                    "name": rel,
                    "kind": "text",
                    "content": text[:EVIDENCE_MAX_BYTES],
                    "truncated": len(text) > EVIDENCE_MAX_BYTES,
                }
            )
        else:
            items.append({"name": rel, "kind": "binary", "size": size})
    return items


RUST_SUMMARY = "rust_verify_summary.json"  # evidence/README.md: `visuforge-verify outputs/benchmark`
RUST_CHALLENGE = "challenge_direction/rust_verify.json"
FAULT_MATRIX = "fault_matrix.json"
CROSS_PLATFORM = "docker/cross_platform_hashes.txt"


def _verification(evidence: list[dict[str, Any]]) -> dict[str, Any]:
    """Headline verification numbers copied from evidence files (None where the file is absent).

    Nothing is filled in: a missing or malformed file gives ``None`` and the explorer says so.
    """
    by = {e["name"]: e for e in evidence}

    def rust(name: str) -> dict[str, Any] | None:
        e = by.get(name)
        c = e.get("content") if e and e["kind"] == "json" else None
        if (
            not isinstance(c, dict)
            or not isinstance(c.get("agree"), int)
            or not isinstance(c.get("tasks"), int)
        ):
            return None
        return {"source": name} | {
            k: c.get(k) for k in ("agree", "tasks", "disagree", "undefined", "errors", "scenes")
        }

    faults = None
    fe = by.get(FAULT_MATRIX)
    fc = fe.get("content") if fe and fe["kind"] == "json" else None
    if (
        isinstance(fc, dict)
        and isinstance(fc.get("faults_detected"), int)
        and isinstance(fc.get("faults_total"), int)
    ):
        faults = {"source": FAULT_MATRIX, "detected": fc["faults_detected"], "total": fc["faults_total"]}

    xplat = None
    xe = by.get(CROSS_PLATFORM)
    if xe and xe["kind"] == "text":
        results = [ln for ln in xe["content"].splitlines() if ln.startswith("result")]
        platforms = [
            ln.split("[", 1)[1].split("]", 1)[0]
            for ln in xe["content"].splitlines()
            if ln.startswith("container") and "[" in ln
        ]
        if results:
            xplat = {
                "source": CROSS_PLATFORM,
                "checks": len(results),
                "match": sum(1 for ln in results if "MATCH" in ln and "MISMATCH" not in ln),
                "platforms": platforms,
            }
    return {
        "rust": rust(RUST_SUMMARY),
        "rust_challenge": rust(RUST_CHALLENGE),
        "faults": faults,
        "cross_platform": xplat,
    }


# --------------------------------------------------------------------------------------------- build


def _render_index() -> str:
    html = (STATIC / "index.html").read_text()
    css = (STATIC / "style.css").read_text()
    js = (STATIC / "app.js").read_text()
    return html.replace("/*__STYLE__*/", css).replace("//__APP__", js)


def build_report(
    dataset_dir: Path | str,
    run_dirs: list[Path | str] | None,
    out_dir: Path | str,
    evidence_dir: Path | str | None = None,
    hypotheses_files: list[Path | str] | None = None,
    challenge_dir: Path | str | None = None,
    challenge_gate: Path | str | None = None,
    challenge_runs: list[Path | str] | None = None,
    baselines_file: Path | str | None = None,
    methodology_file: Path | str | None = None,
    limitations_file: Path | str | None = None,
) -> dict[str, Any]:
    """Build the static explorer into ``out_dir``. Returns the data payload (also written to data.js).

    ``hypotheses_files`` are outputs of ``visuforge eval hypotheses`` (pre-registered H1-H4), shown verbatim.
    Optional, tiered sections (see ``extras.py``): ``challenge_dir`` (+ ``challenge_gate`` JSON and explicitly
    passed ``challenge_runs``) for the audit-driven Directional Shortcut Challenge, ``baselines_file`` for the
    exploratory shortcut baselines, ``methodology_file`` for the linked methodology sections and
    ``limitations_file`` for the audit-finding index (``docs/limitations.md``). ``None`` hides the section.
    """
    from visuforge.report import extras
    from visuforge.report.findings import findings_section

    dataset_dir = Path(dataset_dir)
    out_dir = Path(out_dir)
    if _is_within(out_dir, dataset_dir / "public"):
        raise ValueError("the report contains reference answers and must not be written inside public/")
    if challenge_dir is not None and _is_within(out_dir, Path(challenge_dir) / "public"):
        raise ValueError("the report contains reference answers and must not be written inside public/")
    if challenge_runs and challenge_dir is None:
        raise ValueError("challenge runs need the challenge dataset (challenge_dir)")
    tasks_path = dataset_dir / "private" / "tasks.jsonl"
    if not tasks_path.exists():
        raise FileNotFoundError(f"{tasks_path} not found (is {dataset_dir} a VisuForge dataset?)")
    tasks = sorted(_read_jsonl(tasks_path), key=lambda t: t["task_id"])
    tasks_by_id = {t["task_id"]: t for t in tasks}

    if out_dir.exists():
        shutil.rmtree(out_dir)
    (out_dir / "images").mkdir(parents=True)

    missing_images = []
    for img in sorted({t["image"] for t in tasks if t.get("image")}):
        src = dataset_dir / "public" / img
        if src.exists():
            dst = out_dir / img
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
        else:
            missing_images.append(img)

    groups, incomplete = _matched_groups(tasks)
    pairs = _pairs(tasks, dataset_dir)
    for p in pairs:
        a = dataset_dir / "public" / tasks_by_id[p["base"]]["image"]
        b = dataset_dir / "public" / tasks_by_id[p["variant"]]["image"]
        if a.exists() and b.exists() and a != b:
            rel = f"images/diff_{p['pair_id']}_{p['variant']}.png"
            p["changed_px"] = _diff_overlay(a, b, out_dir / rel)
            p["diff_img"] = rel

    series: list[dict[str, Any]] = []
    for rd in run_dirs or []:
        series.extend(_load_run(Path(rd), tasks_by_id))
    series = _merge_series(series)
    seen: Counter[str] = Counter()
    for s in series:
        seen[s["id"]] += 1
        if seen[s["id"]] > 1:
            s["id"] = f"{s['id']}#{seen[s['id']]}"
        s["summary"] = _series_summary(s, tasks_by_id, pairs, groups)

    hyps = [_hypotheses_entry(Path(f)) for f in hypotheses_files or []]
    evidence = _evidence(Path(evidence_dir) if evidence_dir else None)
    dataset = _dataset_section(dataset_dir, tasks, groups, incomplete)
    vsum = next(
        (e for e in evidence if e["kind"] == "json" and e["name"].endswith("validation_summary.json")), None
    )
    dataset["validation"]["summary"] = (
        {"source": vsum["name"], "content": vsum["content"]} if vsum is not None else None
    )
    scenes = _scenes(dataset_dir, tasks)
    rows = [_task_row(t) for t in tasks]
    for (
        r
    ) in rows:  # keep only question entities that are drawn (count questions name a category, not a label)
        drawn = {n[2] for n in scenes.get(r["scene"], {}).get("n", []) if n[2]}
        r["spec"] = {k: v for k, v in r["spec"].items() if v in drawn}
    challenge = (
        extras.challenge_section(
            Path(challenge_dir),
            out_dir,
            Path(challenge_gate) if challenge_gate else None,
            [Path(x) for x in challenge_runs or []],
        )
        if challenge_dir is not None
        else None
    )
    baselines = extras.baselines_section(Path(baselines_file)) if baselines_file else None
    methodology = extras.methodology_section(Path(methodology_file)) if methodology_file else None
    limitations = extras.limitations_section(Path(limitations_file)) if limitations_file else None
    findings = findings_section(
        Path(evidence_dir) if evidence_dir else None,
        out_dir,
        [Path(x) for x in run_dirs or []],
        [Path(x) for x in challenge_runs or []],
    )
    data = {
        "schema": REPORT_SCHEMA,
        "dataset": dataset,
        "trap_info": TRAP_INFO,
        "pair_kind_info": PAIR_KIND_INFO,
        "tasks": rows,
        "pairs": pairs,
        "scenes": scenes,
        "matched": groups,
        "series": series,
        "any_mock": any(s["mock"] for s in series)
        or any(h["mock"] for h in hyps)
        or bool(challenge and any(s["mock"] for s in challenge["series"])),
        "evidence": evidence,
        "missing_images": missing_images,
        "hypotheses": hyps,
        "challenge": challenge,
        "baselines": baselines,
        "methodology": methodology,
        "limitations": limitations,
        "analysis_cutoff": extras.ANALYSIS_CUTOFF,
        "verification": _verification(evidence),
        "findings": findings,
    }
    payload = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    (out_dir / "data.js").write_text(DATA_PREFIX + payload + ";\n", encoding="utf-8")
    (out_dir / "index.html").write_text(_render_index(), encoding="utf-8")
    return data


def _hypotheses_entry(path: Path) -> dict[str, Any]:
    content = _read_json(path)
    if not isinstance(content, dict) or "hypotheses" not in content:
        raise ValueError(f"{path} is not a `visuforge eval hypotheses` output")
    return {"name": path.stem, "mock": bool(content.get("mock")), "content": content}


def load_data_js(path: Path | str) -> dict[str, Any]:
    """Parse a data.js written by :func:`build_report` (used by tests and tooling)."""
    text = Path(path).read_text(encoding="utf-8")
    if not text.startswith(DATA_PREFIX):
        raise ValueError("unexpected data.js prefix")
    return json.loads(text[len(DATA_PREFIX) :].rstrip().rstrip(";"))
