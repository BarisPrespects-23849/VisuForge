"""Build evidence/analysis/failure_cases.json + copy example PNGs + print stats for the doc."""

from __future__ import annotations

import json
import shutil
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _audit import WITHHELD_NOTE, withheld_scenes  # noqa: E402
from _paths import HERE, ROOT, WORK  # noqa: E402
from categorise import CATEGORY_DEFS, tier  # noqa: E402

OUT_JSON = ROOT / "evidence/analysis/failure_cases.json"
OUT_IMG = ROOT / "evidence/analysis/failure_cases"

CATEGORY_DEFS = dict(CATEGORY_DEFS)
CATEGORY_DEFS["connection_not_drawn"] = (
    "reach_set/isolation: the answer names a tank that no drawn line connects to the source, even reading every "
    "crossing as a joint and ignoring arrows and states (a connection not in the drawing).")
PRIORITY = [
    "answer_format_error", "hallucinated_component", "count_legend_plus_one", "count_other",
    "op_crossing_as_junction", "op_ignore_direction", "op_ignore_state", "op_reverse_direction",
    "multiple_operators", "combined_operators", "isolation_gate_downstream", "connection_not_drawn",
    "flow_false_no_unexplained", "flow_false_yes_unexplained", "reach_set_over_inclusion_unexplained",
    "reach_set_under_inclusion_unexplained", "reach_set_substitution_unexplained",
    "isolation_over_inclusion_unexplained", "isolation_under_inclusion_unexplained",
    "isolation_substitution_unexplained", "route_gates_unexplained", "bottleneck_unexplained",
]
CONSISTENT_DEFS = {
    "op_crossing_as_junction": "answer equals the crossing_as_junction answer (possibly with other operators too)",
    "op_ignore_direction": "answer equals the ignore_direction answer",
    "op_ignore_state": "answer equals the ignore_state answer",
    "op_reverse_direction": "challenge only: answer equals the all-arrows-reversed answer",
    "combo_*": "answer equals the answer when the named operators are applied together",
    "isolation_gate_downstream": "isolation answer = tanks downstream of the named valve",
    "count_legend_plus_one": "count = reference + 1 and the class is in the legend",
    "flow_false_no": "flow reference yes, answer no",
    "<family>_over_inclusion / _under_inclusion / _substitution": "set relation of answer to reference",
    "connection_not_drawn": "answer names a tank with no drawn line to the source",
    "single_gate_state_flip": "EXPLORATORY (added after reading reasoning): flipping the state of exactly one "
    "valve/pump reproduces the answer (see single_gate_flips_matching; several gates can match)",
    "single_arrow_reversal": "challenge only, EXPLORATORY: reversing exactly one pipe reproduces the answer",
    "reasoning_misstates_gate_state": "EXPLORATORY: the reasoning text attributes to a valve/pump a state opposite "
    "to the drawn one (tight regex: state word immediately before/after the label)",
    "insensitive_to_truth_changing_edit": "pair: identical answers on both members of a sensitivity pair "
    "(benchmark sensitivity, challenge reverse_pipe)",
    "same_answer_both_directions": "challenge reverse-query pair: same answer for A->B and B->A on one image",
    "changed_under_truth_preserving_edit": "pair: different answers on the two members of an invariance pair "
    "(benchmark relayout/restyle, challenge reorient)",
}

