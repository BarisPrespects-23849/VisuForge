#!/usr/bin/env python3
"""Score returned human-audit sheets against the key; report accuracy and inter-rater agreement.

Usage: uv run python scripts/score_audit.py --key evidence/AUDITOR_DO_NOT_OPEN/human_audit_key.csv \
           evidence/human_audit_returns/audit_sheet_AB.csv evidence/human_audit_returns/audit_sheet_CD.csv
Answers are normalised with the same parser used for models (visuforge.evaluate.parse.normalise).
Agreement: pairwise percent agreement and Cohen's kappa on (a) exact normalised answers and (b) correct/incorrect;
Fleiss' kappa on correct/incorrect when there are 3+ reviewers. Disagreements with the reference are listed for
adjudication; no reference answer is ever changed by this script.
"""

from __future__ import annotations

import argparse
import csv
import itertools
import json
from collections import Counter
from pathlib import Path

from visuforge.evaluate.parse import canonical_reference, is_correct, normalise


def cohen_kappa(a: list, b: list) -> float | None:
    n = len(a)
    if n == 0:
        return None
    po = sum(x == y for x, y in zip(a, b, strict=True)) / n
    ca, cb = Counter(map(json.dumps, a)), Counter(map(json.dumps, b))
    pe = sum(ca[k] * cb.get(k, 0) for k in ca) / (n * n)
    return None if pe == 1 else (po - pe) / (1 - pe)


def fleiss_kappa(matrix: list[list[int]]) -> float | None:
    n_items = len(matrix)
    if n_items == 0:
        return None
    r = sum(matrix[0])
    p_j = [sum(row[j] for row in matrix) / (n_items * r) for j in range(len(matrix[0]))]
    p_i = [(sum(c * c for c in row) - r) / (r * (r - 1)) for row in matrix]
    pbar, pe = sum(p_i) / n_items, sum(p * p for p in p_j)
    return None if pe == 1 else (pbar - pe) / (1 - pe)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--key", type=Path, required=True)
    ap.add_argument("sheets", type=Path, nargs="+")
    ap.add_argument(
        "--out", type=Path, required=True, help="e.g. evidence/human_audit_results.json (real returns only)"
    )
    a = ap.parse_args()
    key = {r["audit_id"]: r for r in csv.DictReader(a.key.open())}
    reviewers: dict[str, dict[str, dict]] = {}
    for p in a.sheets:
        rows = {r["audit_id"]: r for r in csv.DictReader(p.open())}
        name = p.stem.replace("audit_sheet_", "")
        out = {}
        for aid, k in key.items():
            raw = (rows.get(aid) or {}).get("auditor_answer", "")
            parsed = normalise(raw, k["answer_type"]) if raw.strip() else None
            ref = canonical_reference(json.loads(k["reference"]), k["answer_type"])
            out[aid] = {
                "raw": raw,
                "parsed": parsed,
                "correct": parsed is not None and is_correct(parsed, ref, k["answer_type"]),
                "confidence": (rows.get(aid) or {}).get("confidence_1to3"),
                "notes": (rows.get(aid) or {}).get("notes", ""),
            }
        reviewers[name] = out
    ids = sorted(key)
    res: dict = {"n_items": len(ids), "reviewers": {}, "pairwise": [], "disagreements_with_reference": []}
    for name, out in reviewers.items():
        k_ok = sum(out[i]["correct"] for i in ids)
        res["reviewers"][name] = {
            "correct": k_ok,
            "accuracy": k_ok / len(ids),
            "blank": sum(not out[i]["raw"].strip() for i in ids),
            "unparseable": sum(out[i]["parsed"] is None and bool(out[i]["raw"].strip()) for i in ids),
            "unparseable_items": [i for i in ids if out[i]["parsed"] is None and out[i]["raw"].strip()],
            "by_level": {
                lv: sum(out[i]["correct"] for i in ids if key[i]["level"] == lv)
                for lv in sorted({key[i]["level"] for i in ids})
            },
        }
    for x, y in itertools.combinations(sorted(reviewers), 2):
        ans_x = [reviewers[x][i]["parsed"] for i in ids]
        ans_y = [reviewers[y][i]["parsed"] for i in ids]
        ok_x = [reviewers[x][i]["correct"] for i in ids]
        ok_y = [reviewers[y][i]["correct"] for i in ids]
        res["pairwise"].append(
            {
                "pair": [x, y],
                "answer_agreement": sum(p == q for p, q in zip(ans_x, ans_y, strict=True)) / len(ids),
                "answer_kappa": cohen_kappa(ans_x, ans_y),
                "correctness_kappa": cohen_kappa(ok_x, ok_y),
            }
        )
    if len(reviewers) >= 3:
        mat = [
            [
                sum(reviewers[r][i]["correct"] for r in reviewers),
                sum(not reviewers[r][i]["correct"] for r in reviewers),
            ]
            for i in ids
        ]
        res["fleiss_kappa_correctness"] = fleiss_kappa(mat)
    for i in ids:
        wrong = [r for r in reviewers if not reviewers[r][i]["correct"]]
        if wrong:
            res["disagreements_with_reference"].append(
                {
                    "audit_id": i,
                    "task_id": key[i]["task_id"],
                    "reference": key[i]["reference"],
                    "reviewers_wrong": wrong,
                    "answers": {r: reviewers[r][i]["raw"] for r in wrong},
                    "notes": {r: reviewers[r][i]["notes"] for r in reviewers if reviewers[r][i]["notes"]},
                }
            )
    a.out.write_text(json.dumps(res, indent=2) + "\n")
    print(json.dumps({k: v for k, v in res.items() if k != "disagreements_with_reference"}, indent=2))
    print(f"{len(res['disagreements_with_reference'])} items need adjudication -> {a.out}")


if __name__ == "__main__":
    main()
