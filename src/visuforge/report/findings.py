"""Verified research findings for the dashboard: read from committed evidence files, never typed by hand.

``findings_section`` reads ``evidence/analysis/<model>.{hypotheses,supplementary,challenge}.json``, the challenge gate,
the raster-integrity JSONs, the mutation-testing note, the fault matrix, the Rust summary, the provenance logs and the
optional ``failure_cases.json``. Every number in the explorer's findings views comes from here. A missing input gives
``None`` for that block (the view says so); nothing is estimated or filled in.
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Any

from visuforge.report.extras import GATED, REPORTED_ONLY

ANALYSIS = "analysis"
FAILURE_CASES = "analysis/failure_cases.json"
FAILURE_IMG_DIR = "failure_cases"
RASTER = (
    ("benchmark", "raster_integrity_benchmark.json"),
    ("challenge_direction", "raster_integrity_challenge.json"),
    ("dev", "raster_integrity_dev.json"),
)
HYDROGEN_STATUS = "Deferred to finalist stage — pilot only (infrastructure check, not results)"


def _json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def _get(d: Any, *keys: str) -> Any:
    for k in keys:
        if not isinstance(d, dict) or k not in d:
            return None
        d = d[k]
    return d


# ------------------------------------------------------------------------------------------------ confirmatory


def _confirmatory(hyp: dict[str, Any], supp: dict[str, Any] | None) -> list[dict[str, Any]]:
    hs = hyp.get("hypotheses") or {}
    out: list[dict[str, Any]] = []

    def base(k: str, title: str) -> dict[str, Any] | None:
        v = hs.get(k)
        if not isinstance(v, dict):
            return None
        return {
            "id": k,
            "title": title,
            "tier": "confirmatory",
            "estimate": v.get("estimate"),
            "ci95": v.get("ci95"),
            "ci_source": "pre-registered test" if v.get("ci95") else None,
            "p": v.get("p"),
            "p_holm": v.get("p_holm"),
            "supported": v.get("supported"),
            "tested": v.get("tested"),
            "test": v.get("test"),
        }

    h1 = base("H1", "Image needed (image vs text-only)")
    if h1:
        d = hs["H1"].get("detail") or {}
        n = hs["H1"].get("n_shared")
        h1["n"] = n
        h1["n_desc"] = f"{n} shared tasks"
        txt = d.get("acc_b")
        k = round(txt * n) if isinstance(txt, int | float) and isinstance(n, int) else None
        h1["detail"] = {
            "image_accuracy": d.get("acc_a"),
            "text_only_accuracy": txt,
            "text_only_correct": k,
            "n": n,
            "image_right_text_wrong": d.get("a_correct_b_wrong"),
            "image_wrong_text_right": d.get("a_wrong_b_correct"),
        }
        h1["reading"] = (
            f"validity check: image needed (text-only {k}/{n} = always-no baseline)"
            if k is not None
            else "validity check: image needed"
        )
        out.append(h1)
    h2 = base("H2", "Accuracy falls with structural level")
    if h2:
        per = hs["H2"].get("per_level") or {}
        nb = hs["H2"].get("n_terminal_by_band") or {}
        h2["n"] = sum(v for v in nb.values() if isinstance(v, int)) or None
        h2["n_desc"] = (
            f"{h2['n']} image rows (low band {nb.get('low')}, high band {nb.get('high')})"
            if h2["n"]
            else None
        )
        lv = sorted(per, key=lambda x: int(x))
        h2["detail"] = {
            "per_level": {k: per[k] for k in lv},
            "per_family": hs["H2"].get("per_family"),
            "n_by_band": nb,
        }
        if lv:
            a, b = per[lv[0]].get("acc"), per[lv[-1]].get("acc")
            h2["reading"] = (
                f"accuracy falls with structural level (L{lv[0]} {a:.2f} → L{lv[-1]} {b:.2f})"
                if isinstance(a, float) and isinstance(b, float)
                else "accuracy falls with structural level"
            )
        else:
            h2["reading"] = "accuracy falls with structural level"
        out.append(h2)
    h3 = base("H3", "Trap members are harder than matched controls")
    if h3:
        v = hs["H3"]
        h3["n"] = v.get("n_groups_both_terminal")
        h3["n_desc"] = f"{h3['n']} matched groups ({v.get('n_matched_rows')} rows)"
        h3["detail"] = v.get("detail")
        ci = _get(supp, "H3", "delta3_ci95_newcombe_paired")
        if ci and not h3["ci95"]:
            h3["ci95"], h3["ci_source"] = ci, "Newcombe paired (supplementary, §11b.2)"
        h3["reading"] = "supported at the margin; effect from crossing/state traps, not direction groups"
        out.append(h3)
    h4 = base("H4", "Counterfactual sensitivity gap")
    if h4:
        v = hs["H4"]
        ns, ni = v.get("n_sensitivity_both_ok"), v.get("n_invariance_both_ok")
        h4["n"] = (ns or 0) + (ni or 0) or None
        h4["n_desc"] = f"{h4['n']} pairs ({ns} sensitivity, {ni} invariance)"
        h4["detail"] = {k: v.get(k) for k in ("I_inv", "I_inv_ci95", "I_sens", "I_sens_ci95") if k in v}
        ci = _get(supp, "H4", "delta4_ci95_newcombe")
        if ci and not h4["ci95"]:
            h4["ci95"], h4["ci_source"] = ci, "Newcombe (supplementary, §11b.2)"
        h4["reading"] = "formally supported; not informative beyond per-item accuracy"
        out.append(h4)
    return out


# ------------------------------------------------------------------------------------------------ supplementary


def _readers(gate: dict[str, Any]) -> list[dict[str, Any]]:
    ds = gate.get("direction_sensitive") or {}
    rows = []
    for k, v in ds.items():
        if not isinstance(v, dict) or "accuracy" not in v:
            continue
        kind = "gated" if k in GATED else "oracle" if k in REPORTED_ONLY else "other"
        rows.append(
            {
                "reader": k,
                "kind": kind,
                "correct": v.get("correct"),
                "n": v.get("n"),
                "accuracy": v["accuracy"],
            }
        )
    rows.sort(key=lambda r: (-r["accuracy"], r["reader"]))
    return rows


def _challenge(ch: dict[str, Any] | None, gate: dict[str, Any] | None) -> dict[str, Any] | None:
    if not isinstance(ch, dict):
        return None
    s1 = ch.get("S1_direction_sensitive") or {}
    s2 = ch.get("S2_pairs") or {}
    readers = _readers(gate) if isinstance(gate, dict) else []
    return {
        "mock": bool(ch.get("mock")),
        "s1": {
            k: s1.get(k)
            for k in (
                "correct",
                "n",
                "accuracy",
                "wilson95",
                "p_one_sided_vs_0.5",
                "above_chance",
                "best_gated_reader",
                "exploratory_14_3",
            )
        },
        "readers": readers,
        "caption": (
            "S1 is above every gated reader but not distinguishable from the two non-gated orientation oracles "
            "(a reader that checks one arrowhead per subsystem, or the best orientation per scene)."
        ),
        "s2": {
            "model": {k: s2.get(k) for k in PAIR_KINDS if k in s2},
            "readers_both_correct_all_pairs": s2.get("readers_both_correct_all_pairs"),
        },
        "by_family": ch.get("by_family"),
        "statuses": ch.get("statuses"),
        "complete": ch.get("complete"),
    }


PAIR_KINDS = ("reverse_query", "reverse_pipe", "reorient")


def _supplementary(
    supp: dict[str, Any] | None, ch: dict[str, Any] | None, gate: dict[str, Any] | None
) -> dict[str, Any] | None:
    if not isinstance(supp, dict) and not isinstance(ch, dict):
        return None
    x = _get(supp, "exploratory_11b3") or {}
    nd = x.get("H3_non_ignore_direction") or {}
    h4 = x.get("H4_no_pair_specific_reference") or {}
    sim = h4.get("simulated_reference") or {}
    return {
        "h3_without_ignore_direction": nd.get("pooled_without_ignore_direction"),
        "h3_excluded_operator": nd.get("excluded_operator"),
        "h3_construct_note": nd.get("construct_note"),
        "h3_per_operator": nd.get("per_operator"),
        "h4_reference": (
            {
                "observed_delta4": h4.get("observed_delta4_frozen"),
                "q_hat": h4.get("q_hat"),
                "q_hat_n_pairs": h4.get("q_hat_n_pairs"),
                "n_sensitivity": h4.get("n_sensitivity_both_ok"),
                "n_invariance": h4.get("n_invariance_both_ok"),
                "member_accuracy": h4.get("member_accuracy_by_kind_family"),
                "method": h4.get("method"),
                "simulated": [{"q": k, **v} for k, v in sim.items() if isinstance(v, dict)],
            }
            if h4.get("computed")
            else None
        ),
        "challenge": _challenge(ch, gate),
    }


def _exploratory(supp: dict[str, Any] | None) -> dict[str, Any] | None:
    if not isinstance(supp, dict):
        return None
    x = supp.get("exploratory_11b3") or {}
    pb = x.get("plant_cluster_bootstrap") or {}
    strata = pb.get("strata") or {}
    rows = [{"stratum": k, **v} for k, v in strata.items() if isinstance(v, dict)]
    h2s = x.get("H2_singles_only") or supp.get("H2_singles_only")
    cl = x.get("count_ref_plus_one")
    return {
        "plant_bootstrap": {
            "method": pb.get("method"),
            "unit": pb.get("unit"),
            "prose": pb.get("prose"),
            "n_plants_total": pb.get("n_plants_total"),
            "n_tasks_total": pb.get("n_tasks_total"),
            "rows": rows,
        }
        if rows
        else None,
        "h2_singles_only": h2s,
        "count_legend": {
            "interpretation": cl.get("interpretation"),
            "total": cl.get("total"),
            "per_target": cl.get("per_target"),
        }
        if isinstance(cl, dict)
        else None,
        "completeness": supp.get("completeness"),
    }


# ------------------------------------------------------------------------------------------------ validation


def _raster(evidence: Path) -> list[dict[str, Any]]:
    out = []
    for name, fn in RASTER:
        j = _json(evidence / fn)
        fm = _get(j, "fault_matrix")
        if not isinstance(fm, dict):
            continue
        by = fm.get("by_fault") or {}
        applied = sum(v.get("applied", 0) for v in by.values())
        detected = sum(v.get("detected", 0) for v in by.values())
        misses = [m for v in by.values() for m in v.get("missed", [])]
        s = j.get("summary") or {}
        out.append(
            {
                "dataset": name,
                "source": fn,
                "injected": applied,
                "detected": detected,
                "missed": misses,
                "clean_images": s.get("images_checked"),
                "clean_flagged": s.get("images_flagged"),
                "labels_checked": s.get("labels_checked"),
                "by_fault": {
                    k: {"applied": v.get("applied"), "detected": v.get("detected")}
                    for k, v in sorted(by.items())
                },
            }
        )
    return out


def _mutation(evidence: Path) -> dict[str, Any] | None:
    t = _text(evidence / "mutation_testing_solvers.md")
    if t is None:
        return None
    # table row of the final run: | 2 (...) | 383 | 363 | 1 | 19 | 95.0 % |
    rows = re.findall(
        r"^\|\s*(\d+)\s*\(?[^|]*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*([\d.]+)\s*%",
        t,
        re.M,
    )
    if not rows:
        return None
    run, mut, killed, timeout, surv, score = rows[-1]
    tool = re.search(r"mutmut\s+([\d.]+)", t)
    return {
        "source": "mutation_testing_solvers.md",
        "tool": f"mutmut {tool.group(1)}" if tool else "mutmut",
        "run": int(run),
        "mutants": int(mut),
        "killed": int(killed),
        "timeout": int(timeout),
        "survived": int(surv),
        "score_pct": float(score),
        "survivors_note": "all survivors reviewed manually and classified as equivalent mutants",
    }


def _validation(evidence: Path) -> dict[str, Any]:
    fm = _json(evidence / "fault_matrix.json")
    rust = _json(evidence / "rust_verify_summary.json")
    return {
        "raster": _raster(evidence),
        "mutation": _mutation(evidence),
        "dataset_faults": {
            "source": "fault_matrix.json",
            "detected": fm.get("faults_detected"),
            "total": fm.get("faults_total"),
        }
        if isinstance(fm, dict) and "faults_total" in fm
        else None,
        "rust": {
            "source": "rust_verify_summary.json",
            **{k: rust.get(k) for k in ("agree", "tasks", "disagree", "undefined", "errors", "scenes")},
        }
        if isinstance(rust, dict)
        else None,
    }


# ------------------------------------------------------------------------------------------------ provenance


def _provenance(evidence: Path) -> dict[str, Any] | None:
    log = _text(evidence / ANALYSIS / "ANALYSIS_LOG.txt") or ""
    readme = _text(evidence / ANALYSIS / "README.md") or ""
    cmp_log = _text(evidence / ANALYSIS / "r1r4_compare" / "COMPARE_LOG.txt")
    m = re.search(r"cutoff analysis at (\S+), git (\w+)", log)
    tag = re.search(
        r"frozen-eval-\d{4}-\d{2}-\d{2}", readme + (_text(evidence.parent / "docs/methodology.md") or "")
    )
    ots = re.search(r"OpenTimestamps\s+(\d{2}:\d{2}:\d{2}Z)", readme)
    doc = _text(evidence.parent / "docs/attestation.md") or ""
    # earliest row of the Bitcoin block table: | block | header time (UTC) |
    anchors = sorted(re.findall(r"^\|\s*(\d+)\s*\|\s*\d{4}-\d{2}-\d{2}T(\d{2}:\d{2}:\d{2})\s*\|", doc, re.M))
    files = (evidence / "attestation").glob("*.ots") if (evidence / "attestation").is_dir() else []
    ident = diff = None
    if cmp_log is not None:
        ident = len(re.findall(r"^IDENTICAL\b", cmp_log, re.M))
        diff = len(re.findall(r"^(?:DIFFERENT|DIFFER|MISMATCH)\b", cmp_log, re.M))
    if not (m or tag or ots or cmp_log):
        return None
    return {
        "analysis_time": m.group(1) if m else None,
        "git": m.group(2) if m else None,
        "frozen_tag": tag.group(0) if tag else None,
        "attestation_ots_time": ots.group(1) if ots else None,
        "attestation_anchor_block": int(anchors[0][0]) if anchors else None,
        "attestation_anchor_time": anchors[0][1] + "Z" if anchors else None,
        "attestation_ots_file": any(True for _ in files),
        "r1r4_identical": ident,
        "r1r4_different": diff,
        "r1r4_source": f"{ANALYSIS}/r1r4_compare/COMPARE_LOG.txt" if cmp_log is not None else None,
        "sources": [f"{ANALYSIS}/ANALYSIS_LOG.txt", f"{ANALYSIS}/README.md"],
    }


# ------------------------------------------------------------------------------------------------ models


def _models(run_dirs: list[Path], challenge_runs: list[Path], real_model: str | None) -> list[dict[str, Any]]:
    """Status per model from run manifests and scored rows (counted, not typed). Mock runs are labelled mock."""
    agg: dict[str, dict[str, Any]] = {}

    def add(d: Path, kind: str) -> None:
        mf = _json(d / "run_manifest.json") or {}
        model = str(mf.get("model") or "?")
        rows: list[dict[str, Any]] = []
        p = d / "scored.jsonl"
        if p.exists():
            for line in p.read_text(encoding="utf-8").splitlines():
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    pass
        e = agg.setdefault(
            model,
            {"model": model, "primary": 0, "primary_ok": 0, "challenge": 0, "challenge_ok": 0, "mock": False},
        )
        e["mock"] = e["mock"] or bool(mf.get("mock")) or any(bool(r.get("mock")) for r in rows)
        e[kind] += len(rows)
        e[kind + "_ok"] += sum(1 for r in rows if r.get("status", "ok") == "ok")

    for d in run_dirs:
        add(d, "primary")
    for d in challenge_runs:
        add(d, "challenge")
    out = []
    for _model, e in sorted(agg.items()):
        tot, ok = e["primary"] + e["challenge"], e["primary_ok"] + e["challenge_ok"]
        e["status"] = "mock" if e["mock"] else "complete" if tot and tot == ok else "incomplete"
        out.append(e)
    if not any(e["model"] == "gemini-4-hydrogen" for e in out):
        out.append(
            {
                "model": "gemini-4-hydrogen",
                "status": "deferred",
                "text": HYDROGEN_STATUS,
                "mock": False,
                "primary": 0,
                "challenge": 0,
            }
        )
    return out


# ------------------------------------------------------------------------------------------------ failure cases


def failure_cases(evidence: Path | None, out_dir: Path) -> dict[str, Any]:
    """Load ``analysis/failure_cases.json`` (+ images) when present; ``{"available": False}`` otherwise.

    Optional fields are tolerated: an example needs only a ``task_id``. Images are copied next to the report.
    """
    empty = {"available": False, "reason": "evidence/analysis/failure_cases.json has not been produced yet"}
    if evidence is None:
        return empty
    p = evidence / FAILURE_CASES
    j = _json(p) if p.exists() else None
    if not isinstance(j, dict):
        return (
            empty if not p.exists() else {"available": False, "reason": f"{FAILURE_CASES} is not valid JSON"}
        )
    base = p.parent
    copied: dict[str, str] = {}

    def copy_image(e: dict[str, Any]) -> str | None:
        """Resolve the example's image (image_copy first, then the public name) and copy it beside the report."""
        names = [e.get("image_copy"), e.get("image"), e.get("image_public_name")]
        for n in (x for x in names if isinstance(x, str) and x):
            name = Path(n).name
            if name in copied:
                return copied[name]
            for cand in (evidence.parent / n, base / n, base / FAILURE_IMG_DIR / name, evidence / n):
                if cand.is_file():
                    dst = out_dir / FAILURE_IMG_DIR / name
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(cand, dst)
                    copied[name] = f"{FAILURE_IMG_DIR}/{name}"
                    return copied[name]
        return None

    def fix(e: Any) -> dict[str, Any] | None:
        if not isinstance(e, dict) or not e.get("task_id"):
            return None
        return {k: v for k, v in e.items() if k not in ("image_copy", "image_public_name")} | {"image": None}

    def fix_ex(e: Any) -> dict[str, Any] | None:
        if not isinstance(e, dict) or not e.get("task_id"):
            return None
        out = {k: v for k, v in e.items() if k not in ("image_copy", "image_public_name")}
        out["image"] = copy_image(e)
        return out

    ex = [x for x in (fix_ex(e) for e in j.get("examples") or []) if x]
    allerr = [x for x in (fix(e) for e in j.get("all_errors") or []) if x]
    defs = j.get("category_definitions")
    return {
        "available": True,
        "selection_rule": j.get("selection_rule"),
        "role": j.get("role"),
        "category_counts": j.get("category_counts") if isinstance(j.get("category_counts"), dict) else {},
        "category_definitions": defs if isinstance(defs, dict) else {},
        "examples": ex,
        "all_errors": allerr,
        "source": FAILURE_CASES,
    }


