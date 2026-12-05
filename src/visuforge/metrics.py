"""Evaluation metrics over scored rows (see `DEFINITIONS`). Pure functions; stats via math/numpy only."""

from __future__ import annotations

import json
import math
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from typing import Any

import numpy as np

Z95 = 1.959963984540054
STATUSES = ("ok", "invalid", "truncated", "refusal", "api_error", "timeout", "missing")

DEFINITIONS: dict[str, str] = {
    "n": "number of planned tasks in the run (one scored row each, including missing/failed requests)",
    "strict_accuracy": "correct / n. Every non-ok status (invalid, truncated, refusal, api_error, timeout, missing) counts wrong",
    "conditional_accuracy": "correct / n_ok, where n_ok = rows with status == ok (a FINAL line parsed into the "
    "expected answer type); null when n_ok == 0",
    "status_counts": "rows per status; denominator n",
    "ci95": "Wilson score 95% interval for the accuracy it accompanies, same numerator and denominator",
    "cluster_bootstrap_ci95": "percentile 95% interval of strict accuracy, resampling clusters (scene, or the whole counterfactual pair) "
    "with replacement, 2000 resamples, seed 0",
    "by_family / by_level / by_answer_type": "same accuracy definitions restricted to the rows in that group",
    "trap_vs_control": "per family: trap = rows with >=1 trap tag; control = rows with no trap tag in the same "
    "family. by_trap_tag: rows carrying tag T vs untagged rows of the families in which T occurs (pools flow, "
    "descriptive only). by_family_and_tag_excl_flow: within one non-flow family, rows with tag T vs that "
    "family's untagged rows (exploratory; the confirmatory H3 is matched_traps._pooled, ADR-008)",
    "chance_baselines": "per family: majority = share of the most frequent canonical reference among the family's "
    "rows (accuracy of always answering it); uniform_bool = 0.5 for yes/no families, else null",
    "pairs.sensitivity": "pairs (base+variant both in run) of kind sensitivity; both_correct_rate = pairs with both "
    "correct / n_pairs; chance_both_correct = 0.25 for bool answers (independent coin flips), else null",
    "pairs.invariance": "pairs of kind invariance; consistency = pairs where both are status ok and parsed answers "
    "are equal / n_pairs; both_correct_rate = both correct / n_pairs",
    "hallucination": "label_set rows with status ok: rate = rows predicting >=1 label not present in the scene / "
    "n_ok_label_set; mean_jaccard = mean Jaccard(pred, reference) over the same rows (both empty = 1). "
    "all_label_types repeats the rate over label, label_set and label_seq rows with status ok",
    "latency_s": "p50/p95 of latency_s over rows that have one (cached rows carry the original request latency)",
    "tokens": "sums of input/output tokens over rows that report them; rows_without_tokens counts the rest",
    "cost_usd_est": "sum of per-row cost estimates (configured prices only); rows_without_cost counts rows with no "
    "estimate, so the total is a lower bound whenever rows_without_cost > 0",
    "comparison": "paired over task_ids present in both runs: accuracy_diff = strict acc A - strict acc B; "
    "b = A correct & B wrong, c = A wrong & B correct; mcnemar_exact_p = two-sided exact binomial test of b vs "
    "c (min(1, 2*P[X<=min(b,c)]), X~Bin(b+c, 0.5)); diff_ci95 = scene-cluster bootstrap of the paired difference",
    "mock": "true when any row came from the mock provider; such numbers are NOT model performance",
}


# ---------------------------------------------------------------- statistics helpers
def wilson_ci(k: int, n: int, z: float = Z95) -> list[float] | None:
    if n <= 0:
        return None
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return [max(0.0, centre - half), min(1.0, centre + half)]


