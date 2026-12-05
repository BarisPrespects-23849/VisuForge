"""Optional report sections, kept apart from the confirmatory views (methodology section 11b.3).

Three evidence tiers are shown in the explorer:

* **confirmatory** (pre-registered H1-H4, methodology sections 3 and 12): the benchmark views in ``builder.py``;
* **supplementary, audit-driven**: the Directional Shortcut Challenge (section 14, ADR-010), a separate dataset whose
  model results are never pooled with H1-H4 (:func:`challenge_section`);
* **exploratory**: deterministic shortcut baselines (section 11b.3 item 3), idealised readers run on scene files.
  They are dataset properties, not model results (:func:`baselines_section`).

Every number here is copied from an input file or counted from one; nothing is estimated or filled in. A section
whose input is absent is ``None`` and its view is hidden.
"""

from __future__ import annotations

import re
import shutil
from collections import defaultdict
from pathlib import Path
from typing import Any

from visuforge.report.stats import binom_upper_p, proportion

# Mirrors scripts/challenge_gate.py (GATED / REPORTED_ONLY). Scripts are not importable from the package.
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
REPORTED_ONLY = ("per_band_orientation_oracle", "per_scene_best_orientation")
GRAPH_FAMILIES = (
    "flow",
    "reach_set",
    "isolation",
    "route_gates",
    "bottleneck",
)  # section 14: direction-sensitive
TERMINAL = ("ok", "invalid", "truncated", "refusal")
S1_ALPHA = 0.05
PAIR_TYPES = ("reverse_query", "reverse_pipe", "reorient")
ANALYSIS_CUTOFF = "2026-12-05"  # methodology §11b / §14: results are examined no earlier than this date
CHALLENGE_PENDING = f"pending (§14; analysed after the {ANALYSIS_CUTOFF} cutoff)"

# methodology sections the explorer links to: id -> heading prefix in docs/methodology.md
METHOD_SECTIONS = (
    ("3", "## 3."),
    ("4", "## 4."),
    ("8", "## 8."),
    ("11b.3", "### 11b.3"),
    ("12", "## 12."),
    ("14", "## 14."),
)
METHOD_MAX_CHARS = 30_000

BASELINE_TABLES = (
    "by_family",
    "by_level",
    "by_trap_tag",
    "direction_sensitive",
    "scene_has_non_eastward_pipe",
    "by_count_target",
)


# --------------------------------------------------------------------------------------------- helpers


def _cell(d: Any) -> dict[str, Any] | None:
    """Normalise a baseline/reader accuracy record to the report's cell shape ({k, n, acc, lo, hi})."""
    if not isinstance(d, dict):
        return None
    n = d.get("n_applicable", d.get("n"))
    k = d.get("correct")
    if not isinstance(n, int) or not isinstance(k, int):
        return None
    if n == 0:
        return {"k": 0, "n": 0, "acc": None, "lo": None, "hi": None}
    return proportion(k, n)


# --------------------------------------------------------------------------------------------- methodology


def methodology_section(path: Path | None) -> dict[str, Any] | None:
    """Snapshot of the methodology sections the tier banner links to (plain markdown text, rendered client-side)."""
    if path is None or not path.is_file():
        return None
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    out = []
    for sid, prefix in METHOD_SECTIONS:
        start = next((i for i, x in enumerate(lines) if x.startswith(prefix)), None)
        if start is None:
            continue
        level = len(prefix.split(" ", 1)[0])
        end = len(lines)
        for j in range(start + 1, len(lines)):
            m = re.match(r"^(#+) ", lines[j])
            if m and len(m.group(1)) <= level:
                end = j
                break
        text = "\n".join(lines[start + 1 : end]).strip()
        if len(text) > METHOD_MAX_CHARS:
            text = text[:METHOD_MAX_CHARS] + "\n\n[truncated]"
        out.append({"id": sid, "title": lines[start].lstrip("#").strip(), "text": text})
    if not out:
        return None
    return {"source": path.name, "sections": out}


# --------------------------------------------------------------------------------------------- limitations index


def _strip_md(text: str) -> str:
    return re.sub(r"\*\*|`", "", text).strip()