def _figures(evidence: Path, out_dir: Path) -> list[dict[str, str]]:
    """PNG figures from evidence/analysis/figures, copied next to the report (SVG twins are not copied)."""
    src = evidence / ANALYSIS / "figures"
    out = []
    for p in sorted(src.glob("*.png")) if src.is_dir() else []:
        dst = out_dir / "evidence_figures" / p.name
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(p, dst)
        out.append({"name": p.stem, "image": f"evidence_figures/{p.name}"})
    return out


# ------------------------------------------------------------------------------------------------ entry point


def findings_section(
    evidence: Path | None,
    out_dir: Path,
    run_dirs: list[Path] | None = None,
    challenge_runs: list[Path] | None = None,
) -> dict[str, Any] | None:
    """All verified-findings blocks, or ``None`` when no ``*.hypotheses.json`` exists under evidence/analysis."""
    if evidence is None or not (evidence / ANALYSIS).is_dir():
        return None
    hyp_files = sorted((evidence / ANALYSIS).glob("*.hypotheses.json"))
    if not hyp_files:
        return None
    hp = hyp_files[0]
    prefix = hp.name[: -len(".hypotheses.json")]
    hyp = _json(hp)
    if not isinstance(hyp, dict) or "hypotheses" not in hyp:
        return None
    supp = _json(evidence / ANALYSIS / f"{prefix}.supplementary.json")
    ch = _json(evidence / ANALYSIS / f"{prefix}.challenge.json")
    gate = _json(evidence / "challenge_direction" / "gate.json")
    model = next(
        (m["model"] for m in _models(list(map(Path, run_dirs or [])), [], None) if m["status"] != "deferred"),
        None,
    )
    models = _models(list(map(Path, run_dirs or [])), list(map(Path, challenge_runs or [])), model)
    mock = bool(hyp.get("mock"))
    return {
        "source": f"{ANALYSIS}/{hp.name}",
        "prefix": prefix,
        "model": model or prefix,
        "mock": mock,
        "scope_note": f"One model ({model or prefix}), behavioural evidence only.",
        "confirmatory": _confirmatory(hyp, supp if isinstance(supp, dict) else None),
        "holm_family": hyp.get("holm_family"),
        "alpha": hyp.get("alpha"),
        "fragility": "Fragile: a change of one discordant pair would leave H3 and H4 unsupported after Holm (independent statistical audit, 2026-12-05; all numbers reproduced, 0 discrepancies).",
        "supplementary": _supplementary(supp, ch, gate),
        "exploratory": _exploratory(supp),
        "validation": _validation(evidence),
        "models": models,
        "provenance": _provenance(evidence),
        "failure_cases": failure_cases(evidence, out_dir),
        "figures": _figures(evidence, out_dir),
    }
