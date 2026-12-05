"""Supplementary analysis (NOT confirmatory): items methodology section 3 promises but the frozen
`evaluate/hypotheses.py` does not compute (methodology addendum v2.2, written before any test-split result was seen).

Confirmatory verdicts come only from `visuforge eval hypotheses` (frozen code). This script reuses that code
unchanged and adds:
  - completeness: non-terminal (api_error / timeout / missing) rows per analysis unit
  - H3: 95% CI for delta3 (Newcombe paired method 10); the same McNemar test restricted to groups with both
        members `ok`
  - H4: 95% CI for delta4 = I_inv - I_sens (Newcombe hybrid score interval, independent proportions)
  - H2: D2 on single tasks only (pair and matched rows removed); exploratory
  - terminal rows only: the frozen H1-H4 code rerun without infrastructure failures (methodology 11b.1)
  - `exploratory_11b3` (EXPLORATORY/SUPPLEMENTARY, methodology 11b.3, after the 2026-12-04 audit): H3 on the
        matched groups that are not ignore_direction (item 2); wrong count answers equal to reference + 1 per
        count class (item 4); plant-cluster bootstrap accuracy intervals (item 6); the H4 "no pair-specific
        behaviour" simulated reference from observed member accuracy (item 7, audit M1)

Usage: uv run python scripts/supplementary_analysis.py --dataset outputs/benchmark --run RUN [--run RUN ...]
       [--text-run RUN] --out FILE.json
"""

from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any

from visuforge.evaluate.hypotheses import H2_FAMILIES, TERMINAL, confirmatory, h2, h3, h4, merge_runs
from visuforge.evaluate.scoring import score_run
from visuforge.metrics import mcnemar_exact, wilson_ci


def completeness(img: list[dict[str, Any]], txt: list[dict[str, Any]] | None) -> dict[str, Any]:
    def nonterm(rows):
        return sum(1 for r in rows if r["status"] not in TERMINAL)

    out = {
        "image_rows": len(img),
        "image_non_terminal": nonterm(img),
        "H3_matched_rows_non_terminal": nonterm([r for r in img if r.get("match")]),
        "H4_pair_rows_non_terminal": nonterm([r for r in img if r.get("pair")]),
        "H2_band_rows_non_terminal": nonterm(
            [r for r in img if r["level"] in (1, 2, 4, 5) and r["family"] in H2_FAMILIES]
        ),
    }
    if txt is not None:
        out.update({"text_rows": len(txt), "text_non_terminal": nonterm(txt)})
    out["complete"] = out["image_non_terminal"] == 0 and (txt is None or out["text_non_terminal"] == 0)
    return out


def _groups(img):
    g: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for r in img:
        if r.get("match"):
            g[r["match"]["group_id"]][r["match"]["role"]] = r
    return [v for _, v in sorted(g.items()) if set(v) == {"trap", "control"}]


def _right(r):
    return r["status"] == "ok" and bool(r.get("correct"))


def newcombe_paired_ci(a: int, b: int, c: int, d: int) -> list[float] | None:
    """Newcombe (1998) method 10 for a difference of PAIRED proportions p1 - p2, p1 = (a+b)/n, p2 = (a+c)/n.

    a = both right, b = first right only, c = second right only, d = both wrong. Wilson limits per margin with
    Newcombe's adjusted correlation phi = C / sqrt(A). Checked against the PSI CAMIS worked example
    (20, 15, 6, 5 -> 0.002602, 0.369943), where phi = 0.
    """
    n = a + b + c + d
    if not n:
        return None
    p1, p2 = (a + b) / n, (a + c) / n
    l1, u1 = wilson_ci(a + b, n)
    l2, u2 = wilson_ci(a + c, n)
    big_a = (a + b) * (c + d) * (a + c) * (b + d)
    big_b = a * d - b * c
    cc = big_b - n / 2 if big_b > n / 2 else (0.0 if big_b >= 0 else big_b)
    phi = cc / math.sqrt(big_a) if big_a else 0.0
    th = p1 - p2
    lo = th - math.sqrt(max(0.0, (p1 - l1) ** 2 - 2 * phi * (p1 - l1) * (u2 - p2) + (u2 - p2) ** 2))
    hi = th + math.sqrt(max(0.0, (p2 - l2) ** 2 - 2 * phi * (p2 - l2) * (u1 - p1) + (u1 - p1) ** 2))
    return [lo, hi]


