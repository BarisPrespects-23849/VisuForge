"""Confirmatory hypotheses H1-H4 exactly as pre-registered in docs/methodology.md section 3.

Input: scored rows (``evaluate.scoring.score_run``) of one model's image run, and optionally its text_only run.
Every quantity uses strict scoring (any non-``ok`` status is wrong). Each test first checks its pre-registered
minimum-sample condition; an ineligible test is reported (estimate included) but marked exploratory and left out
of the Holm correction. The SHA-256 of this file is recorded in the freeze record (methodology section 12).
"""

from __future__ import annotations

import math
from collections import defaultdict
from typing import Any

import numpy as np

from visuforge.metrics import cluster_id, compare_runs, matched_trap_metrics, wilson_ci

TERMINAL = {"ok", "invalid", "truncated", "refusal"}
H2_FAMILIES = ("count", "flow", "isolation", "reach_set", "route_gates")
H2_BANDS = {"low": (1, 2), "high": (4, 5)}
H2_N_BOOT = 10_000
ALPHA = 0.05
PREDICTED_SIGN = "positive"  # all four estimands are oriented so that the hypothesis predicts > 0


# ---------------------------------------------------------------- tests
def fisher_exact_two_sided(a: int, b: int, c: int, d: int) -> float:
    """Two-sided Fisher exact p for [[a, b], [c, d]]: sum of hypergeometric probabilities <= the observed one."""
    r1, c1, n = a + b, a + c, a + b + c + d
    lo, hi = max(0, r1 + c1 - n), min(r1, c1)
    denom = math.comb(n, c1)

    def pmf(x: int) -> float:
        return math.comb(r1, x) * math.comb(n - r1, c1 - x) / denom

    p_obs = pmf(a)
    p = sum(q for x in range(lo, hi + 1) if (q := pmf(x)) <= p_obs * (1 + 1e-7))
    return min(1.0, p)


def holm(pvals: dict[str, float]) -> dict[str, float]:
    """Holm step-down adjusted p-values (monotone, capped at 1)."""
    order = sorted(pvals, key=lambda k: (pvals[k], k))
    m, out, run = len(order), {}, 0.0
    for i, k in enumerate(order):
        run = max(run, min(1.0, (m - i) * pvals[k]))
        out[k] = run
    return out


# ---------------------------------------------------------------- H1
def h1(img: list[dict[str, Any]], txt: list[dict[str, Any]] | None) -> dict[str, Any]:
    if txt is None:
        return {"tested": False, "eligible": False, "reason": "no text_only run (Tier A)"}
    cmp = compare_runs(img, txt, "image", "text_only")
    a = {r["task_id"]: r for r in img}
    b = {r["task_id"]: r for r in txt}
    both_terminal = sum(
        1 for t in set(a) & set(b) if a[t]["status"] in TERMINAL and b[t]["status"] in TERMINAL
    )
    return {
        "tested": True,
        "eligible": both_terminal >= 100,
        "min_sample": "|S1| >= 100 tasks with a terminal row in both conditions",
        "n_shared": cmp["n_shared"],
        "n_shared_terminal": both_terminal,
        "estimate": cmp["accuracy_diff"],
        "ci95": cmp["diff_ci95"],
        "p": cmp["mcnemar_exact_p"],
        "detail": {k: cmp[k] for k in ("acc_a", "acc_b", "a_correct_b_wrong", "a_wrong_b_correct")},
        "test": "exact two-sided McNemar (image vs text_only, shared task ids)",
    }


# ---------------------------------------------------------------- H2
def _d2(counts: np.ndarray) -> tuple[float | None, list[int]]:
    """counts[f, band, (n, k)] -> (D2, kept family indices). Families lacking rows in either band are dropped."""
    keep = [f for f in range(counts.shape[0]) if counts[f, 0, 0] > 0 and counts[f, 1, 0] > 0]
    if not keep:
        return None, keep
    w = np.array([counts[f, 0, 0] + counts[f, 1, 0] for f in keep], dtype=float)
    w /= w.sum()
    diffs = [counts[f, 0, 1] / counts[f, 0, 0] - counts[f, 1, 1] / counts[f, 1, 0] for f in keep]
    return float(np.dot(w, diffs)), keep


