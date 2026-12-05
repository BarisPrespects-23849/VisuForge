"""Stage 4: pre-stated example selection (rules R1-R3 + human-audit exclusion). Reads WORK/fa_final.json."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _audit import withheld_scenes  # noqa: E402
from _paths import WORK  # noqa: E402


def main() -> None:
    d = json.loads((WORK / "fa_final.json").read_text())
    W = withheld_scenes()
    ok = lambda r: r["scene_id"] not in W  # noqa: E731
    sel = []  # (reason, dataset_key, task_id)
    for key in ("image", "challenge"):
        seen = set()
        for r in sorted((r for r in d[key] if not r["correct"] and ok(r)), key=lambda r: r["task_id"]):
            if r["category"] not in seen:
                seen.add(r["category"])
                sel.append((f"R1 category {r['category']}", key, r["task_id"]))
    succ = sorted((r for r in d["image"] if r["correct"] and r["match"] and r["match"]["role"] == "trap" and ok(r)),
                  key=lambda r: r["task_id"])[:2]
    for r in succ:
        sel.append(("R2 success (matched-group trap answered correctly)", "image", r["task_id"]))
    scene_of = {r["task_id"]: r["scene_id"] for k in ("image", "challenge") for r in d[k]}
    for pk, key, kinds in (("bench_pairs", "image", ("sensitivity", "invariance")),
                           ("chal_pairs", "challenge", ("reverse_pipe", "reorient", "reverse_query"))):
        for k in kinds:
            P = sorted((p for p in d[pk] if p["kind"] == k and all(scene_of[t] not in W for t in p["task_ids"])),
                       key=lambda p: p["pair_id"])
            for lab, cond in (("both correct", lambda p: p["n_correct"] == 2), ("one wrong", lambda p: p["n_correct"] == 1)):
                c = [p for p in P if cond(p)]
                if c:
                    for t in c[0]["task_ids"]:
                        sel.append((f"R3 pair {k} {lab} {c[0]['pair_id']}", key, t))
    (WORK / "selection.json").write_text(json.dumps(sel, indent=1))
    print(f"selected {len(sel)} rows ({len({s[2] for s in sel})} distinct tasks)")


if __name__ == "__main__":
    main()