def _cells(groups):
    """(a, b, c, d) = (both right, control only, trap only, both wrong) over complete matched groups."""
    a = sum(1 for g in groups if _right(g["control"]) and _right(g["trap"]))
    b = sum(1 for g in groups if _right(g["control"]) and not _right(g["trap"]))
    c = sum(1 for g in groups if _right(g["trap"]) and not _right(g["control"]))
    return a, b, c, len(groups) - a - b - c


def h3_supplement(img: list[dict[str, Any]]) -> dict[str, Any]:
    gs = _groups(img)
    if not gs:
        return {"n_groups": 0}
    a, b, c, d = _cells(gs)
    ok = [g for g in gs if g["trap"]["status"] == "ok" and g["control"]["status"] == "ok"]
    oa, ob, oc, od = _cells(ok)
    return {
        "n_groups": len(gs),
        "delta3": (b - c) / len(gs),
        "delta3_ci95_newcombe_paired": newcombe_paired_ci(a, b, c, d),
        "both_ok_only": {
            "n_groups": len(ok),
            "b": ob,
            "c": oc,
            "delta3": (ob - oc) / len(ok) if ok else None,
            "delta3_ci95_newcombe_paired": newcombe_paired_ci(oa, ob, oc, od) if ok else None,
            "mcnemar_exact_p": mcnemar_exact(ob, oc) if ok else None,
        },
    }


def newcombe_diff_ci(x1: int, n1: int, x2: int, n2: int) -> list[float] | None:
    """Newcombe (1998) method 10 hybrid score interval for p1 - p2."""
    if not n1 or not n2:
        return None
    l1, u1 = wilson_ci(x1, n1)
    l2, u2 = wilson_ci(x2, n2)
    p1, p2 = x1 / n1, x2 / n2
    d = p1 - p2
    lo = d - math.sqrt((p1 - l1) ** 2 + (u2 - p2) ** 2)
    hi = d + math.sqrt((u1 - p1) ** 2 + (p2 - l2) ** 2)
    return [lo, hi]


def h4_supplement(img: list[dict[str, Any]]) -> dict[str, Any]:
    r = h4(img)  # frozen computation, reused unchanged
    ns, ni = r["n_sensitivity_both_ok"], r["n_invariance_both_ok"]
    if not ns or not ni:
        return {"delta4_ci95_newcombe": None}
    xs, xi = round(r["I_sens"] * ns), round(r["I_inv"] * ni)
    return {
        "delta4": r["estimate"],
        "delta4_ci95_newcombe": newcombe_diff_ci(xi, ni, xs, ns),
        "insensitivity_rate_I_sens": r["I_sens"],
        "I_sens_ci95": r["I_sens_ci95"],
    }


def h2_singles(img: list[dict[str, Any]]) -> dict[str, Any]:
    singles = [r for r in img if not r.get("pair") and not r.get("match")]
    r = h2(singles)
    out = {
        k: r.get(k)
        for k in ("estimate", "ci95", "p", "n_terminal_by_band", "families_used", "families_dropped")
    }
    out["role"] = "exploratory (sensitivity analysis; H2 minimum sample does not apply)"
    return out