def limitations_section(path: Path | None) -> dict[str, Any] | None:
    """Index of the ID / finding / status tables in ``docs/limitations.md`` (titles and statuses only).

    The finding title is its first bold phrase (else its first sentence); the status is the bold status terms of
    the status cell. The repository file stays authoritative; the explorer links to it by name.
    """
    if path is None or not path.is_file():
        return None
    sections: list[dict[str, Any]] = []
    heading = ""
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        m = re.match(r"^(#{2,3}) (.*)$", line)
        if m:
            heading = m.group(2).strip()
            continue
        cells = (
            [c.strip() for c in line.strip().strip("|").split("|")] if line.lstrip().startswith("|") else []
        )
        if len(cells) < 3 or cells[0] in {"ID", ""} or set(cells[0]) <= {"-", ":", " "}:
            continue
        ident, finding, status = cells[0], cells[1], cells[-1]
        bold = re.search(r"\*\*(.+?)\*\*", finding)
        title = bold.group(1) if bold else re.split(r"(?<=\.)\s", _strip_md(finding), maxsplit=1)[0]
        terms = re.findall(r"\*\*(.+?)\*\*", status)
        if not sections or sections[-1]["title"] != heading:
            sections.append({"title": heading, "items": []})
        sections[-1]["items"].append(
            {
                "id": _strip_md(ident),
                "title": _strip_md(title).rstrip("."),
                "status": "; ".join(_strip_md(t) for t in terms) if terms else _strip_md(status)[:80],
            }
        )
    if not sections:
        return None
    return {"source": path.name, "sections": sections}


# --------------------------------------------------------------------------------------------- baselines (exploratory)


def baselines_section(path: Path | None) -> dict[str, Any] | None:
    """Compact copy of a ``visuforge shortcuts run`` JSON (per-task predictions dropped)."""
    if path is None or not path.is_file():
        return None
    import json

    raw = json.loads(path.read_text())
    if not isinstance(raw, dict) or "baselines" not in raw:
        raise ValueError(f"{path} is not a shortcut-baselines JSON")
    names = [str(b) for b in raw["baselines"]]

    def table(groups: Any) -> dict[str, dict[str, Any]]:
        if not isinstance(groups, dict):
            return {}
        return {
            str(g): {b: _cell(cells.get(b)) for b in names if isinstance(cells, dict) and b in cells}
            for g, cells in sorted(groups.items())
        }

    tables = {k: table(raw.get(k)) for k in BASELINE_TABLES if isinstance(raw.get(k), dict)}
    overall = {}
    for key, label in (("overall", "all tasks"), ("graph_families_overall", "graph families")):
        if isinstance(raw.get(key), dict):
            overall[label] = {b: _cell(raw[key].get(b)) for b in names if b in raw[key]}
    if overall:
        tables = {"overall": overall, **tables}

    mg = raw.get("matched_groups") or {}

    def mg_cells(block: Any) -> dict[str, Any]:
        out = {}
        for b in names:
            d = (block or {}).get(b)
            if not isinstance(d, dict):
                continue
            mem = _cell({"correct": d.get("members_correct"), "n_applicable": d.get("members_applicable")})
            out[b] = {
                "members": mem,
                "both": d.get("both_correct"),
                "groups": d.get("n_groups_applicable"),
                "n_groups": d.get("n_groups"),
                "b": d.get("b_control_right_trap_wrong"),
                "c": d.get("c_trap_right_control_wrong"),
                "p": d.get("mcnemar_exact_p"),
            }
        return out

    matched = None
    if isinstance(mg, dict) and mg:
        matched = {
            "n_groups": mg.get("n_groups"),
            "incomplete": len(mg.get("incomplete_groups") or []),
            "subsets": {
                k: mg_cells(mg.get(k))
                for k in ("all", "ignore_direction", "not_ignore_direction")
                if isinstance(mg.get(k), dict)
            },
            "by_operator": {op: mg_cells(v) for op, v in sorted((mg.get("by_operator") or {}).items())},
            "per_group": [
                {
                    "group_id": g.get("group_id"),
                    "operator": g.get("operator"),
                    "family": g.get("family"),
                    "level": g.get("level"),
                    "trap": g.get("trap_task"),
                    "control": g.get("control_task"),
                    "trap_ok": g.get("trap_correct") or {},
                    "control_ok": g.get("control_correct") or {},
                }
                for g in sorted(
                    mg.get("per_group") or [], key=lambda g: (str(g.get("operator")), str(g.get("group_id")))
                )
            ],
        }
    fitted = raw.get("fitted_baselines_source") or {}
    return {
        "source": path.name,
        "role": raw.get("role"),
        "dataset": raw.get("dataset"),
        "baselines": names,
        "definitions": raw.get("definitions") or {},
        "chance_reference": raw.get("chance_reference"),
        "fitted": {
            k: fitted.get(k) for k in ("path", "split", "in_sample", "note", "majority_table") if k in fitted
        },
        "tables": tables,
        "matched": matched,
        "pairs": raw.get("pairs") if isinstance(raw.get("pairs"), dict) else None,
    }