def mcnemar_exact(b: int, c: int) -> float:
    """Two-sided exact McNemar p-value for discordant counts b and c."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / 2**n
    return min(1.0, 2 * tail)


def bootstrap_ci(
    values: Iterable[float],
    clusters: Iterable[str],
    stat: Callable[[np.ndarray], float] = np.mean,
    n_boot: int = 2000,
    seed: int = 0,
    alpha: float = 0.05,
) -> list[float] | None:
    """Percentile CI of ``stat`` with whole clusters resampled with replacement (seeded)."""
    vals = np.asarray(list(values), dtype=float)
    cl = list(clusters)
    if len(vals) == 0:
        return None
    ids = sorted(set(cl))
    groups = [vals[[i for i, c in enumerate(cl) if c == g]] for g in ids]
    rng = np.random.default_rng(seed)
    stats = np.empty(n_boot)
    for b in range(n_boot):
        pick = rng.integers(0, len(groups), len(groups))
        stats[b] = stat(np.concatenate([groups[i] for i in pick]))
    return [float(np.quantile(stats, alpha / 2)), float(np.quantile(stats, 1 - alpha / 2))]


def percentile(xs: list[float], q: float) -> float | None:
    return float(np.percentile(np.asarray(xs, dtype=float), q)) if xs else None


# ---------------------------------------------------------------- metric blocks
def accuracy_block(rows: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(rows)
    k = sum(1 for r in rows if r["correct"])
    status = Counter(r["status"] for r in rows)
    n_ok = status.get("ok", 0)
    k_ok = sum(1 for r in rows if r["correct"] and r["status"] == "ok")
    return {
        "n": n,
        "correct": k,
        "strict_accuracy": k / n if n else None,
        "strict_ci95": wilson_ci(k, n),
        "n_ok": n_ok,
        "conditional_accuracy": k_ok / n_ok if n_ok else None,
        "conditional_ci95": wilson_ci(k_ok, n_ok),
        "status_counts": {s: status.get(s, 0) for s in STATUSES},
    }


def _group(rows: list[dict[str, Any]], key: Callable[[dict[str, Any]], Any]) -> dict[str, Any]:
    g: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        g[str(key(r))].append(r)
    return {k: accuracy_block(v) for k, v in sorted(g.items())}


def _freeze(v: Any) -> str:
    return json.dumps(v, sort_keys=True)


def chance_baselines(rows: list[dict[str, Any]]) -> dict[str, Any]:
    out = {}
    fam: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        fam[r["family"]].append(r)
    for f, rs in sorted(fam.items()):
        cnt = Counter(_freeze(r["reference"]) for r in rs)
        top, top_n = cnt.most_common(1)[0]
        out[f] = {
            "n": len(rs),
            "majority_answer": json.loads(top),
            "majority_baseline": top_n / len(rs),
            "uniform_bool": 0.5 if rs[0]["answer_type"] == "bool" else None,
        }
    return out


def trap_metrics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    by_family = {}
    fam: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        fam[r["family"]].append(r)
    for f, rs in sorted(fam.items()):
        by_family[f] = {
            "trap": accuracy_block([r for r in rs if r["traps"]]),
            "control": accuracy_block([r for r in rs if not r["traps"]]),
        }
    by_tag = {}
    for tag in sorted({t for r in rows for t in r["traps"]}):
        tagged = [r for r in rows if tag in r["traps"]]
        fams = {r["family"] for r in tagged}
        by_tag[tag] = {
            "families": sorted(fams),
            "trap": accuracy_block(tagged),
            "control": accuracy_block([r for r in rows if r["family"] in fams and not r["traps"]]),
        }
    # Confirmatory H3 view: per family x tag, excluding FLOW, where trap status is confounded with the answer
    # (every misreading only adds connectivity, so flow traps are always "no"; docs/methodology.md).
    by_family_tag = {}
    for f, rs in sorted(fam.items()):
        if f == "flow":
            continue
        control = [r for r in rs if not r["traps"]]
        for tag in sorted({t for r in rs for t in r["traps"]}):
            by_family_tag[f"{f}:{tag}"] = {
                "trap": accuracy_block([r for r in rs if tag in r["traps"]]),
                "control": accuracy_block(control),
            }
    return {
        "by_family": by_family,
        "by_trap_tag": by_tag,
        "by_family_and_tag_excl_flow": by_family_tag,
        "note": "by_trap_tag pools families incl. flow (answer-confounded; descriptive). "
        "Use by_family / by_family_and_tag_excl_flow for H3.",
    }


def cluster_id(r: dict[str, Any]) -> str:
    """Resampling unit for the bootstrap: a counterfactual pair's two scenes are one cluster (they share a
    graph), and so are the two members of a matched group (same scene); otherwise the scene."""
    if r.get("pair"):
        return "pair:" + r["pair"]["pair_id"]
    return "scene:" + str(r.get("scene_id", r.get("task_id")))


def matched_trap_metrics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Confirmatory H3: within-scene matched trap-control pairs, one misreading operator per group.

    Per operator: n_pairs (both members scored), trap/control accuracy, discordant counts
    b = control correct & trap wrong, c = trap correct & control wrong, exact two-sided McNemar p,
    and the paired difference (control - trap accuracy). Groups with a missing member are counted, not used.
    """
    groups: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for r in rows:
        m = r.get("match")
        if m:
            groups[m["group_id"]][m["role"]] = r
    by_op: dict[str, dict[str, int]] = defaultdict(
        lambda: {"n": 0, "trap_ok": 0, "ctrl_ok": 0, "b": 0, "c": 0, "incomplete": 0}
    )
    for g in groups.values():
        if set(g) != {"trap", "control"}:
            anyrow = next(iter(g.values()))
            by_op[anyrow["match"]["operator"]]["incomplete"] += 1
            continue
        t, c = g["trap"], g["control"]
        d = by_op[t["match"]["operator"]]
        d["n"] += 1
        d["trap_ok"] += bool(t["correct"])
        d["ctrl_ok"] += bool(c["correct"])
        d["b"] += bool(c["correct"]) and not t["correct"]
        d["c"] += bool(t["correct"]) and not c["correct"]
    if by_op:  # confirmatory H3 (ADR-008): all operators pooled; per-operator entries are exploratory
        pooled = {
            k: sum(d[k] for d in by_op.values()) for k in ("n", "trap_ok", "ctrl_ok", "b", "c", "incomplete")
        }
        by_op = {**by_op, "_pooled": pooled}
    out = {}
    for op, d in sorted(by_op.items()):
        n = d["n"]
        out[op] = {
            **d,
            "trap_accuracy": d["trap_ok"] / n if n else None,
            "control_accuracy": d["ctrl_ok"] / n if n else None,
            "trap_ci95": wilson_ci(d["trap_ok"], n),
            "control_ci95": wilson_ci(d["ctrl_ok"], n),
            "paired_difference_control_minus_trap": (d["ctrl_ok"] - d["trap_ok"]) / n if n else None,
            "mcnemar_exact_p": mcnemar_exact(d["b"], d["c"]) if n else None,
        }
    return out