def h2(img: list[dict[str, Any]], n_boot: int = H2_N_BOOT, seed: int = 0) -> dict[str, Any]:
    rows = [r for r in img if r["family"] in H2_FAMILIES]
    band_of = {lv: i for i, (_, lvs) in enumerate(H2_BANDS.items()) for lv in lvs}
    rows = [r for r in rows if r["level"] in band_of]
    clusters = sorted({cluster_id(r) for r in rows})
    cidx = {c: i for i, c in enumerate(clusters)}
    fidx = {f: i for i, f in enumerate(H2_FAMILIES)}
    per = np.zeros((len(clusters), len(H2_FAMILIES), 2, 2))
    for r in rows:
        cell = per[cidx[cluster_id(r)], fidx[r["family"]], band_of[r["level"]]]
        cell[0] += 1
        cell[1] += bool(r["correct"])
    total = per.sum(axis=0)
    est, keep = _d2(total)
    n_term = {
        b: sum(1 for r in rows if band_of[r["level"]] == i and r["status"] in TERMINAL)
        for i, b in enumerate(H2_BANDS)
    }
    out: dict[str, Any] = {
        "tested": True,
        "eligible": all(v >= 100 for v in n_term.values()),
        "min_sample": "each band >= 100 terminal image rows from families " + ",".join(H2_FAMILIES),
        "n_terminal_by_band": n_term,
        "families_used": [H2_FAMILIES[f] for f in keep],
        "families_dropped": [f for i, f in enumerate(H2_FAMILIES) if i not in keep],
        "per_family": {
            H2_FAMILIES[f]: {
                b: {
                    "n": int(total[f, i, 0]),
                    "acc": float(total[f, i, 1] / total[f, i, 0]) if total[f, i, 0] else None,
                }
                for i, b in enumerate(H2_BANDS)
            }
            for f in range(len(H2_FAMILIES))
        },
        "estimate": est,
        "test": f"cluster bootstrap ({n_boot} resamples, seed {seed}); p = min(1, 2*min(P(D*<=0), P(D*>=0)))",
    }
    if est is None or not clusters:
        out.update({"ci95": None, "p": None})
        return out
    rng = np.random.default_rng(seed)
    boots = []
    for _ in range(n_boot):
        pick = rng.integers(0, len(clusters), len(clusters))
        d, _k = _d2(per[pick].sum(axis=0))
        if d is not None:
            boots.append(d)
    bs = np.asarray(boots)
    out["ci95"] = [float(np.quantile(bs, 0.025)), float(np.quantile(bs, 0.975))]
    out["p"] = float(min(1.0, 2 * min((bs <= 0).mean(), (bs >= 0).mean())))
    out["n_boot_valid"] = len(boots)
    out["per_level"] = {
        str(lv): {
            "n": len(rs := [r for r in img if r["level"] == lv]),
            "acc": sum(r["correct"] for r in rs) / len(rs) if rs else None,
            "ci95": wilson_ci(sum(r["correct"] for r in rs), len(rs)),
        }
        for lv in sorted({r["level"] for r in img})
    }
    return out


# ---------------------------------------------------------------- H3
def h3(img: list[dict[str, Any]]) -> dict[str, Any]:
    m = matched_trap_metrics(img).get("_pooled")
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in img:
        if r.get("match"):
            groups[r["match"]["group_id"]].append(r)
    n_rows = sum(len(v) for v in groups.values())
    complete_terminal = sum(
        1 for v in groups.values() if len(v) == 2 and all(r["status"] in TERMINAL for r in v)
    )
    if m is None:
        return {"tested": False, "eligible": False, "reason": "no matched groups in run"}
    return {
        "tested": True,
        "eligible": n_rows == 74 and complete_terminal >= 33,
        "min_sample": "all 74 matched rows planned and >= 33 of 37 groups with both members terminal",
        "n_matched_rows": n_rows,
        "n_groups_both_terminal": complete_terminal,
        "estimate": m["paired_difference_control_minus_trap"],
        "p": m["mcnemar_exact_p"],
        "ci95": None,
        "detail": {k: m[k] for k in ("n", "b", "c", "trap_accuracy", "control_accuracy")},
        "test": "exact two-sided McNemar on pooled matched groups (b = control right & trap wrong)",
    }