# --------------------------------------------------------------------------------------------- challenge (supplementary)


def _bands(plan: str | None) -> list[dict[str, str]]:
    out = []
    for part in (plan or "").split("|"):
        bits = [b.strip() for b in part.split("/")]
        if len(bits) == 3 and all(bits):
            out.append({"orient": bits[0], "fan": bits[1], "shape": bits[2]})
    return out


def _gate_section(
    gate: dict[str, Any], tasks: list[dict[str, Any]], pair_type: dict[str, str]
) -> dict[str, Any]:
    readers = [b for b in (*GATED, *REPORTED_ONLY) if b in (gate.get("direction_sensitive") or {})]
    per_task = gate.get("per_task") or {}
    # both-correct per pair type, counted from the gate's per-task reader correctness (scripts/challenge_gate.py)
    members: dict[str, list[str]] = defaultdict(list)
    for tid, pt in sorted(per_task.items()):
        if isinstance(pt, dict) and pt.get("group"):
            members[pt["group"]].append(tid)
    by_type: dict[str, dict[str, Any]] = {}
    for ptype in PAIR_TYPES:
        gids = [g for g in sorted(members) if pair_type.get(g) == ptype]
        by_type[ptype] = {
            "n_pairs": len(gids),
            "both": {
                r: sum(
                    1
                    for g in gids
                    if len(members[g]) == 2 and all(per_task[t].get(r) is True for t in members[g])
                )
                for r in readers
            },
        }
    return {
        "role": gate.get("role"),
        "pass": (gate.get("gate") or {}).get("pass"),
        "failures": (gate.get("gate") or {}).get("failures") or [],
        "threshold": gate.get("threshold"),
        "chance": gate.get("chance"),
        "definition": gate.get("definition_direction_sensitive"),
        "n_direction_sensitive": gate.get("n_direction_sensitive"),
        "n_tasks": gate.get("n_tasks"),
        "balance": gate.get("balance"),
        "readers": [{"id": r, "gated": r in GATED} for r in readers],
        "direction_sensitive": {r: _cell(gate["direction_sensitive"][r]) for r in readers},
        "pairs_both_correct": {
            r: (gate.get("pairs_both_correct") or {}).get(r)
            for r in readers
            if r in (gate.get("pairs_both_correct") or {})
        },
        "pairs_by_type": by_type,
        "by_band_orientation": {
            o: {r: _cell(v.get(r)) for r in readers if r in v}
            for o, v in sorted((gate.get("by_band_orientation") or {}).items())
            if isinstance(v, dict)
        },
    }


