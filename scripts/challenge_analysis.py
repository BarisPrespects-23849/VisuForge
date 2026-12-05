"""Supplementary analysis for the Directional Shortcut Challenge (docs/methodology.md section 14).

Pre-specified in section 14 and committed BEFORE any model request on the challenge set. Audit-driven
supplementary analysis: never pooled with the confirmatory hypotheses H1-H4.

Usage: uv run python scripts/challenge_analysis.py RUN_DIR [--dataset outputs/challenge_direction] [--out FILE]

Scoring is the frozen `score_run` (any non-`ok` status counts as wrong, as in section 3). Reader correctness
comes from `scripts/challenge_gate.py` (idealised readers run on scene files, not models).
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from challenge_gate import GATED  # noqa: E402
from challenge_gate import run as gate_run  # noqa: E402

from visuforge.evaluate.scoring import score_run  # noqa: E402
from visuforge.metrics import wilson_ci  # noqa: E402

TERMINAL = ("ok", "invalid", "truncated", "refusal")
GRAPH = ("flow", "reach_set", "isolation", "route_gates", "bottleneck")
ALPHA = 0.05


def binom_upper_p(k: int, n: int, p0: float = 0.5) -> float:
    """Exact one-sided P(X >= k) for X ~ Binomial(n, p0)."""
    return sum(math.comb(n, i) * p0**i * (1 - p0) ** (n - i) for i in range(k, n + 1))


def _acc(rows: list[dict]) -> dict:
    k = sum(1 for r in rows if r["correct"])
    n = len(rows)
    return {"correct": k, "n": n, "accuracy": round(k / n, 4) if n else None, "wilson95": wilson_ci(k, n)}


def _cluster_boot(rows: list[dict], dataset: Path, reps: int = 10_000) -> list[float] | None:
    """Percentile interval of accuracy, resampling generation seeds (plants) with replacement; fixed RNG seed."""
    import numpy as np

    seed_of = {}
    for line in (dataset / "private/tasks.jsonl").read_text().splitlines():
        t = json.loads(line)
        seed_of[t["task_id"]] = t["seed"]
    clusters: dict[int, list[int]] = defaultdict(list)
    for r in rows:
        clusters[seed_of[r["task_id"]]].append(int(r["correct"]))
    if not clusters:
        return None
    keys = sorted(clusters)
    k = np.array([sum(clusters[c]) for c in keys])
    n = np.array([len(clusters[c]) for c in keys])
    rng = np.random.default_rng(0)
    idx = rng.integers(0, len(keys), size=(reps, len(keys)))
    acc = k[idx].sum(axis=1) / n[idx].sum(axis=1)
    return [round(float(np.percentile(acc, 2.5)), 4), round(float(np.percentile(acc, 97.5)), 4)]


def analyse(run_dir: Path, dataset: Path) -> dict:
    rows = score_run(run_dir, dataset)
    by_id = {r["task_id"]: r for r in rows}
    for r in rows:
        r["correct"] = bool(r.get("correct")) and r["status"] == "ok"
    gate = gate_run(dataset)
    per_task = gate["per_task"]
    statuses: dict[str, int] = defaultdict(int)
    for r in rows:
        statuses[r["status"]] += 1
    non_terminal = sum(v for s, v in statuses.items() if s not in TERMINAL)
    mock = any(r.get("mock") for r in rows)

    dsens = [r for r in rows if r["family"] in GRAPH]
    k, n = sum(r["correct"] for r in dsens), len(dsens)
    best_reader = max(GATED, key=lambda b: gate["direction_sensitive"][b]["accuracy"] or 0)
    s1 = {
        "definition": "accuracy on the direction-sensitive (graph-family) tasks; one-sided exact binomial vs 0.5",
        **_acc(dsens),
        "p_one_sided_vs_0.5": binom_upper_p(k, n) if n else None,
        "alpha": ALPHA,
        "above_chance": (binom_upper_p(k, n) < ALPHA) if n else None,
        "best_gated_reader": {best_reader: gate["direction_sensitive"][best_reader]},
        "exploratory_14_3": {
            "note": "EXPLORATORY (14.3): items cluster by generation seed; S1's binomial test assumes independence",
            "seed_cluster_bootstrap95": _cluster_boot(dsens, dataset),
            "accuracy_minus_best_gated_reader": round(
                k / n - gate["direction_sensitive"][best_reader]["accuracy"], 4
            )
            if n
            else None,
        },
    }

    groups: dict[str, list[dict]] = defaultdict(list)
    for tid, pt in per_task.items():
        if pt["group"] and tid in by_id:
            groups[pt["group"]].append(by_id[tid])
    kind_of = {}
    for g, members in groups.items():
        p = members[0].get("pair")
        kind_of[g] = p["mutation"] if p else "reverse_query"
    s2 = {}
    for kind in ("reverse_query", "reverse_pipe", "reorient"):
        gs = [m for g, m in groups.items() if kind_of[g] == kind]
        s2[kind] = {
            "n_pairs": len(gs),
            "both_correct": sum(1 for m in gs if len(m) == 2 and all(x["correct"] for x in m)),
        }
    s2["readers_both_correct_all_pairs"] = {b: gate["pairs_both_correct"][b] for b in GATED}

    agreement = {}
    flows = [r for r in rows if r["family"] == "flow" and r["status"] == "ok"]
    for b in GATED:
        vals = [
            r["correct"] == per_task[r["task_id"]][b]
            for r in flows
            if per_task[r["task_id"]].get(b) is not None
        ]
        agreement[b] = {"agree": sum(vals), "n": len(vals)}

    counts = [r for r in rows if r["family"] == "count"]
    return {
        "role": "SUPPLEMENTARY (methodology section 14), audit-driven; not part of H1-H4",
        "mock": mock,
        "note_mock": "MOCK provider: infrastructure test, not model performance" if mock else None,
        "run_dir": str(run_dir),
        "dataset": str(dataset),
        "statuses": dict(sorted(statuses.items())),
        "complete": non_terminal == 0 and len(rows) == gate["n_tasks"],
        "S1_direction_sensitive": s1,
        "S2_pairs": s2,
        "by_family": {
            f: _acc([r for r in rows if r["family"] == f]) for f in sorted({r["family"] for r in rows})
        },
        "counts_legend_scoped": _acc(counts),
        "behavioural_agreement_flow": {
            "note": "agreement of correctness with an idealised reader on yes/no tasks; behavioural only, "
            "not evidence of the model's internal strategy",
            **agreement,
        },
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir", type=Path)
    ap.add_argument("--dataset", type=Path, default=Path("outputs/challenge_direction"))
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args()
    res = analyse(a.run_dir, a.dataset)
    text = json.dumps(res, indent=2, sort_keys=True, default=str)
    if a.out:
        a.out.write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