def pair_metrics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    pairs: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for r in rows:
        if r.get("pair"):
            pairs[r["pair"]["pair_id"]][r["pair"]["role"]] = r
    sens, inv = [], []
    for _pid, d in sorted(pairs.items()):
        if "base" not in d or "variant" not in d:
            continue
        (sens if d["base"]["pair"]["kind"] == "sensitivity" else inv).append(d)
    n_s = len(sens)
    both_s = sum(1 for d in sens if d["base"]["correct"] and d["variant"]["correct"])
    bool_s = bool(sens) and all(d["base"]["answer_type"] == "bool" for d in sens)
    n_i = len(inv)
    both_i = sum(1 for d in inv if d["base"]["correct"] and d["variant"]["correct"])
    cons = sum(
        1
        for d in inv
        if d["base"]["status"] == "ok"
        and d["variant"]["status"] == "ok"
        and d["base"]["parsed"] == d["variant"]["parsed"]
    )
    return {
        "sensitivity": {
            "n_pairs": n_s,
            "both_correct": both_s,
            "both_correct_rate": both_s / n_s if n_s else None,
            "both_correct_ci95": wilson_ci(both_s, n_s),
            "chance_both_correct": 0.25 if bool_s else None,
        },
        "invariance": {
            "n_pairs": n_i,
            "consistent": cons,
            "consistency": cons / n_i if n_i else None,
            "consistency_ci95": wilson_ci(cons, n_i),
            "both_correct": both_i,
            "both_correct_rate": both_i / n_i if n_i else None,
        },
    }


def hallucination_metrics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    def block(rs: list[dict[str, Any]]) -> dict[str, Any]:
        h = sum(1 for r in rs if r.get("hallucinated_labels"))
        return {"n": len(rs), "with_hallucination": h, "rate": h / len(rs) if rs else None}

    ok = [r for r in rows if r["status"] == "ok"]
    sets = [r for r in ok if r["answer_type"] == "label_set"]
    jac = [r["jaccard"] for r in sets if r.get("jaccard") is not None]
    return {
        "label_set": {**block(sets), "mean_jaccard": float(np.mean(jac)) if jac else None},
        "all_label_types": block([r for r in ok if r["answer_type"] in ("label", "label_set", "label_seq")]),
    }