def _s1_s2(
    series: dict[str, Any], tasks: list[dict[str, Any]], pairs: list[dict[str, Any]]
) -> dict[str, Any]:
    """Section 14 S1/S2 counts for one challenge series (non-``ok`` rows count wrong; missing rows: incomplete)."""
    res = series["results"]

    def ok(tid: str) -> bool:
        r = res.get(tid)
        return bool(r) and r.get("c") is True and r.get("s", "ok") == "ok"

    ds = [t["task_id"] for t in tasks if t["family"] in GRAPH_FAMILIES]
    k, n = sum(ok(t) for t in ds), len(ds)
    answered = sum(1 for t in ds if t in res)
    nonterminal = sum(1 for t in ds if t in res and res[t].get("s", "ok") not in TERMINAL)
    complete = answered == n and nonterminal == 0
    p = binom_upper_p(k, n) if n else None
    s2: dict[str, Any] = {}
    for ptype in PAIR_TYPES:
        ps = [x for x in pairs if x["ptype"] == ptype]
        s2[ptype] = {"n_pairs": len(ps), "both": sum(1 for x in ps if ok(x["base"]) and ok(x["variant"]))}
    counts = [t["task_id"] for t in tasks if t["family"] == "count"]
    return {
        "s1": proportion(k, n)
        | {
            "answered": answered,
            "nonterminal": nonterminal,
            "complete": complete,
            "p": round(p, 6) if p is not None else None,
            "alpha": S1_ALPHA,
            "above_chance": (p < S1_ALPHA) if (complete and p is not None) else None,
        },
        "s2": s2,
        "counts": proportion(sum(ok(t) for t in counts), len(counts)),
    }


