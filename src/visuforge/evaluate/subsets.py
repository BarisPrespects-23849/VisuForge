"""Design-aware evaluation subsets (deterministic; never split a matched group or a counterfactual pair).

Selection reads design metadata from private/tasks.jsonl (family, level, match, pair), never the reference answers,
and only the selected task ids are passed to the runner. Models still see only public inputs.

Subsets
  all       every accepted task
  tierA     all matched trap-control groups + both members of every counterfactual pair (H3, H4)
  textB     seeded sample of 100 unpaired flow / reach_set / isolation tasks for the text_only baseline (H1)
  levels    unpaired singles, up to 30 per level (H2 level bands)
  tierA_matched / tierA_pairs   the two halves of tierA (matched groups; pairs), for quota-limited models that
            must finish one analysis unit (H3, then H4) before starting the next; their union is exactly tierA
  tierAB    tierA | textB | levels: the image-condition run of Tier A + B, so overlapping tasks are asked once
  pilot     small stratified dev pilot: 3 per family + 2 matched groups + 2 sensitivity + 1 invariance pair
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

import numpy as np

SUBSETS = ("all", "tierA", "tierA_matched", "tierA_pairs", "textB", "levels", "tierAB", "pilot")


def _records(dataset: Path) -> list[dict]:
    lines = (dataset / "private/tasks.jsonl").read_text().splitlines()
    recs = [json.loads(x) for x in lines if x.strip()]
    return [r for r in recs if r.get("validation", {}).get("status") == "accepted"]


def _groups(recs: list[dict], key: str) -> dict[str, list[str]]:
    g: dict[str, list[str]] = defaultdict(list)
    for r in recs:
        if r.get(key):
            gid = r[key]["group_id"] if key == "match" else r[key]["pair_id"]
            g[gid].append(r["task_id"])
    return {k: sorted(v) for k, v in sorted(g.items())}


def select_task_ids(dataset: Path, subset: str, seed: int = 0) -> list[str]:
    if subset not in SUBSETS:
        raise ValueError(f"unknown subset {subset!r}; choose from {SUBSETS}")
    recs = _records(dataset)
    rng = np.random.default_rng(seed)
    singles = [r for r in recs if not r.get("match") and not r.get("pair")]
    if subset == "all":
        return sorted(r["task_id"] for r in recs)
    if subset == "tierA":
        return sorted(r["task_id"] for r in recs if r.get("match") or r.get("pair"))
    if subset == "tierA_matched":
        return sorted(r["task_id"] for r in recs if r.get("match"))
    if subset == "tierA_pairs":
        return sorted(r["task_id"] for r in recs if r.get("pair") and not r.get("match"))
    if subset == "tierAB":
        return sorted(
            set(select_task_ids(dataset, "tierA", seed))
            | set(select_task_ids(dataset, "textB", seed))
            | set(select_task_ids(dataset, "levels", seed))
        )
    if subset == "textB":
        pool = sorted(
            (r for r in singles if r["family"] in ("flow", "reach_set", "isolation")),
            key=lambda r: r["task_id"],
        )
        idx = rng.permutation(len(pool))[:100]
        return sorted(pool[i]["task_id"] for i in idx)
    if subset == "levels":
        out = []
        for lv in sorted({r["level"] for r in singles}):
            pool = sorted((r for r in singles if r["level"] == lv), key=lambda r: r["task_id"])
            out += [pool[i]["task_id"] for i in rng.permutation(len(pool))[:30]]
        return sorted(out)
    # pilot
    out = []
    for fam in sorted({r["family"] for r in singles}):
        pool = sorted((r for r in singles if r["family"] == fam), key=lambda r: r["task_id"])
        out += [pool[i]["task_id"] for i in rng.permutation(len(pool))[:3]]
    mg = list(_groups(recs, "match").values())
    out += [t for i in rng.permutation(len(mg))[:2] for t in mg[i]]
    pairs = _groups(recs, "pair")
    kind = {r["pair"]["pair_id"]: r["pair"]["kind"] for r in recs if r.get("pair")}
    for k, n in (("sensitivity", 2), ("invariance", 1)):
        ids = [p for p in pairs if kind[p] == k]
        out += [t for i in rng.permutation(len(ids))[:n] for t in pairs[ids[i]]]
    return sorted(set(out))