def terminal_only(img: list[dict[str, Any]], txt: list[dict[str, Any]] | None) -> dict[str, Any]:
    """Frozen H1-H4 computations rerun with infrastructure failures (api_error / timeout / missing) removed (11b.1).

    Reports estimate, CI and raw p only. Minimum-sample checks and Holm are NOT re-applied: removing rows would
    trip count rules (e.g. H3's 74-row rule) and shrink the Holm family, making p_holm incomparable with the
    confirmatory run (audit pass 2, methodology 11b.2). A group or pair that loses a member drops out.
    """
    keep = [r for r in img if r["status"] in TERMINAL]
    keep_t = [r for r in txt if r["status"] in TERMINAL] if txt is not None else None
    res = confirmatory(keep, keep_t)["hypotheses"]
    return {
        "role": "supplementary; no verdicts, no Holm, no minimum-sample checks",
        "removed_image_rows": len(img) - len(keep),
        "removed_text_rows": (len(txt) - len(keep_t)) if txt is not None else None,
        "hypotheses": {k: {f: v.get(f) for f in ("estimate", "ci95", "p")} for k, v in res.items()},
    }


# ================================================================ methodology 11b.3 (EXPLORATORY / SUPPLEMENTARY)
EXPLORATORY_11B3 = (
    "EXPLORATORY/SUPPLEMENTARY (methodology 11b.3, added after the 2026-12-04 adversarial audit): not "
    "confirmatory; no Holm adjustment, no minimum-sample check, no verdict. Confirmatory verdicts come only from "
    "the frozen `visuforge eval hypotheses` output."
)
N_BOOT_PLANT = 10_000
H4_SIM_REPS = 4_000


def h3_non_ignore_direction(img: list[dict[str, Any]]) -> dict[str, Any]:
    """11b.3 item 2: the H3 McNemar test on the matched groups whose operator is not ``ignore_direction``.

    Estimate and raw p come from the frozen ``hypotheses.h3`` (-> ``metrics.matched_trap_metrics`` ->
    ``metrics.mcnemar_exact``) applied to those groups' rows; the interval is the 11b.2 Newcombe paired interval.
    Per operator likewise (all operators, exploratory as in methodology section 3).
    """

    def block(rows: list[dict[str, Any]]) -> dict[str, Any]:
        gs = _groups(rows)
        if not gs:
            return {"n_groups": 0}
        fr = h3(rows)  # frozen computation, reused unchanged (its `eligible` flag is meaningless here)
        a, b, c, d = _cells(gs)
        return {
            "n_groups": len(gs),
            "b_control_right_trap_wrong": fr["detail"]["b"],
            "c_trap_right_control_wrong": fr["detail"]["c"],
            "delta3": fr["estimate"],
            "delta3_ci95_newcombe_paired": newcombe_paired_ci(a, b, c, d),
            "mcnemar_exact_p_raw": fr["p"],
        }

    matched = [r for r in img if r.get("match")]
    ops = sorted({r["match"]["operator"] for r in matched})
    return {
        "role": EXPLORATORY_11B3,
        "construct_note": "ignore_direction groups are excluded because a west-to-east layout-prior reader answers "
        "all 22 of their members correctly (audit C1); they test bidirectional reading, not arrow reading.",
        "excluded_operator": "ignore_direction",
        "pooled_without_ignore_direction": block(
            [r for r in matched if r["match"]["operator"] != "ignore_direction"]
        ),
        "per_operator": {op: block([r for r in matched if r["match"]["operator"] == op]) for op in ops},
    }