def challenge_section(
    challenge_dir: Path, out_dir: Path, gate_path: Path | None, run_dirs: list[Path]
) -> dict[str, Any]:
    """Directional Shortcut Challenge payload; copies its PNGs and pair overlays to ``out_dir/challenge/``."""
    from visuforge.report import builder as B

    tasks_path = challenge_dir / "private" / "tasks.jsonl"
    if not tasks_path.exists():
        raise FileNotFoundError(f"{tasks_path} not found (is {challenge_dir} a challenge dataset?)")
    tasks = sorted(B._read_jsonl(tasks_path), key=lambda t: t["task_id"])
    tasks_by_id = {t["task_id"]: t for t in tasks}
    manifest = (
        B._read_json(challenge_dir / "manifest.json") if (challenge_dir / "manifest.json").exists() else {}
    )
    vrep_p = challenge_dir / "validation_report.json"
    vrep = B._read_json(vrep_p) if vrep_p.exists() else {}

    cdir = out_dir / "challenge"
    (cdir / "images").mkdir(parents=True, exist_ok=True)
    missing = []
    for img in sorted({t["image"] for t in tasks if t.get("image")}):
        src = challenge_dir / "public" / img
        if src.exists():
            dst = cdir / img
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
        else:
            missing.append(img)

    scenes_raw = {sid: B._scene(challenge_dir, sid) for sid in sorted({t["scene_id"] for t in tasks})}
    geo = {sid: B.scene_geometry(sc) for sid, sc in scenes_raw.items() if sc is not None}
    plans = {sid: (sc or {}).get("layout_plan") for sid, sc in scenes_raw.items()}

    # pairs: counterfactual (reverse_pipe, reorient) + reverse queries (same image, swapped question)
    pairs = B._pairs(tasks, challenge_dir)
    for p in pairs:
        p["ptype"] = p.get("mutation")
        if p.get("mutation") == "reorient":
            bp = plans.get(tasks_by_id[p["base"]]["scene_id"]) or "?"
            vp = plans.get(tasks_by_id[p["variant"]]["scene_id"]) or "?"
            p["description"] = (
                f"Same graph, labels and states; every band redrawn in another direction ({bp} → {vp})."
            )
    rq: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for t in tasks:
        ch = (t.get("derivation") or {}).get("challenge") or {}
        if ch.get("reverse_pair") and ch.get("role") in {"forward", "backward"}:
            rq[ch["reverse_pair"]][ch["role"]] = t
    for rid in sorted(rq):
        f, b = rq[rid].get("forward"), rq[rid].get("backward")
        if f is None or b is None:
            continue
        sp, sb = f.get("spec") or {}, b.get("spec") or {}
        pairs.append(
            {
                "pair_id": rid,
                "kind": "sensitivity",
                "mutation": "reverse_query",
                "ptype": "reverse_query",
                "mutation_target": None,
                "base": f["task_id"],
                "variant": b["task_id"],
                "description": (
                    f"Same image, question reversed: {sp.get('src')} → {sp.get('dst')} versus "
                    f"{sb.get('src')} → {sb.get('dst')}. Only the arrowheads decide."
                ),
            }
        )
    pairs.sort(key=lambda p: (PAIR_TYPES.index(p["ptype"]) if p["ptype"] in PAIR_TYPES else 9, p["pair_id"]))
    for p in pairs:
        a = challenge_dir / "public" / tasks_by_id[p["base"]]["image"]
        b = challenge_dir / "public" / tasks_by_id[p["variant"]]["image"]
        if a.exists() and b.exists() and a != b:
            rel = f"challenge/images/diff_{p['pair_id']}_{p['variant']}.png"
            p["changed_px"] = B._diff_overlay(a, b, out_dir / rel)
            p["diff_img"] = rel
    pair_type = {p["pair_id"]: p["ptype"] for p in pairs}

    rows = []
    for t in tasks:
        r = B._task_row(t)
        r["img"] = f"challenge/{r['img']}" if r.get("img") else r.get("img")
        ch = (t.get("derivation") or {}).get("challenge") or {}
        r["ch"] = {
            k: ch[k]
            for k in (
                "band",
                "band_orient",
                "variant_band_orient",
                "band_fan",
                "shape",
                "reverse_pair",
                "role",
            )
            if k in ch
        }
        r["ds"] = t["family"] in GRAPH_FAMILIES
        drawn = {n[2] for n in geo.get(r["scene"], {}).get("n", []) if n[2]}
        r["spec"] = {k: v for k, v in r["spec"].items() if v in drawn}
        rows.append(r)

    pair_of_task: dict[str, str] = {}
    for p in pairs:
        pair_of_task[p["base"]] = p["pair_id"]
        pair_of_task[p["variant"]] = p["pair_id"]
    images = []
    for sid in sorted(geo):
        mine = [t for t in tasks if t["scene_id"] == sid]
        roles = sorted({(t.get("pair") or {}).get("role") or "main" for t in mine})
        images.append(
            {
                "scene": sid,
                "img": f"challenge/{mine[0]['image']}",
                "plan": plans.get(sid),
                "bands": _bands(plans.get(sid)),
                "tasks": [t["task_id"] for t in mine],
                "role": "main" if roles == ["main"] else "/".join(roles),
                "ptypes": sorted(
                    {pair_type[pair_of_task[t["task_id"]]] for t in mine if t["task_id"] in pair_of_task}
                ),
            }
        )
    images.sort(key=lambda x: (x["role"] != "main", x["scene"]))

    gate = None
    if gate_path is not None and gate_path.is_file():
        gate = _gate_section(B._read_json(gate_path), tasks, pair_type)
        gate["source"] = gate_path.name

    series: list[dict[str, Any]] = []
    for rd in run_dirs:
        series.extend(B._load_run(Path(rd), tasks_by_id))
    series = B._merge_series(series)
    seen: dict[str, int] = defaultdict(int)
    for s in series:
        sid = f"challenge:{s['id']}"
        seen[sid] += 1
        s["id"] = sid if seen[sid] == 1 else f"{sid}#{seen[sid]}"
        s["summary"] = B._series_summary(s, tasks_by_id, pairs, [])
        s["s14"] = _s1_s2(s, tasks, pairs)

    cfg = manifest.get("config", {})
    return {
        "name": cfg.get("dataset", {}).get("name"),
        "split": manifest.get("split"),
        "master_seed": manifest.get("master_seed"),
        "generator_version": manifest.get("generator_version"),
        "git_sha": manifest.get("git_sha"),
        "hashes": manifest.get("hashes", {}),
        "counts": manifest.get("counts", {}),
        "solver_agreement": vrep.get("solver_agreement", {}),
        "quarantined": len(vrep.get("quarantined_tasks", []) or []),
        "n_direction_sensitive": sum(1 for t in tasks if t["family"] in GRAPH_FAMILIES),
        "pending_text": CHALLENGE_PENDING,
        "pair_types": list(PAIR_TYPES),
        "tasks": rows,
        "scenes": geo,
        "images": images,
        "pairs": pairs,
        "gate": gate,
        "series": series,
        "missing_images": missing,
    }
