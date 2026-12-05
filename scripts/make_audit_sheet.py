#!/usr/bin/env python3
"""Build a blind human-audit sheet from a VisuForge dataset (stdlib only).

Samples a fixed number of accepted tasks per difficulty level, deterministically (seeded), and writes:
  * <sheet>  - what the auditor sees: audit id, image path, question, answer format, blank answer columns.
               It contains NO reference answers, trap tags, pair information or family names.
  * <key>    - the same audit ids with task_id, level, family, answer type, reference answer, trap tags and
               pair kind. Keep it away from auditors until they have finished.

At most one task is taken per scene and per counterfactual pair, so an auditor never sees the same diagram
twice and cannot infer an answer from its pair partner.

--exclude-from FILE drops scenes before sampling. Each non-comment line starts with a scene id (sc_...), task id
(t_...), pair id (pr_...), matched-group id (mg_...) or image name (16 hex chars, with or without .png); the rest
of the line is ignored. Every token must resolve in the dataset. Excluding a scene also excludes its
counterfactual-pair partner (the two drawings differ in one element). make_audit_packet.py --scan-exposed writes
such a file from the published material.

Usage:
  python3 scripts/make_audit_sheet.py outputs/benchmark \
      --sheet evidence/human_audit_sheet.csv --key evidence/AUDITOR_DO_NOT_OPEN/human_audit_key.csv --per-level 8 --seed 2026
See docs/human-audit.md for the protocol.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
from pathlib import Path


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text().splitlines() if x.strip()]


def load_exclusions(path: Path, records: list[dict]) -> set[str]:
    """Scene ids to exclude: every listed id resolved to its scene(s), plus counterfactual-pair partners."""
    scenes_of: dict[str, set[str]] = {}
    pair_of_scene: dict[str, set[str]] = {}
    for r in records:
        sid = r["scene_id"]
        pair_id = (r.get("pair") or {}).get("pair_id")
        group_id = (r.get("match") or {}).get("group_id")
        stem = Path(r["image"]).stem
        for tok in (sid, r["task_id"], stem, pair_id, group_id):
            if tok:
                scenes_of.setdefault(tok, set()).add(sid)
        if pair_id:
            pair_of_scene.setdefault(sid, set()).add(pair_id)
    out: set[str] = set()
    unresolved: list[str] = []
    for line in path.read_text().splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        tok = line.split()[0].removesuffix(".png")
        if tok not in scenes_of:
            unresolved.append(tok)
            continue
        out |= scenes_of[tok]
    if unresolved:
        raise SystemExit(f"{path}: {len(unresolved)} ids not in this dataset, e.g. {unresolved[:3]}")
    for sid in sorted(out):  # pair partners: the other member of every pair the scene belongs to
        for pair_id in sorted(pair_of_scene.get(sid, ())):
            out |= scenes_of[pair_id]
    return out


def composition(rows: list[dict]) -> dict:
    """Design strata of a sample (no reference answers): level, family, trap-tagged count, pair kind."""

    def count(values) -> dict:
        out: dict = {}
        for v in values:
            out[v] = out.get(v, 0) + 1
        return dict(sorted(out.items(), key=lambda kv: str(kv[0])))

    return {
        "n": len(rows),
        "scenes": len({r["scene_id"] for r in rows}),
        "level": count(int(r["level"]) for r in rows),
        "family": count(r["family"] for r in rows),
        "trap_tagged": sum(bool(r.get("traps")) for r in rows),
        "pair_kind": count((r.get("pair") or {}).get("kind") or "none" for r in rows),
        "matched_group_member": sum(bool(r.get("match")) for r in rows),
    }


def sample(records: list[dict], per_level: int, seed: int) -> list[dict]:
    by_level: dict[int, list[dict]] = {}
    for r in records:
        by_level.setdefault(int(r["level"]), []).append(r)
    chosen: list[dict] = []
    used_scenes: set[str] = set()
    used_pairs: set[str] = set()
    for level in sorted(by_level):
        pool = sorted(by_level[level], key=lambda r: r["task_id"])
        random.Random(f"{seed}|level|{level}").shuffle(pool)
        picked = 0
        for r in pool:
            if picked >= per_level:
                break
            pair_id = (r.get("pair") or {}).get("pair_id")
            if r["scene_id"] in used_scenes or (pair_id and pair_id in used_pairs):
                continue
            chosen.append(r)
            used_scenes.add(r["scene_id"])
            if pair_id:
                used_pairs.add(pair_id)
            picked += 1
        if picked < per_level:
            raise SystemExit(f"level {level}: only {picked} eligible tasks (wanted {per_level})")
    return chosen


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dataset", type=Path)
    ap.add_argument("--sheet", type=Path, default=Path("evidence/human_audit_sheet.csv"))
    ap.add_argument("--key", type=Path, default=Path("evidence/AUDITOR_DO_NOT_OPEN/human_audit_key.csv"))
    ap.add_argument("--per-level", type=int, default=8)
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--exclude-from", type=Path, help="ids whose scenes must not be sampled (see above)")
    args = ap.parse_args()

    priv = load_jsonl(args.dataset / "private/tasks.jsonl")
    pub = {t["task_id"]: t for t in load_jsonl(args.dataset / "public/tasks.jsonl")}
    accepted = [
        r for r in priv if r.get("validation", {}).get("status") == "accepted" and r["task_id"] in pub
    ]
    excluded: set[str] = set()
    if args.exclude_from:
        excluded = load_exclusions(args.exclude_from, priv)
        accepted = [r for r in accepted if r["scene_id"] not in excluded]
        print(f"excluded {len(excluded)} scenes ({args.exclude_from}); {len(accepted)} accepted tasks remain")
    chosen = sample(accepted, args.per_level, args.seed)
    assert not {r["scene_id"] for r in chosen} & excluded, "sampled an excluded scene"

    # order on the sheet is shuffled (seeded) so level and family are not apparent from position
    order = list(range(len(chosen)))
    random.Random(f"{args.seed}|order").shuffle(order)
    rows = [chosen[i] for i in order]

    args.sheet.parent.mkdir(parents=True, exist_ok=True)
    args.key.parent.mkdir(parents=True, exist_ok=True)
    with open(args.sheet, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            ["audit_id", "image", "question", "answer_format", "auditor_answer", "confidence_1to3", "notes"]
        )
        for i, r in enumerate(rows, 1):
            p = pub[r["task_id"]]
            w.writerow(
                [
                    f"A{i:02d}",
                    str(args.dataset / "public" / p["image"]),
                    p["question"],
                    p["answer_format"],
                    "",
                    "",
                    "",
                ]
            )
    with open(args.key, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "audit_id",
                "task_id",
                "scene_id",
                "level",
                "family",
                "answer_type",
                "reference",
                "traps",
                "pair_kind",
            ]
        )
        for i, r in enumerate(rows, 1):
            w.writerow(
                [
                    f"A{i:02d}",
                    r["task_id"],
                    r["scene_id"],
                    r["level"],
                    r["family"],
                    r["answer_type"],
                    json.dumps(r["reference"]),
                    ";".join(r.get("traps") or []),
                    (r.get("pair") or {}).get("kind", ""),
                ]
            )
    print(f"wrote {len(rows)} audit items -> {args.sheet} (no answers) and {args.key} (answer key)")
    print("composition (design strata, no answers): " + json.dumps(composition(rows), sort_keys=True))


if __name__ == "__main__":
    main()