def count_ref_plus_one(img: list[dict[str, Any]], dataset: Path) -> dict[str, Any]:
    """11b.3 item 4: per count class, how many wrong count answers equal reference + 1 (legend-inclusive reading)."""
    from visuforge.evaluate.scoring import load_private
    from visuforge.shortcuts.baselines import legend_count_targets

    priv = load_private(dataset)
    legend_cache: dict[str, tuple[str, ...]] = {}

    def in_legend(scene_id: str, target: str) -> bool | None:
        if scene_id not in legend_cache:
            p = dataset / "private/svg" / f"{scene_id}.svg"
            legend_cache[scene_id] = legend_count_targets(p.read_text()) if p.exists() else ()
        return target in legend_cache[scene_id]

    per: dict[str, dict[str, Any]] = {}
    for r in sorted((r for r in img if r["family"] == "count"), key=lambda r: r["task_id"]):
        tgt = priv[r["task_id"]].spec.target or ""
        d = per.setdefault(
            tgt,
            {
                "n": 0,
                "wrong": 0,
                "wrong_ok_parsed": 0,
                "wrong_eq_ref_plus_1": 0,
                "wrong_eq_ref_minus_1": 0,
                "class_in_legend_tasks": 0,
            },
        )
        d["n"] += 1
        d["class_in_legend_tasks"] += bool(in_legend(r["scene_id"], tgt))
        if r["correct"]:
            continue
        d["wrong"] += 1
        if r["status"] == "ok" and isinstance(r.get("parsed"), int):
            d["wrong_ok_parsed"] += 1
            d["wrong_eq_ref_plus_1"] += r["parsed"] == r["reference"] + 1
            d["wrong_eq_ref_minus_1"] += r["parsed"] == r["reference"] - 1
    for d in per.values():
        d["share_of_wrong_ok_eq_ref_plus_1"] = (
            d["wrong_eq_ref_plus_1"] / d["wrong_ok_parsed"] if d["wrong_ok_parsed"] else None
        )
    tot = {
        k: sum(d[k] for d in per.values())
        for k in ("n", "wrong", "wrong_ok_parsed", "wrong_eq_ref_plus_1", "wrong_eq_ref_minus_1")
    }
    return {
        "role": EXPLORATORY_11B3,
        "interpretation": "answers equal to reference + 1 are CONSISTENT WITH a legend-inclusive reading (the legend "
        "draws one exemplar of each counted class); they are not described as recognition failures and are not "
        "rescored in any confirmatory number. reference - 1 is shown for symmetry.",
        "per_target": dict(sorted(per.items())),
        "total": tot,
    }


def scene_plants(dataset: Path, scene_ids: set[str]) -> dict[str, str]:
    """Plant = generation unit = the scene's graph seed. A counterfactual variant shares its base's seed; the 60
    main scenes and the 90 pair bases each have their own seed (benchmark: 150 plants on 240 scenes)."""
    out = {}
    for sid in sorted(scene_ids):
        d = json.loads((dataset / "private/scenes" / f"{sid}.json").read_text())
        out[sid] = f"seed:{d['seed']}"
    return out


def plant_cluster_bootstrap(
    img: list[dict[str, Any]], dataset: Path, n_boot: int = N_BOOT_PLANT, seed: int = 0
) -> dict[str, Any]:
    """11b.3 item 6: strict accuracy with plant-cluster bootstrap percentile intervals (fixed seed)."""
    import numpy as np

    plant_of = scene_plants(dataset, {r["scene_id"] for r in img})
    plants = sorted(set(plant_of.values()))
    pidx = {p: i for i, p in enumerate(plants)}
    strata: dict[str, list[dict[str, Any]]] = {"all": list(img)}
    for r in img:
        strata.setdefault(f"level/{r['level']}", []).append(r)
        strata.setdefault(f"family/{r['family']}", []).append(r)
    rng = np.random.default_rng(seed)
    picks = rng.integers(0, len(plants), size=(n_boot, len(plants))) if plants else None
    out: dict[str, Any] = {}
    for name in sorted(strata):
        rows = strata[name]
        n = np.zeros(len(plants))
        k = np.zeros(len(plants))
        for r in rows:
            i = pidx[plant_of[r["scene_id"]]]
            n[i] += 1
            k[i] += bool(r["correct"])
        tn, tk = int(n.sum()), int(k.sum())
        entry: dict[str, Any] = {
            "n_tasks": tn,
            "n_plants": int((n > 0).sum()),
            "accuracy": tk / tn if tn else None,
            "ci95_wilson_naive": wilson_ci(tk, tn),
        }
        if tn and picks is not None:
            bn, bk = n[picks].sum(axis=1), k[picks].sum(axis=1)
            valid = bn > 0
            acc = bk[valid] / bn[valid]
            entry["ci95_plant_bootstrap"] = [float(np.quantile(acc, 0.025)), float(np.quantile(acc, 0.975))]
            entry["n_boot_valid"] = int(valid.sum())
        out[name] = entry
    return {
        "role": EXPLORATORY_11B3,
        "unit": "plant = generation seed of the scene (a pair's two scenes share one plant)",
        "method": f"cluster bootstrap over plants, {n_boot} resamples, numpy default_rng({seed}), percentile 2.5/97.5; "
        "strict scoring (non-ok rows wrong); a resample with no row in a stratum is skipped for that stratum",
        "n_plants_total": len(plants),
        "n_tasks_total": len(img),
        "strata": out,
        "prose": f"{len(img)} tasks on {len(plants)} plants (not {len(img)} independent observations)",
    }