# ---------------------------------------------------------------- H4
def h4(img: list[dict[str, Any]]) -> dict[str, Any]:
    pairs: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for r in img:
        if r.get("pair"):
            pairs[r["pair"]["pair_id"]][r["pair"]["role"]] = r
    cnt = {"sensitivity": [0, 0], "invariance": [0, 0]}  # [identical, not identical] over both-ok pairs
    excluded = {"sensitivity": 0, "invariance": 0}
    for d in pairs.values():
        if set(d) != {"base", "variant"}:
            continue
        kind = d["base"]["pair"]["kind"]
        if not (d["base"]["status"] == "ok" and d["variant"]["status"] == "ok"):
            excluded[kind] += 1
            continue
        cnt[kind][0 if d["base"]["parsed"] == d["variant"]["parsed"] else 1] += 1
    ns, ni = sum(cnt["sensitivity"]), sum(cnt["invariance"])
    i_s = cnt["sensitivity"][0] / ns if ns else None
    i_i = cnt["invariance"][0] / ni if ni else None
    est = i_i - i_s if (i_s is not None and i_i is not None) else None
    return {
        "tested": True,
        "eligible": ns >= 40 and ni >= 20,
        "min_sample": ">= 40 sensitivity and >= 20 invariance pairs with both members ok",
        "n_sensitivity_both_ok": ns,
        "n_invariance_both_ok": ni,
        "excluded_not_both_ok": excluded,
        "I_sens": i_s,
        "I_sens_ci95": wilson_ci(cnt["sensitivity"][0], ns),
        "I_inv": i_i,
        "I_inv_ci95": wilson_ci(cnt["invariance"][0], ni),
        "estimate": est,
        "ci95": None,
        "p": fisher_exact_two_sided(*cnt["invariance"], *cnt["sensitivity"]) if ns and ni else None,
        "test": "Fisher exact two-sided, pair kind x identical answers",
    }


# ---------------------------------------------------------------- all
def merge_runs(runs: list[list[dict[str, Any]]]) -> list[dict[str, Any]]:
    """Union of one model's image runs over disjoint or overlapping subsets (one row per task).

    Overlapping tasks come from the shared response cache, so their rows must agree; a disagreement means two
    different answers were collected for one task and is an error, never silently resolved.
    """
    out: dict[str, dict[str, Any]] = {}
    models = {(r.get("provider"), r.get("model"), r.get("condition")) for rows in runs for r in rows}
    if len(models) > 1:
        raise ValueError(f"runs mix providers/models/conditions: {sorted(map(str, models))}")
    for rows in runs:
        for r in rows:
            prev = out.get(r["task_id"])
            if prev is not None and prev["status"] != "missing" and r["status"] != "missing":
                if (prev["status"], prev.get("parsed")) != (r["status"], r.get("parsed")):
                    raise ValueError(f"task {r['task_id']} has different answers in two runs")
            if prev is None or prev["status"] == "missing":
                out[r["task_id"]] = r
    return [out[k] for k in sorted(out)]


def confirmatory(img: list[dict[str, Any]], txt: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    res = {"H1": h1(img, txt), "H2": h2(img), "H3": h3(img), "H4": h4(img)}
    elig = {k: v["p"] for k, v in res.items() if v.get("eligible") and v.get("p") is not None}
    adj = holm(elig)
    for k, v in res.items():
        v["role"] = "confirmatory" if k in elig else "exploratory (minimum-sample condition not met)"
        v["p_holm"] = adj.get(k)
        v["supported"] = (
            bool(k in adj and adj[k] < ALPHA and v["estimate"] is not None and v["estimate"] > 0)
            if k in elig
            else None
        )
    mock = any(r.get("mock") for r in img + (txt or []))
    out = {
        "mock": mock,
        "alpha": ALPHA,
        "holm_family": sorted(elig),
        "hypotheses": res,
        "decision_rule": "supported iff Holm-adjusted p < 0.05 and estimate > 0 (predicted sign)",
    }
    if mock:
        out["warning"] = "MOCK RUN: not model performance."
    return out