SELECTION_RULE = (
    "Pre-stated, applied mechanically by script to the final rows (no manual choice). "
    "R1: for each dataset (benchmark image condition; Directional Shortcut Challenge) and each primary category "
    "with >= 1 error, the error with the lowest task_id in lexicographic order. "
    "R2: the two lowest task_ids among benchmark image rows that are the TRAP member of a matched group and were "
    "answered correctly. "
    "R3: for each pair kind (benchmark: sensitivity, invariance; challenge: reverse_pipe, reorient, reverse_query), "
    "the first pair by pair_id that is (a) both members correct and (b) exactly one member wrong; both members "
    "are included. A task selected by several rules appears once in 'examples' with all its reasons. "
    "HUMAN-AUDIT EXCLUSION (applied before R1-R3): a task is never eligible if its scene is in the blind human-audit "
    "packet v2 (scene_id column of the audit key; no other column read) or is the counterfactual pair partner of such "
    "a scene (a pair partner differs by one edit, so it would show the audit image); a pair is eligible only if "
    "neither member is withheld; the next eligible item by the same rule is taken. Withheld rows stay in all counts; "
    "in all_errors, text_only_errors and pairs their question, reference, answers, labels, image and notes are "
    "nulled and marked 'withheld'. evidence/human_audit_v2_exclusions.txt lists scenes already excluded from the "
    "packet (already public), so it does not add exclusions here.")

PRACTICAL = {
    "op_ignore_state": "Valve/pump state is the only thing separating 'reachable' from 'blocked' here; a reader that "
    "treats a closed valve as open would report flow or loss of supply where, under our simplified semantics, "
    "there is none.",
    "op_ignore_direction": "On the benchmark this is consistent with treating pipes as two-way (not evidence about "
    "arrow reading, §11b.3). On the challenge, where layout and flow direction conflict, it means a drawn "
    "arrowhead was contradicted.",
    "op_crossing_as_junction": "A dotless crossing read as a joint invents a connection; downstream conclusions "
    "(what is reachable, what is lost) then include tanks that are not connected under R5.",
    "multiple_operators": "Two different misreadings give this answer; the behaviour cannot be attributed to one.",
    "combined_operators": "Only two misreadings together reproduce the answer; weak attribution.",
    "isolation_gate_downstream": "The answer lists what lies downstream of the valve without checking whether the "
    "source currently feeds it; in an isolation question this over-reports affected tanks.",
    "connection_not_drawn": "The answer relies on a connection absent from the drawing.",
    "flow_false_no_unexplained": "A real, drawn, open path is missed; the opposite of the trap direction "
    "(no operator predicts it).",
    "count_legend_plus_one": "Consistent with counting the legend symbol; scored wrong by the frozen rule.",
    "count_other": "A symbol state or a symbol itself is miscounted.",
}

VISUAL = json.loads((HERE / "visual_notes.json").read_text())


def jl(x):
    return json.dumps(x, sort_keys=True)


REDACT = ("question", "reference", "raw_final_line", "parsed", "image", "image_public_name", "image_copy",
          "visual_note", "reasoning_excerpt", "categories_consistent", "operators_matched",
          "operator_combinations_matched", "readers_matched", "single_gate_flips_matching",
          "answer_tanks_without_drawn_connection", "reasoning_state_misstatements", "solver_b_answer")


def redact(e, withheld):
    """Human-audit blindness: keep the row for counting, null every answer- or label-bearing field."""
    if e.get("scene_id") not in withheld:
        return e
    out = {k: (None if k in REDACT else v) for k, v in e.items()}
    out["withheld"] = WITHHELD_NOTE
    return out


def slim(r, dataset_key):
    pr = r.get("pair")
    m = r.get("match")
    return {
        "task_id": r["task_id"],
        "dataset": r["dataset"],
        "condition": r["condition"],
        "scene_id": r["scene_id"],
        "image": r["image"],
        "image_public_name": Path(r["image"]).name,
        "question": r["question"],
        "family": r["family"],
        "level": r["level"],
        "trap_tags": r["trap_tags"],
        "matched_group": ({"group_id": m["group_id"], "operator": m["operator"], "role": m["role"]} if m else None),
        "pair": ({k: pr[k] for k in ("pair_id", "kind", "mutation", "role")} if pr else None),
        "reverse_pair": r.get("reverse_pair"),
        "reference": r["reference"],
        "raw_final_line": r["raw_final_line"],
        "parsed": r["parsed"],
        "status": r["status"],
        "correct": r["correct"],
        "category": r.get("category"),
        "category_tier": r.get("category_tier"),
        "categories_consistent": r.get("categories_consistent", []),
        "operators_matched": r.get("operators_matched", []),
        "operator_combinations_matched": r.get("operator_combinations_matched", []),
        "readers_matched": r.get("readers_matched", []),
        "single_gate_flips_matching": r.get("single_gate_flips_matching", []),
        "answer_tanks_without_drawn_connection": r.get("answer_tanks_without_drawn_connection", []),
        "reasoning_present": r["reasoning_chars_before_final"] > 0,
        "reasoning_state_misstatements": r.get("reasoning_state_misstatements", []),
        "solver_b_answer": r["solver_b_answer"],
        "solver_a_b_agree": r["solver_b_agree"],
        "counterpart_task_id": r.get("counterpart_task_id"),
        "counterpart_relation": r.get("counterpart_relation"),
    }