def h4_no_pair_specific_reference(
    img: list[dict[str, Any]], reps: int = H4_SIM_REPS, seed: int = 0, qs: tuple[float, ...] = (0.0, 0.3)
) -> dict[str, Any]:
    """11b.3 item 7 / audit M1: Delta4 expected from per-item accuracy alone (no pair-specific behaviour).

    Uses H4's own pairs (both members ``ok``). Each member is answered independently and correctly with
    p = the observed member accuracy in its (pair kind, family) stratum. A wrong yes/no answer is the other value;
    a wrong set answer equals the partner's reference with probability q (the "ignored the edit" answer), else
    it is unique. Each replicate recomputes I_inv, I_sens, Delta4 and the frozen Fisher p. q is shown on a grid
    and at q_hat, the observed share among set-family sensitivity pairs with exactly one member right.
    """
    import numpy as np

    from visuforge.evaluate.hypotheses import fisher_exact_two_sided

    obs = h4(img)
    pairs: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for r in img:
        if r.get("pair"):
            pairs[r["pair"]["pair_id"]][r["pair"]["role"]] = r
    units = []
    for pid in sorted(pairs):
        d = pairs[pid]
        if set(d) != {"base", "variant"} or not all(d[k]["status"] == "ok" for k in d):
            continue
        b, v = d["base"], d["variant"]
        units.append(
            {
                "kind": b["pair"]["kind"],
                "family": b["family"],
                "bool": b["answer_type"] == "bool",
                "refs_equal": b["reference"] == v["reference"],
                "b": b,
                "v": v,
            }
        )
    if (
        not units
        or not any(u["kind"] == "sensitivity" for u in units)
        or not any(u["kind"] == "invariance" for u in units)
    ):
        return {"role": EXPLORATORY_11B3, "computed": False, "reason": "no both-ok pairs of both kinds"}
    strat: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for u in units:
        s = strat[f"{u['kind']}/{u['family']}"]
        s[0] += 2
        s[1] += bool(u["b"]["correct"]) + bool(u["v"]["correct"])
    p_of = {k: v[1] / v[0] for k, v in sorted(strat.items())}
    one_right = [
        u
        for u in units
        if u["kind"] == "sensitivity" and not u["bool"] and bool(u["b"]["correct"]) != bool(u["v"]["correct"])
    ]
    hits = sum(
        1
        for u in one_right
        if (
            u["v"]["parsed"] == u["b"]["reference"]
            if u["b"]["correct"]
            else u["b"]["parsed"] == u["v"]["reference"]
        )
    )
    q_hat = hits / len(one_right) if one_right else None
    p = np.array([p_of[f"{u['kind']}/{u['family']}"] for u in units])
    is_bool = np.array([u["bool"] for u in units])
    req = np.array([u["refs_equal"] for u in units])
    sens = np.array([u["kind"] == "sensitivity" for u in units])
    ns, ni = int(sens.sum()), int((~sens).sum())
    obs_delta = obs["estimate"]
    sims = {}
    for q in sorted({*qs, *([round(q_hat, 6)] if q_hat is not None else [])}):
        rng = np.random.default_rng(seed)
        c1 = rng.random((reps, len(units))) < p
        c2 = rng.random((reps, len(units))) < p
        w1 = rng.random((reps, len(units))) < q
        w2 = rng.random((reps, len(units))) < q
        ident_bool = np.where(req, c1 == c2, c1 != c2)
        ident_set = np.where(req, c1 & c2, (c1 & ~c2 & w2) | (c2 & ~c1 & w1))
        ident = np.where(is_bool, ident_bool, ident_set)
        xs, xi = ident[:, sens].sum(axis=1), ident[:, ~sens].sum(axis=1)
        delta = xi / ni - xs / ns
        pv = np.array(
            [
                fisher_exact_two_sided(int(a), ni - int(a), int(c), ns - int(c))
                for a, c in zip(xi, xs, strict=True)
            ]
        )
        sims[f"q={q:g}"] = {
            "mean_delta4_null": float(delta.mean()),
            "delta4_null_2.5_97.5": [float(np.quantile(delta, 0.025)), float(np.quantile(delta, 0.975))],
            "P_fisher_p_lt_0.05_and_positive": float(((pv < 0.05) & (delta > 0)).mean()),
            "P_fisher_p_lt_0.0125_and_positive": float(((pv < 0.0125) & (delta > 0)).mean()),
            "observed_minus_mean_null": (obs_delta - float(delta.mean())) if obs_delta is not None else None,
            "share_null_ge_observed": float((delta >= obs_delta).mean()) if obs_delta is not None else None,
        }
    return {
        "role": EXPLORATORY_11B3 + " Post-hoc reference distribution, not a test.",
        "computed": True,
        "n_sensitivity_both_ok": ns,
        "n_invariance_both_ok": ni,
        "observed_delta4_frozen": obs_delta,
        "member_accuracy_by_kind_family": p_of,
        "q_hat": q_hat,
        "q_hat_n_pairs": len(one_right),
        "method": f"{reps} replicates, numpy default_rng({seed}) per q; Fisher p from the frozen "
        "hypotheses.fisher_exact_two_sided; 0.0125 = strictest Holm step with 4 tests",
        "simulated_reference": sims,
    }


