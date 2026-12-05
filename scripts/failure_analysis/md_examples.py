"""Render the examples section of docs/failure-analysis.md from failure_cases.json (stdout)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _paths import ROOT  # noqa: E402

d=json.load(open(ROOT / "evidence/analysis/failure_cases.json"))
def fmt(v):
    if isinstance(v,bool): return 'yes' if v else 'no'
    if isinstance(v,list): return ', '.join(v) if v else 'none'
    return str(v)
out=[]
ex=d['examples']
def block(e):
    L=[]
    L.append(f"#### `{e['task_id']}` ({e['dataset']}, L{e['level']}, {e['family']})" + (f" — {e['category']}" if e['category'] else " — correct"))
    L.append("")
    L.append(f"- Diagram: `{e['image']}` (copy: `{e['image_copy']}`)")
    L.append(f"- Question: {e['question']}")
    rel=[]
    if e['trap_tags']: rel.append('trap tags: ' + ', '.join(e['trap_tags']))
    if e['matched_group']: rel.append(f"matched group {e['matched_group']['group_id']} ({e['matched_group']['operator']}, {e['matched_group']['role']})")
    if e['pair']: rel.append(f"pair {e['pair']['pair_id']} ({e['pair']['kind']}/{e['pair']['mutation']}, {e['pair']['role']})")
    if e['reverse_pair']: rel.append(f"reverse-query pair {e['reverse_pair']}")
    if rel: L.append("- Design: " + '; '.join(rel))
    L.append(f"- Reference: **{fmt(e['reference'])}** (Solver B: {fmt(e['solver_b_answer'])}; Solver A/B agree: {fmt(e['solver_a_b_agree'])})")
    L.append(f"- Model FINAL line: `{e['raw_final_line']}` → parsed **{fmt(e['parsed'])}** → **{'correct' if e['correct'] else 'wrong'}**")
    if not e['correct']:
        cc=[c for c in e['categories_consistent']]
        L.append(f"- Category: `{e['category']}` ({e['category_tier']}); also consistent with: {', '.join('`'+c+'`' for c in cc) if cc else '—'}")
        if e['single_gate_flips_matching']: L.append(f"- Single-gate flips reproducing the answer (exploratory): {', '.join(e['single_gate_flips_matching'])}")
        if e['readers_matched']: L.append(f"- Idealised readers giving the same answer: {', '.join(e['readers_matched'])}")
    if e['reasoning_excerpt']: L.append(f"- Reasoning excerpt: “{e['reasoning_excerpt']}”")
    elif not e['reasoning_present']: L.append("- Reasoning: none (response is the FINAL line only)")
    L.append(f"- Visual evidence: {e['visual_note']}")
    if e['counterpart_task_id']: L.append(f"- Counterpart: `{e['counterpart_task_id']}` ({e['counterpart_relation']})")
    if e.get('practical_implication'): L.append(f"- Practical implication (simplified semantics): {e['practical_implication']}")
    L.append("")
    return '\n'.join(L)
groups={'R1':[], 'R2':[], 'R3':[]}
for e in ex:
    groups[e['selection_reasons'][0][:2]].append(e)
HEAD = {"R1": "### 9.1 One example per error category (R1)\n",
        "R2": "### 9.2 Correct answers on matched-group traps (R2)\n",
        "R3": "### 9.3 Counterfactual pairs (R3)\n\nEach pair is listed base first, then variant. For reverse-query pairs, "
              "the two members share one image. A member already shown in an earlier subsection is not repeated.\n"}
for g in ('R1','R2','R3'):
    print(HEAD[g])
    for e in groups[g]:
        print(block(e))