def usage_metrics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    lat = [r["latency_s"] for r in rows if r.get("latency_s") is not None]
    tin = [r["input_tokens"] for r in rows if r.get("input_tokens") is not None]
    tout = [r["output_tokens"] for r in rows if r.get("output_tokens") is not None]
    cost = [r["cost_usd_est"] for r in rows if r.get("cost_usd_est") is not None]
    return {
        "latency_s": {"n": len(lat), "p50": percentile(lat, 50), "p95": percentile(lat, 95)},
        "tokens": {
            "input_total": int(sum(tin)),
            "output_total": int(sum(tout)),
            "rows_without_tokens": sum(
                1 for r in rows if r.get("input_tokens") is None or r.get("output_tokens") is None
            ),
        },
        "cost_usd_est": {
            "total": float(sum(cost)) if cost else None,
            "rows_without_cost": len(rows) - len(cost),
        },
    }


def compute_metrics(rows: list[dict[str, Any]], run_manifest: dict[str, Any] | None = None) -> dict[str, Any]:
    mock = any(r.get("mock") for r in rows) or bool((run_manifest or {}).get("mock"))
    overall = accuracy_block(rows)
    overall["cluster_bootstrap_ci95"] = bootstrap_ci(
        [float(r["correct"]) for r in rows], [cluster_id(r) for r in rows]
    )
    out: dict[str, Any] = {
        "mock": mock,
        "run": {
            k: (run_manifest or {}).get(k)
            for k in (
                "run_id",
                "provider",
                "model",
                "condition",
                "prompt_version",
                "prompt_sha256",
                "dataset_public_tasks_sha256",
            )
        },
        "overall": overall,
        "by_family": _group(rows, lambda r: r["family"]),
        "by_level": _group(rows, lambda r: r["level"]),
        "by_answer_type": _group(rows, lambda r: r["answer_type"]),
        "traps": trap_metrics(rows),
        "matched_traps": matched_trap_metrics(rows),
        "chance_baselines": chance_baselines(rows) if rows else {},
        "pairs": pair_metrics(rows),
        "hallucination": hallucination_metrics(rows),
        **usage_metrics(rows),
        "definitions": DEFINITIONS,
    }
    if mock:
        out["warning"] = "MOCK RUN: produced by the offline mock provider. Not model performance."
    return out


def compare_runs(
    rows_a: list[dict[str, Any]], rows_b: list[dict[str, Any]], label_a: str = "A", label_b: str = "B"
) -> dict[str, Any]:
    """Paired comparison on shared task_ids (image vs text_only, or model vs model)."""
    a = {r["task_id"]: r for r in rows_a}
    b = {r["task_id"]: r for r in rows_b}
    shared = sorted(set(a) & set(b))
    n = len(shared)
    ca = [bool(a[t]["correct"]) for t in shared]
    cb = [bool(b[t]["correct"]) for t in shared]
    disc_b = sum(1 for x, y in zip(ca, cb, strict=True) if x and not y)
    disc_c = sum(1 for x, y in zip(ca, cb, strict=True) if y and not x)
    diffs = [float(x) - float(y) for x, y in zip(ca, cb, strict=True)]
    return {
        "a": label_a,
        "b": label_b,
        "n_shared": n,
        "only_in_a": len(set(a) - set(b)),
        "only_in_b": len(set(b) - set(a)),
        "acc_a": sum(ca) / n if n else None,
        "acc_b": sum(cb) / n if n else None,
        "accuracy_diff": (sum(ca) - sum(cb)) / n if n else None,
        "diff_ci95": bootstrap_ci(diffs, [cluster_id(a[t]) for t in shared]),
        "a_correct_b_wrong": disc_b,
        "a_wrong_b_correct": disc_c,
        "both_correct": sum(1 for x, y in zip(ca, cb, strict=True) if x and y),
        "both_wrong": sum(1 for x, y in zip(ca, cb, strict=True) if not x and not y),
        "mcnemar_exact_p": mcnemar_exact(disc_b, disc_c),
        "mock": any(r.get("mock") for r in rows_a + rows_b),
    }