def exploratory_11b3(img: list[dict[str, Any]], dataset: Path) -> dict[str, Any]:
    return {
        "label": EXPLORATORY_11B3,
        "mock": any(r.get("mock") for r in img),
        "H3_non_ignore_direction": h3_non_ignore_direction(img),
        "count_ref_plus_one": count_ref_plus_one(img, dataset),
        "plant_cluster_bootstrap": plant_cluster_bootstrap(img, dataset),
        "H4_no_pair_specific_reference": h4_no_pair_specific_reference(img),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", type=Path, required=True)
    ap.add_argument("--run", type=Path, action="append", required=True)
    ap.add_argument("--text-run", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    img = merge_runs([score_run(r, a.dataset) for r in a.run])
    txt = score_run(a.text_run, a.dataset) if a.text_run else None
    res = {
        "status": "supplementary, NOT confirmatory (methodology addendum v2.2)",
        "mock": any(r.get("mock") for r in img + (txt or [])),
        "runs": {"image": [str(r) for r in a.run], "text_only": str(a.text_run) if a.text_run else None},
        "completeness": completeness(img, txt),
        "H3": h3_supplement(img),
        "H4": h4_supplement(img),
        "H2_singles_only": h2_singles(img),
        "terminal_rows_only": terminal_only(img, txt),
        "exploratory_11b3": exploratory_11b3(img, a.dataset),
    }
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(res, indent=2, sort_keys=True) + "\n")
    print(json.dumps({k: res[k] for k in ("completeness", "H3", "H4")}, indent=1)[:1500])
    ex = res["exploratory_11b3"]
    print("EXPLORATORY/SUPPLEMENTARY (11b.3):")
    print(
        " H3 without ignore_direction:",
        json.dumps(ex["H3_non_ignore_direction"]["pooled_without_ignore_direction"]),
    )
    print(" count wrong == ref+1:", json.dumps(ex["count_ref_plus_one"]["total"]))
    print(" plant bootstrap (all):", json.dumps(ex["plant_cluster_bootstrap"]["strata"].get("all")))
    if res["mock"]:
        print("NOTE: mock provider run; results are not model performance.")


if __name__ == "__main__":
    main()