def main():
    d = json.loads((WORK / "fa_final.json").read_text())
    # rename pair flag for reverse-query pairs
    for r in d["challenge"]:
        if r.get("reverse_pair") and "insensitive_to_truth_changing_edit" in r.get("categories_consistent", []):
            r["categories_consistent"] = sorted(
                (set(r["categories_consistent"]) - {"insensitive_to_truth_changing_edit"}) | {"same_answer_both_directions"})
    for p in d["chal_pairs"]:
        if p["kind"] == "reverse_query" and p["flag"]:
            p["flag"] = "same_answer_both_directions"
    sel = json.loads((WORK / "selection.json").read_text())
    idx = {r["task_id"]: (k, r) for k in ("image", "challenge") for r in d[k]}
    reasons: dict[str, list[str]] = {}
    order: list[str] = []
    for reason, _key, tid in sel:
        if tid not in reasons:
            reasons[tid] = []
            order.append(tid)
        reasons[tid].append(reason)
    WH = withheld_scenes()
    if OUT_IMG.exists():
        shutil.rmtree(OUT_IMG)
    OUT_IMG.mkdir(parents=True)
    examples = []
    for tid in order:
        k, r = idx[tid]
        assert r["scene_id"] not in WH, tid
        e = slim(r, k)
        e["selection_reasons"] = reasons[tid]
        e["image_copy"] = f"evidence/analysis/failure_cases/{Path(r['image']).name}"
        v = VISUAL[tid]
        e["visual_note"] = v["visual_note"]
        e["reasoning_excerpt"] = v.get("reasoning_excerpt")
        if e["reasoning_excerpt"]:
            assert e["reasoning_excerpt"] in r["raw_text"].replace("*", ""), tid
        e["practical_implication"] = PRACTICAL.get(r.get("category") or "", None) if not r["correct"] else None
        examples.append(e)
        shutil.copy2(ROOT / r["image"], OUT_IMG / Path(r["image"]).name)

    def errs(key):
        return [r for r in d[key] if not r["correct"]]

    bi, ch = errs("image"), errs("challenge")
    cat_counts = {
        "benchmark_image": {c: n for c in PRIORITY if (n := sum(r["category"] == c for r in bi))},
        "challenge_image": {c: n for c in PRIORITY if (n := sum(r["category"] == c for r in ch))},
    }
    tier_counts = {
        "benchmark_image": dict(sorted(Counter(r["category_tier"] for r in bi).items())),
        "challenge_image": dict(sorted(Counter(r["category_tier"] for r in ch).items())),
    }
    cons_counts = {
        "benchmark_image": dict(sorted(Counter(c for r in bi for c in r["categories_consistent"]).items())),
        "challenge_image": dict(sorted(Counter(c for r in ch for c in r["categories_consistent"]).items())),
    }
    reader_counts = {
        "benchmark_image": dict(sorted(Counter(c for r in bi for c in r["readers_matched"]).items())),
        "challenge_image": dict(sorted(Counter(c for r in ch for c in r["readers_matched"]).items())),
        "note": "number of wrong answers equal to each idealised reader's answer (src/visuforge/shortcuts/baselines.py; "
        "majority fitted on outputs/dev). 'majority'/'question_only' coincide with every 'no'/'none' answer. "
        "Behavioural agreement only.",
    }

    def acc_table(rows, key):
        t = {}
        for r in rows:
            k = key(r)
            if k is None:
                continue
            for kk in (k if isinstance(k, list) else [k]):
                a = t.setdefault(str(kk), {"n": 0, "wrong": 0})
                a["n"] += 1
                a["wrong"] += not r["correct"]
        return dict(sorted(t.items()))

    im = d["image"]
    totals = {
        "benchmark_image": {"n": len(im), "wrong": len(bi),
                            "by_family": acc_table(im, lambda r: r["family"]),
                            "by_level": acc_table(im, lambda r: r["level"]),
                            "by_trap_tag": acc_table(im, lambda r: r["trap_tags"] or ["(none)"]),
                            "by_matched_role": acc_table(im, lambda r: r["match"]["role"] if r["match"] else None),
                            "by_pair_kind": acc_table(im, lambda r: r["pair"]["kind"] if r["pair"] else None),
                            "by_reference_empty_or_no": acc_table(
                                im, lambda r: ("empty_or_no" if r["reference"] in ([], False) else "nonempty_or_yes")
                                if r["family"] in ("flow", "reach_set", "isolation") else None),
                            "error_direction": dict(sorted(Counter(
                                ("over" if (r["parsed"] is True or r["desc"].get("set_relation") == "superset") else
                                 "under" if (r["parsed"] is False or r["desc"].get("set_relation") in ("subset", "empty_answer"))
                                 else "other") + ":" + r["family"] for r in bi).items()))},
        "challenge_image": {"n": len(d["challenge"]), "wrong": len(ch),
                            "by_family": acc_table(d["challenge"], lambda r: r["family"])},
        "benchmark_text_only": {"n": len(d["text_only"]), "wrong": sum(not r["correct"] for r in d["text_only"]),
                                "by_family": acc_table(d["text_only"], lambda r: r["family"]),
                                "wrong_answers": dict(sorted(Counter(
                                    r["family"] + ":" + ("none" if r["parsed"] == [] else "no" if r["parsed"] is False
                                                         else "yes" if r["parsed"] is True else "labels")
                                    for r in d["text_only"] if not r["correct"]).items())),
                                "all_answers": dict(sorted(Counter(
                                    ("none" if r["parsed"] == [] else "no" if r["parsed"] is False
                                     else "yes" if r["parsed"] is True else "labels") for r in d["text_only"]).items()))},
    }
    # trap-tag operator agreement (tag M on a wrong row and answer == M's answer)
    tag_match = {}
    for tag in ("crossing_as_junction", "ignore_direction", "ignore_state"):
        R = [r for r in im if tag in r["trap_tags"]]
        W = [r for r in R if not r["correct"]]
        tag_match[tag] = {"tagged": len(R), "wrong": len(W),
                          "wrong_equal_to_operator_answer": sum(f"op_{tag}" in r["categories_consistent"] for r in W)}
    totals["benchmark_image"]["trap_tag_operator_agreement"] = tag_match
    # isolation gate-not-reached
    iso = [r for r in im if r["family"] == "isolation"]
    nr = [r for r in iso if not r["iso_gate_reached_from_source"]]
    totals["benchmark_image"]["isolation_gate_not_fed_by_source"] = {
        "n": len(nr), "correct": sum(r["correct"] for r in nr),
        "answer_equals_gate_downstream_tanks": sum("isolation_gate_downstream" in r.get("categories_consistent", []) for r in nr if not r["correct"]),
        "note": "isolation tasks where the source does not currently reach the named valve (reference is then empty)"}
    gr = [r for r in iso if r["iso_gate_reached_from_source"]]
    totals["benchmark_image"]["isolation_gate_fed_by_source"] = {"n": len(gr), "correct": sum(r["correct"] for r in gr)}

    def rs(rows):
        S = [r for r in rows]
        return {"rows": len(S), "rows_with_reasoning": sum(r["reasoning_chars_before_final"] > 0 for r in S),
                "rows_with_state_claims": sum(r["reasoning_state_claims"] > 0 for r in S),
                "rows_with_misstatement": sum(bool(r["reasoning_state_misstatements"]) for r in S),
                "state_claims": sum(r["reasoning_state_claims"] for r in S),
                "misstated_claims": sum(len(r["reasoning_state_misstatements"]) for r in S),
                "misstated_closed_as_open": sum(m["claimed"] == "passes" for r in S for m in r["reasoning_state_misstatements"]),
                "misstated_open_as_closed": sum(m["claimed"] == "blocks" for r in S for m in r["reasoning_state_misstatements"])}

    W_mis = [r for r in bi if r["reasoning_state_misstatements"]]
    reasoning = {
        "role": "EXPLORATORY, added after reading model reasoning; heuristic text parse; the reasoning is model "
        "output, not a view of internal computation",
        "method": "a gate state is read from the reasoning only when a state word (open/closed/outlined/solid/"
        "hollow/filled/running/stopped) stands immediately before ('closed valve XV-123') or after ('XV-123 is "
        "closed', 'XV-123: Open (outlined)') the label; first claim per label; the isolation question's own valve "
        "is skipped. 25 randomly sampled misstatements were checked by hand against the text: all 25 were genuine "
        "state assertions.",
        "benchmark_image_wrong": rs(bi), "benchmark_image_correct": rs([r for r in im if r["correct"]]),
        "challenge_wrong": rs(ch), "challenge_correct": rs([r for r in d["challenge"] if r["correct"]]),
        "wrong_rows_where_flipping_a_misstated_gate_reproduces_answer": sum(
            bool({m["label"] for m in r["reasoning_state_misstatements"]} &
                 {f.split(":")[0] for f in r["single_gate_flips_matching"]}) for r in W_mis),
        "wrong_rows_with_misstatement": len(W_mis),
    }
    pairs = {}
    for name, P in (("benchmark", d["bench_pairs"]), ("challenge", d["chal_pairs"])):
        summ = {}
        for p in P:
            s = summ.setdefault(p["kind"], {"pairs": 0, "both_correct": 0, "one_wrong": 0, "both_wrong": 0,
                                            "identical_answers": 0})
            s["pairs"] += 1
            s[["both_wrong", "one_wrong", "both_correct"][p["n_correct"]]] += 1
            s["identical_answers"] += p["identical_answers"]
        bym = {}
        for p in P:
            m = bym.setdefault(p["mutation"] or p["kind"], {"pairs": 0, "both_correct": 0, "one_wrong": 0,
                                                           "both_wrong": 0, "identical_answers": 0, "base_wrong": 0,
                                                           "variant_wrong": 0, "variant_wrong_equal_to_base_reference": 0})
            m["pairs"] += 1
            m[["both_wrong", "one_wrong", "both_correct"][p["n_correct"]]] += 1
            m["identical_answers"] += p["identical_answers"]
            m["base_wrong"] += not p["correct"][0]
            m["variant_wrong"] += not p["correct"][1]
            if not p["correct"][1]:
                a, b = p["parsed"][1], p["references"][0]
                m["variant_wrong_equal_to_base_reference"] += (sorted(a) == sorted(b)) if isinstance(a, list) and isinstance(b, list) else a == b
        scene_of = {r["task_id"]: r["scene_id"] for k in ("image", "challenge") for r in d[k]}
        P = [({**p, "references": None, "parsed": None, "withheld": WITHHELD_NOTE}
              if any(scene_of[t] in WH for t in p["task_ids"]) else p) for p in P]
        pairs[name] = {"summary": dict(sorted(summ.items())), "by_mutation": dict(sorted(bym.items())), "pairs": P}
    pairs["by_mutation_note"] = ("'base'/'variant' = pair roles; for reverse_query pairs the first member by role order "
                                 "stands in for 'base'. variant_wrong_equal_to_base_reference counts wrong variant answers "
                                 "that equal the base image's reference (answering as if the edit had not been made); the "
                                 "two members were separate requests, so the model never saw the base image.")
    pairs["note"] = ("benchmark identical-answer counts reproduce H4 (I_sens 24/60, I_inv 20/30, "
                     "evidence/analysis/gemini_light.hypotheses.json); challenge both-correct counts reproduce S2 "
                     "(evidence/analysis/gemini_light.challenge.json)")

    st = d["status"]
    out = {
        "schema_version": "1.0",
        "role": "EXPLORATORY failure analysis of real model errors (docs/failure-analysis.md). Categories are "
        "behavioural ('consistent with'); they never claim the model's internal mechanism.",
        "model": {"provider": "gemini_light", "model": "gemini-3.5-flash-lite", "mock": False},
        "sources": {
            "benchmark_image_runs": [f"outputs/runs/test/gemini_light/{s}" for s in (
                "step1_image_tierA_matched", "step2_image_tierA_pairs", "step4_image_textB", "step5_image_levels")],
            "benchmark_text_only_run": "outputs/runs/test/gemini_light/step3_text_only_textB",
            "challenge_run": "outputs/runs/supp/gemini_light/challenge_direction_image",
            "datasets": ["outputs/benchmark", "outputs/challenge_direction"],
            "final_row_rule": "last line per task_id in responses.jsonl (identical to scored.jsonl); image steps merged "
            "with evaluate.hypotheses.merge_runs (64 textB/levels overlaps are cache-identical) -> 440 unique image tasks",
            "response_status_counts": st,
            "retries_note": "all final rows are status ok; 49 earlier api_error attempts (HTTP 503 etc.) were "
            "retried and are not part of any final row",
            "reference_verification": "every reference is computed by Solver A (networkx on the scene) and "
            "independently by Solver B (SVG reconstruction) and the Rust verifier: benchmark 498/498 agree "
            "(evidence/rust_verify_summary.json, evidence/validation_summary.json), challenge 40/40 "
            "(evidence/challenge_direction/rust_verify.json)",
        },
        "selection_rule": SELECTION_RULE,
        "category_priority": PRIORITY,
        "category_definitions": {c: {"definition": CATEGORY_DEFS[c], "tier": tier(c) if c != "connection_not_drawn" else "content"} for c in PRIORITY},
        "consistent_with_definitions": CONSISTENT_DEFS,
        "category_counts": cat_counts,
        "category_tier_counts": tier_counts,
        "consistent_with_counts": cons_counts,
        "reader_agreement_counts": reader_counts,
        "totals": totals,
        "reasoning_state_check": reasoning,
        "pairs": pairs,
        "examples": examples,
        "all_errors": [redact(slim(r, "image"), WH) for r in sorted(bi, key=lambda r: r["task_id"])]
        + [redact(slim(r, "challenge"), WH) for r in sorted(ch, key=lambda r: r["task_id"])],
        "text_only_errors": [
            redact({k: v for k, v in slim(r, "image").items() if k in (
                "task_id", "scene_id", "family", "level", "trap_tags", "reference", "parsed", "raw_final_line",
                "correct")}, WH)
            for r in sorted((r for r in d["text_only"] if not r["correct"]), key=lambda r: r["task_id"])],
    }
    OUT_JSON.write_text(json.dumps(out, indent=1, sort_keys=False, ensure_ascii=False) + "\n")
    print(f"wrote {OUT_JSON.relative_to(ROOT)}: {len(examples)} examples, {len(out['all_errors'])} errors "
          f"({sum('withheld' in e for e in out['all_errors'])} withheld), {len(list(OUT_IMG.iterdir()))} PNGs")


if __name__ == "__main__":
    main()
