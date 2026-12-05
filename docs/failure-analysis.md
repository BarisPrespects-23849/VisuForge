# Failure analysis: `gemini-3.5-flash-lite` on VisuForge (exploratory)

**Status.** This is an exploratory analysis written after the 2026-12-05 cutoff analysis. It is not
confirmatory and changes no frozen number: H1–H4 and S1/S2 are reported only in `evidence/analysis/*.json` and are
unchanged. Every category here is **behavioural**. "Consistent with M" means the model's final answer equals the
answer an idealised reader making misreading M would give. It never means the model used M internally.
Machine-readable companion: `evidence/analysis/failure_cases.json`. Example images:
`evidence/analysis/failure_cases/`.

## 1. Data and scope

| Item | Value |
|---|---|
| Model | `gemini_light` / `gemini-3.5-flash-lite` (real API runs; not mock) |
| Benchmark, image condition | 4 runs (`outputs/runs/test/gemini_light/step{1,2,4,5}_*`), merged with the frozen `evaluate.hypotheses.merge_runs`. The 64 tasks shared by `textB` and `levels` come from the response cache and are identical. **440 unique tasks** |
| Benchmark, `text_only` | `step3_text_only_textB` (100 tasks; question only, no image) |
| Directional Shortcut Challenge | `outputs/runs/supp/gemini_light/challenge_direction_image` (40 tasks) |
| Final row | last line per `task_id` in `responses.jsonl`; checked identical (raw text, status, parse) to `scored.jsonl` |
| Statuses | **every final row is `ok`** (440 + 100 + 40). Earlier attempts included **49 `api_error` rows** (HTTP 503 etc.: step1 15, step2 21, step4 5, step5 6, challenge 2). They were retried under the §11a protocol, are infrastructure failures, and appear in no final row and in no count below |
| Scoring | strict, as in `scored.jsonl` (frozen `evaluate.parse.is_correct`) |
| References | Solver A (networkx on the scene) agrees with the independent Solver B (SVG reconstruction, Warshall) and the Rust verifier on 498/498 benchmark tasks (`evidence/rust_verify_summary.json`, `evidence/validation_summary.json`) and 40/40 challenge tasks (`evidence/challenge_direction/rust_verify.json`). Every example below shows Solver B's own answer |

Accuracy on the benchmark image condition is 335/440 (0.761), which matches `gemini_light.hypotheses.json`
(per-level n sums to 440). This document analyses the **105 wrong image rows**, the **7 wrong challenge rows** and,
separately, the **55 wrong `text_only` rows**.

## 2. Method

**Alternative answers.** For every wrong row, a script computed the answers below from the private scene JSON
(the model never saw it). They use the same answer definitions and the same `is_correct` comparison as the frozen
scorer.

1. **Pre-registered misreading operators** (`docs/semantics.md`): `crossing_as_junction`, `ignore_direction`,
   `ignore_state`, read from the stored `misread_answers`. The challenge also stores `reverse_direction`.
2. **Operator combinations** (crossing+direction, crossing+state, direction+state, all three), computed with the
   same graph rules.
3. **Idealised shortcut readers** from `src/visuforge/shortcuts/baselines.py`: `layout_prior`,
   `ltr_ignore_closed`, `undirected`, `spatial_proximity`, `majority` (fitted on `outputs/dev`), `question_only`,
   `legend_inclusive` (count = reference + 1 when the class is drawn in the legend).
4. **Family-specific checks.** Isolation: the set of tanks downstream of the named valve (`iso:gate_downstream`).
   Sets: the relation of the answer to the reference (superset, subset/empty, overlap/disjoint). Count: the
   difference from the reference and whether the class is in the legend. A "drawn-connection" check: does the answer
   name a tank that no drawn line connects to the source, even with every crossing read as a joint?
5. **Exploratory, added after reading the model's reasoning** (disclosed post hoc):
   (a) *single-gate flips*: the answer when exactly one valve or pump has its state inverted;
   (b) *single-arrow reversal* (challenge): the answer with exactly one pipe reversed;
   (c) a *reasoning-state check*: a tight regex extracts the states the reasoning text attributes to named
   valves and pumps ("closed valve XV-123", "XV-123 is closed", "XV-123: Open (outlined)") and compares them with
   the drawing. A hand check of 25 random hits found 25 genuine state assertions. The regex misses some phrasings,
   so its counts are a lower bound (example: the challenge row `t_d72823e3c98a` says "it is a solid (filled)
   bow-tie" and is not counted).

**Primary category (one per wrong row).** A fixed priority rule, applied by script:
`answer_format_error` → `hallucinated_component` → `count_legend_plus_one` → `count_other` → exactly one
single operator matches (`op_*`) → two or more single operators match (`multiple_operators`) → only a combination
matches (`combined_operators`) → `isolation_gate_downstream` → `connection_not_drawn` → otherwise a family-specific
**unexplained** bucket (`flow_false_no`, `flow_false_yes`, `reach_set_{over,under}_inclusion`/`substitution`,
`isolation_{over,under}_inclusion`/`substitution`, `route_gates`, `bottleneck`, all suffixed `_unexplained`).
The rule ranks specific, operator-predicted explanations above descriptive ones. Every other matching explanation
is kept in `categories_consistent`, so overlaps stay visible. The taxonomy was built on these same data, so it
is descriptive, not a validated classifier. `single_gate_state_flip` and `reasoning_misstates_gate_state` never
set the primary category: they were added after the outputs had been read.

**What is not a category.** Readers that answer "no"/"none" (`majority`, `question_only`, and on the benchmark
the all-arrows-reversed reader) coincide with **every** under-inclusion answer. Agreement with them carries almost
no information, so it is reported (`reader_agreement_counts`) but never used for attribution. On the frozen
benchmark, `ignore_direction` is read as **bidirectional (undirected) reading**, never as arrowhead misreading
(methodology §11b.3 item 1). Only the challenge speaks to arrowheads.

## 3. Where the errors are (benchmark, image condition)

| Slice | wrong / n | | Slice | wrong / n |
|---|---|---|---|---|
| **All** | **105 / 440** | | L1 | 1 / 43 |
| isolation | 39 / 127 | | L2 | 9 / 111 |
| reach_set | 36 / 128 | | L3 | 31 / 111 |
| flow | 20 / 123 | | L4 | 29 / 93 |
| count | 6 / 36 | | L5 | 35 / 82 |
| route_gates | 3 / 22 | | matched trap / control | 13 / 37 vs 5 / 37 |
| bottleneck | 1 / 4 | | pair rows: sensitivity / invariance | 40 / 120 vs 13 / 60 |

| Trap tag (non-exclusive) | wrong / tagged | wrong answers equal to that operator's answer |
|---|---|---|
| `crossing_as_junction` | **23 / 27** | 12 / 23 |
| `ignore_direction` | 23 / 61 | 15 / 23 |
| `ignore_state` | 53 / 223 | 25 / 53 |
| no tag | 38 / 189 | — |
| `disconnected` (descriptive) | 0 / 3 | — |

`crossing_as_junction` tasks are all at L3–L5 and mostly reach_set/isolation, so their high error rate is partly
a level effect. Within the same level and family, though, they are still worse. For example, L5 reach_set: 7/7
wrong with the tag against 7/21 without. In the 9 crossing matched groups, all 9 traps were wrong and 3 of 9
controls were wrong (`gemini_light.supplementary.json`, per-operator H3: b = 6, c = 0).

**Direction of the error.** Of the 91 wrong flow/reach_set/isolation answers, **63 over-include** (flow `yes` when
the reference is `no`: 12; reach_set superset: 26; isolation superset: 25) and **28 under-include** (flow `no` when
the reference is `yes`: 8; reach_set subset or empty: 7; isolation subset or empty: 13). The remaining 14 are
counts, routes, a bottleneck and 4 set substitutions.

## 4. Taxonomy and counts (image condition)

### 4.1 Primary categories (exclusive; sum = 105 benchmark + 7 challenge)

| Category | Tier | Benchmark | Challenge | Definition (short) |
|---|---|---|---|---|
| `op_ignore_state` | operator | **14** | 0 | answer = answer when closed valves / stopped pumps pass; no other single operator matches |
| `op_ignore_direction` | operator | **12** | **3** | answer = two-way-pipe answer (benchmark: bidirectional reading; challenge: an arrowhead contradicted) |
| `op_crossing_as_junction` | operator | 4 | 0 | answer = dotless crossings read as joints |
| `op_reverse_direction` | operator | — | 2 | challenge only: answer = all arrows reversed (both are `no`; see §6) |
| `multiple_operators` | operator | 11 | 2 | ≥ 2 single operators give this answer (benchmark: crossing+state 8, direction+state 3; challenge: direction+reverse 2) |
| `combined_operators` | operator | 4 | 0 | only two operators applied together reproduce it |
| `isolation_gate_downstream` | pattern | 5 | 0 | isolation answer = tanks downstream of the named valve (12 rows in total are consistent with it; see 4.3) |
| `count_legend_plus_one` | pattern | 2 | 0 | count = reference + 1 and the class is in the legend |
| `connection_not_drawn` | content | 6 | 0 | the answer names a tank with no drawn line to the source |
| `hallucinated_component` | content | **0** | 0 | no answer named a label absent from the scene |
| `answer_format_error` | format | **0** | 0 | every final row parsed (`ok`); every response contains a parsable `FINAL:` line |
| `count_other` | unexplained | 4 | 0 | wrong count, not legend-consistent (2 × −1, 1 × −3, 1 × +2) |
| `flow_false_no_unexplained` | unexplained | 8 | 0 | a drawn, open, arrow-consistent path was missed; no operator predicts this |
| `reach_set_over_inclusion_unexplained` | unexplained | 7 | 0 | strict superset, no operator matches |
| `reach_set_under_inclusion_unexplained` | unexplained | 7 | 0 | strict subset or empty |
| `reach_set_substitution_unexplained` | unexplained | 2 | 0 | overlapping or disjoint |
| `isolation_over_inclusion_unexplained` | unexplained | 6 | 0 | strict superset |
| `isolation_under_inclusion_unexplained` | unexplained | 8 | 0 | strict subset or empty |
| `isolation_substitution_unexplained` | unexplained | 1 | 0 | overlapping or disjoint |
| `route_gates_unexplained` | unexplained | 3 | 0 | wrong gate list (2 substitute one gate; 1 lists a longer gate sequence that is not a flowing route) |
| `bottleneck_unexplained` | unexplained | 1 | 0 | a valve not on any directed path |

Tiers on the benchmark: **operator-consistent 45/105 (43%)**: 41 match at least one single operator exactly and
4 match only a combination. **Pattern-consistent 7**, **content 6**, **unexplained 47 (45%)**. All 7 challenge
errors are operator-consistent.

### 4.2 "Consistent with" counts (non-exclusive, benchmark wrong rows, n = 105)

| Explanation | rows | Note |
|---|---|---|
| `op_ignore_state` | 25 | includes the rows shared with other operators |
| `op_ignore_direction` | 15 | bidirectional reading (not arrow reading) |
| `op_crossing_as_junction` | 12 | |
| any operator combination | 27 | combinations are permissive and add only 4 rows not matched by a single operator |
| `isolation_gate_downstream` | 12 | |
| `connection_not_drawn` | 7 | 5 of 7 are `remove_pipe` variants (see §5) |
| `count_legend_plus_one` | 2 | one of the two also equals a single-valve state flip, and its reasoning lists the drawn valves and names one solid valve as open, so the answer-based category and the stated reasoning disagree; the other (junction count) has no alternative explanation. Both rows are withheld (§9) |
| `single_gate_state_flip` (exploratory) | 60 | 36 rows are reproduced by exactly one gate. This check has low specificity: on a single path, flipping any gate gives the same "no"/"none" |
| `reasoning_misstates_gate_state` (exploratory) | 30 | see 4.4 |
| pair: `insensitive_to_truth_changing_edit` | 27 | wrong member of a sensitivity pair whose two answers are identical |
| pair: `changed_under_truth_preserving_edit` | 11 | wrong member of an invariance pair whose answers differ |
| reader `ltr_ignore_closed` / `spatial_proximity` / `undirected` / `layout_prior` | 31 / 17 / 15 / 10 | behavioural agreement only |
| reader `majority` = `question_only` | 25 | equals every "no"/"none" answer; uninformative |

### 4.3 Isolation: answering "what is downstream of V?"

In 49 isolation tasks the source does not currently feed the named valve, so closing it changes nothing and the
reference is empty. The model answered 35 of 49 correctly. Of the 14 wrong, **12 list exactly the tanks downstream
of the named valve**. On the 78 tasks where the source does feed the valve, it answered 53 correctly. This
behaviour fits answering "what lies downstream of V?" without first checking whether the source reaches V. Several
of these rows also state a closed valve near the source as open (e.g. `t_070a7b8bc66d`, `t_480469ab4ab1`). Either
reading reproduces the answer, so the two cannot be told apart from answers alone.

### 4.4 Stated component states (exploratory)

| | wrong rows (benchmark, n = 105) | correct rows (benchmark, n = 335) |
|---|---|---|
| rows with any reasoning before `FINAL:` | 85 | 315 |
| rows asserting ≥ 1 gate state | 78 | 244 |
| rows with ≥ 1 **misstated** gate state | **30 (29%)** | 17 (5%) |
| misstated / asserted states | 33 / 272 (12%) | 17 / 640 (2.7%) |
| direction of misstatements | 24 closed→"open", 9 open→"closed" | 8 closed→"open", 9 open→"closed" |

In **18 of the 30** wrong rows with a misstatement, flipping just the misstated gate in the scene reproduces the
model's final answer exactly. Two independent observables, the stated reasoning and the answer, then agree on a
state misreading. The reasoning is still model output, not a view of computation, and correct answers sometimes
carry misstatements too (3% of asserted states in correct rows). Twenty wrong rows have no reasoning at all (the response is
only the `FINAL:` line), against 20 of the 335 correct rows.

## 5. Counterfactual pairs

Benchmark pairs (image), from `failure_cases.json` → `pairs`. The identical-answer counts reproduce H4:
I_sens = 24/60 and I_inv = 20/30.

| Mutation (kind) | pairs | both correct | one wrong | both wrong | identical answers | wrong variants equal to the **base** reference |
|---|---|---|---|---|---|---|
| `toggle_gate` (sens.) | 25 | 17 | 5 | 3 | 5 | 1 / 6 |
| `reverse_pipe` (sens.) | 18 | **4** | 11 | 3 | 11 | **10 / 12** |
| `remove_pipe` (sens.) | 17 | 6 | 10 | 1 | 8 | **7 / 10** |
| `relayout` (inv.) | 15 | 6 | 8 | 1 | 7 | 0 / 7 |
| `restyle` (inv.) | 15 | 13 | 1 | 1 | 13 | 0 / 1 |

The two members of a pair were sent as separate requests, so the model never saw the base image when it answered
the variant. When a single valve's fill changes (`toggle_gate`), the answer usually follows (17/25 both correct).
When one pipe is reversed or removed, the wrong variant answers mostly **equal the reference of the unedited
image** (10/12 and 7/10). For `reverse_pipe` this is the bidirectional-reading pattern. For `remove_pipe` the
answer relies on a pipe that is not drawn: 5 of the 7 `connection_not_drawn` rows are `remove_pipe` variants. A
pure relayout changes the answer in 8 of 15 pairs (7 of the wrong members are variants), while a palette restyle
almost never does (13/15 both correct).

## 6. Directional Shortcut Challenge (supplementary, §14)

7/40 wrong, all flow (S1: 29/36 direction-sensitive tasks correct, as reported in `gemini_light.challenge.json`).
**5** are false "yes" answers consistent with `ignore_direction`: 3 primary, plus 2 that also equal the
all-reversed answer. In each, a path exists only if at least one pipe is traversed against its arrowhead (the `ignore_direction`
answer is yes). In 4 of the 5, the
reasoning states that the arrows or flow directions agree, or describes an arrowhead opposite to the drawn one
(`t_0190bcc3d64a`, `t_29441171827b`, `t_ce47ba40a7e1`, `t_ca77614a4794`). `t_cbb2865e455c` does not mention
arrows.
**2** are false "no" answers (`t_bbc318fd065e`, `t_d72823e3c98a`). Their answers equal the all-arrows-reversed
reader, but in **both** the reasoning names an outlined (open) valve as solid/closed (XV-660, XV-335). The
answer-only category (`op_reverse_direction`) and the stated reason therefore disagree. We report both and claim
neither as the cause. Pairs: `reverse_pipe` 1/4 both correct (all 3 wrong variants equal the base reference),
`reorient` 3/4, reverse-query 6/8. Here the "base"/"variant" columns of the JSON have no meaning, because both
members share one image. The 4 legend-scoped count tasks and the 4 reach_set tasks were all correct.

## 7. `text_only` condition (not visual errors)

Without the image the model sees no labels except those in the question, so wrong answers are expected and are
**not** taxonomised. Results: 55/100 wrong (flow 21/43, reach_set 24/36, isolation 10/21). Across all 100 answers it
said "none" 53 times, "no" 25, "yes" 18, and listed labels 4 times. The wrong answers are reach_set "none" 20,
isolation "none" 10, flow "no" 13, flow "yes" 8, and reach_set labels 4. This is a default-negative guess pattern;
the confirmatory comparison is H1 (image 0.78 against text_only 0.45 on the same 100 tasks, exact McNemar
p = 1.1e-6).

## 8. Five main observations

1. **Errors grow with structure and are mostly over-inclusion.** 95 of 105 errors are at L3–L5, and 75 are in the
   two set families. Among flow/set errors, over-inclusion outnumbers under-inclusion 63 to 28. For flow and
   reach_set (38 to 15) this is the direction the misreading operators predict, since they only add connectivity.
2. **Dotless crossings are the sharpest trap.** 23/27 crossing-tagged tasks are wrong, and all 9 crossing matched
   traps are wrong against 3/9 controls. Only 12 of the 23 wrong answers equal the crossing-as-joint answer
   exactly, so the effect is clearer in accuracy than in attribution.
3. **State reading is the most frequent operator match, and the model's own reasoning corroborates it.**
   `ignore_state` matches 25 wrong answers. 29% of wrong rows (against 5% of correct rows) misstate a valve or pump
   state in the reasoning, mostly closed→"open". In 18 rows, flipping just that gate reproduces the answer.
4. **Edits to a single pipe are often not tracked.** When one pipe is reversed or removed, the wrong variant
   answers mostly equal the unedited image's reference (10/12 and 7/10). Valve-fill toggles are tracked much better
   (17/25 pairs both correct). Relayout alone flips the answer in 8/15 invariance pairs.
5. **45% of benchmark errors are unexplained by any tested operator.** These include 8 missed open paths, a route
   through a tank with no outlet, and a bottleneck valve off every path. On the challenge, 5 of 7 errors traverse
   a pipe against its arrowhead, and the 2 "no" errors cite a closed valve that is drawn open.

## 9. Representative examples

**Selection rule (stated before selection, applied by script, no manual choice).**
R1: for each dataset (benchmark image condition; challenge) and each primary category with ≥ 1 error, the error
with the lowest `task_id` in lexicographic order.
R2: the two lowest `task_id`s among benchmark image rows that are the **trap** member of a matched group and were
answered correctly.
R3: for each pair kind (benchmark sensitivity, invariance; challenge reverse_pipe, reorient, reverse-query), the
first pair by `pair_id` that is (a) both correct and (b) exactly one wrong; both members are shown.
**Human-audit exclusion (applied before R1–R3).** The blind human audit (packet v2, 40 tasks) has not yet been
performed and must stay blind. A task is therefore never eligible if its scene is a packet-v2 scene (the `scene_id`
column of the audit key; no other column is read) or is the counterfactual pair partner of one. A partner differs
by a single edit, so showing it would effectively show the audit image. A pair is eligible only if neither member
is withheld, and the next eligible item under the same rule is taken instead. The exclusion covers 63 scenes
(packet scenes plus partners) and 29 of the 112 error rows. Those rows **stay in every count**. In
`failure_cases.json` (`all_errors`, `text_only_errors`, `pairs`) their question, reference, answers, label-bearing
fields, image and notes are set to null and marked `"withheld"`. This document cites no withheld task, scene, image
or question. `evidence/human_audit_v2_exclusions.txt` lists scenes kept *out* of the packet because they are
already public, so it adds no exclusions here. Because both `count_legend_plus_one` rows are withheld, that
category has no example.
The rule yields 20 R1, 2 R2 and 20 R3 rows. Because `t_bbc318fd065e` is selected by both R1 and R3, that makes
**41 distinct tasks on 39 images**. The visual notes come from viewing each PNG. They describe what is drawn, plus
the model's own words where it gave reasoning. Coordinates are approximate pixel positions in the 1280×960 image.

Because R1 takes one example per category, rare categories are over-represented relative to their frequency.
Read the frequencies in §4, not in this list.

### 9.1 One example per error category (R1)

#### `t_046105740fbd` (benchmark, L2, isolation) — isolation_over_inclusion_unexplained

- Diagram: `outputs/benchmark/public/images/d7bb896126a04c67.png` (copy: `evidence/analysis/failure_cases/d7bb896126a04c67.png`)
- Question: Suppose valve XV-568 were closed and nothing else changed. Which tanks that can currently receive material from TK-975 would no longer receive any? List their labels, or answer none.
- Design: trap tags: ignore_state; pair pr_4e3c059272de (sensitivity/toggle_gate, variant)
- Reference: **TK-283** (Solver B: TK-283; Solver A/B agree: yes)
- Model FINAL line: `FINAL: TK-283, TK-435` → parsed **TK-283, TK-435** → **wrong**
- Category: `isolation_over_inclusion_unexplained` (unexplained); also consistent with: `isolation_over_inclusion`
- Reasoning excerpt: “TK-435 (via the return line feeding into the lower junction and through open valve XV-848)”
- Visual evidence: TK-435 hangs off the lower branch behind two solid (closed) bow-ties, XV-146 and XV-407, so TK-975 does not currently feed it; only TK-283 depends on XV-568. The return line leaving XV-848 carries an upward arrowhead into the upper network. The model's text routes material to TK-435 along that return line, i.e. against its arrowhead, and through XV-848, which does not lead to TK-435.
- Counterpart: `t_2ec3cc3803c9` (pair:sensitivity/toggle_gate)

#### `t_070a7b8bc66d` (benchmark, L2, isolation) — op_ignore_state

- Diagram: `outputs/benchmark/public/images/56ee27283198d109.png` (copy: `evidence/analysis/failure_cases/56ee27283198d109.png`)
- Question: Suppose valve XV-921 were closed and nothing else changed. Which tanks that can currently receive material from TK-175 would no longer receive any? List their labels, or answer none.
- Design: trap tags: ignore_state; pair pr_7788577029dd (invariance/relayout, base)
- Reference: **none** (Solver B: none; Solver A/B agree: yes)
- Model FINAL line: `FINAL: TK-807` → parsed **TK-807** → **wrong**
- Category: `op_ignore_state` (operator-consistent); also consistent with: `changed_under_truth_preserving_edit`, `combo_all_three`, `combo_crossing+state`, `combo_direction+state`, `isolation_gate_downstream`, `isolation_over_inclusion`, `op_ignore_state`, `reasoning_misstates_gate_state`, `single_gate_state_flip`
- Single-gate flips reproducing the answer (exploratory): XV-731:closed->open
- Idealised readers giving the same answer: ltr_ignore_closed
- Reasoning excerpt: “TK-175 supplies material through open valve XV-731 to the main network.”
- Visual evidence: XV-731, directly after TK-175, is drawn as a solid bow-tie (closed), so TK-175 currently feeds nothing and closing XV-921 changes nothing. The model's text calls XV-731 open. Flipping XV-731 alone reproduces the answer TK-807, as does ignore_state.
- Counterpart: `t_baaeea5cd286` (pair:invariance/relayout)
- Practical implication (simplified semantics): Valve/pump state is the only thing separating 'reachable' from 'blocked' here; a reader that treats a closed valve as open would report flow or loss of supply where, under our simplified semantics, there is none.

#### `t_074e216a35ab` (benchmark, L5, bottleneck) — bottleneck_unexplained

- Diagram: `outputs/benchmark/public/images/e298733871561b14.png` (copy: `evidence/analysis/failure_cases/e298733871561b14.png`)
- Question: Material can currently flow from TK-634 to TK-233. Exactly one open valve, if it were closed, would stop all flow from TK-634 to TK-233. Which valve is it? Answer with its label.
- Reference: **XV-169** (Solver B: XV-169; Solver A/B agree: yes)
- Model FINAL line: `FINAL: XV-133` → parsed **XV-133** → **wrong**
- Category: `bottleneck_unexplained` (unexplained); also consistent with: —
- Reasoning: none (response is the FINAL line only)
- Visual evidence: Dense level-5 diagram with 9 dotless crossings and two instrument distractors. The response is only 'FINAL: XV-133', with no reasoning. XV-133 is an open valve in the upper right whose line heads toward TK-233, but by the drawn arrowheads it is not on any directed path from TK-634. The true cut valve, XV-169, sits directly after TK-634.

#### `t_07edc47d4b58` (benchmark, L5, isolation) — connection_not_drawn

- Diagram: `outputs/benchmark/public/images/a12c8b94fc78c487.png` (copy: `evidence/analysis/failure_cases/a12c8b94fc78c487.png`)
- Question: Suppose valve XV-679 were closed and nothing else changed. Which tanks that can currently receive material from TK-974 would no longer receive any? List their labels, or answer none.
- Design: pair pr_3863089f2a9f (sensitivity/remove_pipe, variant)
- Reference: **none** (Solver B: none; Solver A/B agree: yes)
- Model FINAL line: `FINAL: TK-198, TK-570` → parsed **TK-198, TK-570** → **wrong**
- Category: `connection_not_drawn` (content); also consistent with: `connection_not_drawn`, `isolation_over_inclusion`, `reasoning_misstates_gate_state`
- Reasoning excerpt: “Valve XV-679 is located directly on the common supply line for both TK-570 and TK-198.”
- Visual evidence: Remove-pipe variant. XV-679's inlet side is not connected to anything; its outlet runs along the bottom to the dot that feeds TK-198. TK-570 is fed directly from TK-974 -> P-231 -> dot -> XV-240. The model's text puts XV-679 on a common supply line to TK-570 and TK-198, but no drawn line links TK-198 to TK-974. It also calls XV-318 open; XV-318 is drawn solid.
- Counterpart: `t_521253c0cc67` (pair:sensitivity/remove_pipe)
- Practical implication (simplified semantics): The answer relies on a connection absent from the drawing.

#### `t_085e4fe5c5b2` (benchmark, L4, flow) — multiple_operators

- Diagram: `outputs/benchmark/public/images/b8ee8f86c232e78a.png` (copy: `evidence/analysis/failure_cases/b8ee8f86c232e78a.png`)
- Question: Can material flow from TK-914 to TK-207? Answer yes or no.
- Design: trap tags: crossing_as_junction, ignore_state; matched group mg_188aac37bf28 (crossing_as_junction, trap)
- Reference: **no** (Solver B: no; Solver A/B agree: yes)
- Model FINAL line: `FINAL: yes` → parsed **yes** → **wrong**
- Category: `multiple_operators` (operator-consistent); also consistent with: `combo_all_three`, `combo_crossing+direction`, `combo_crossing+state`, `combo_direction+state`, `op_crossing_as_junction`, `op_ignore_state`, `single_gate_state_flip`
- Single-gate flips reproducing the answer (exploratory): P-609:closed->open
- Idealised readers giving the same answer: ltr_ignore_closed
- Reasoning: none (response is the FINAL line only)
- Visual evidence: TK-207 is fed only through XV-932. XV-932's inlet line descends from the loop behind the stopped pump P-609 (circle with X). The open route from TK-914 (XV-872, XV-976) meets the XV-932 line only at a dotless crossing near (740, 500). Reading that crossing as a joint, or reading P-609 as running, both give 'yes'. The response has no reasoning, so the two readings cannot be separated.
- Counterpart: `t_2d72e9fbf9a1` (matched_group:crossing_as_junction)
- Practical implication (simplified semantics): Two different misreadings give this answer; the behaviour cannot be attributed to one.

#### `t_13c9407aa89c` (benchmark, L3, isolation) — isolation_under_inclusion_unexplained

- Diagram: `outputs/benchmark/public/images/c465082acd3ee5a6.png` (copy: `evidence/analysis/failure_cases/c465082acd3ee5a6.png`)
- Question: Suppose valve XV-214 were closed and nothing else changed. Which tanks that can currently receive material from TK-314 would no longer receive any? List their labels, or answer none.
- Design: trap tags: ignore_state; matched group mg_575a0320fb15 (ignore_state, trap)
- Reference: **TK-365** (Solver B: TK-365; Solver A/B agree: yes)
- Model FINAL line: `FINAL: none` → parsed **none** → **wrong**
- Category: `isolation_under_inclusion_unexplained` (unexplained); also consistent with: `isolation_under_inclusion`, `single_gate_state_flip`
- Single-gate flips reproducing the answer (exploratory): XV-321:open->closed, XV-952:open->closed
- Idealised readers giving the same answer: majority, question_only
- Reasoning: none (response is the FINAL line only)
- Visual evidence: TK-365 is fed only via XV-214 -> dot -> XV-952 (all outlined). XV-214's outlet crosses a vertical line without a dot at about x = 720. The response is only 'FINAL: none', with no reasoning, and no tested operator reproduces 'none'.
- Counterpart: `t_679d9a6a263f` (matched_group:ignore_state)

#### `t_1bde53e67362` (benchmark, L5, count) — count_other

- Diagram: `outputs/benchmark/public/images/400f6adf0a0b06a4.png` (copy: `evidence/analysis/failure_cases/400f6adf0a0b06a4.png`)
- Question: How many valves are closed in the diagram? Answer with a single integer.
- Reference: **3** (Solver B: 3; Solver A/B agree: yes)
- Model FINAL line: `FINAL: 2` → parsed **2** → **wrong**
- Category: `count_other` (unexplained); also consistent with: `reasoning_misstates_gate_state`, `single_gate_state_flip`
- Single-gate flips reproducing the answer (exploratory): XV-743:closed->open, XV-566:closed->open, XV-342:closed->open
- Idealised readers giving the same answer: majority, question_only
- Reasoning excerpt: “XV-566: Outlined triangles”
- Visual evidence: Three solid (closed) bow-ties are drawn: XV-342, XV-743 and XV-566. The model's enumeration lists all 7 valves but calls XV-566 outlined (open); XV-566 is drawn solid, next to the FI-675 instrument.
- Practical implication (simplified semantics): A symbol state or a symbol itself is miscounted.

#### `t_1dca85771c98` (benchmark, L3, reach_set) — reach_set_under_inclusion_unexplained

- Diagram: `outputs/benchmark/public/images/52467af13893ef6b.png` (copy: `evidence/analysis/failure_cases/52467af13893ef6b.png`)
- Question: Material is released from TK-832. Which other tanks can it reach? List every reachable tank label, or answer none.
- Design: trap tags: ignore_direction, ignore_state
- Reference: **TK-892** (Solver B: TK-892; Solver A/B agree: yes)
- Model FINAL line: `FINAL: none` → parsed **none** → **wrong**
- Category: `reach_set_under_inclusion_unexplained` (unexplained); also consistent with: `reach_set_under_inclusion`, `single_gate_state_flip`
- Single-gate flips reproducing the answer (exploratory): XV-848:open->closed, P-878:open->closed
- Idealised readers giving the same answer: majority, question_only
- Reasoning excerpt: “Since all available paths from TK-832 are blocked by either a stopped pump or a closed valve, no other tanks can be reached.”
- Visual evidence: TK-832 -> XV-848 -> dot. From the dot, one line goes up and around the top-right loop, down the right side and back left to the running pump P-878, which feeds TK-892. The model's text considers only the two short branches at the dot, toward the stopped P-161 and the solid XV-453, and misses the loop.

#### `t_21055340cad9` (benchmark, L3, flow) — flow_false_no_unexplained

- Diagram: `outputs/benchmark/public/images/53cf2d7de1d329bf.png` (copy: `evidence/analysis/failure_cases/53cf2d7de1d329bf.png`)
- Question: Can material flow from TK-779 to TK-420? Answer yes or no.
- Design: pair pr_72555f816115 (sensitivity/reverse_pipe, base)
- Reference: **yes** (Solver B: yes; Solver A/B agree: yes)
- Model FINAL line: `FINAL: no` → parsed **no** → **wrong**
- Category: `flow_false_no_unexplained` (unexplained); also consistent with: `flow_false_no`, `single_gate_state_flip`
- Single-gate flips reproducing the answer (exploratory): XV-911:open->closed, XV-887:open->closed
- Idealised readers giving the same answer: majority, question_only, spatial_proximity
- Reasoning excerpt: “the arrow on this vertical pipe points upward (from the P-329 output line to the upper line)”
- Visual evidence: The path TK-779 -> XV-911 -> dot -> (left, then down) -> XV-887 -> TK-420 is all open and follows its arrowheads, but it threads a region with three dotless crossings. The upward arrowhead the model cites belongs to the crossing pipe that rises from the P-329 side to XV-713. It is not on the connecting pipe, which descends from the dot below XV-911.
- Counterpart: `t_eb6d785a1efb` (pair:sensitivity/reverse_pipe)
- Practical implication (simplified semantics): A real, drawn, open path is missed; the opposite of the trap direction (no operator predicts it).

#### `t_2ed033fed1e1` (benchmark, L3, reach_set) — op_ignore_direction

- Diagram: `outputs/benchmark/public/images/ace2b740d70b53fb.png` (copy: `evidence/analysis/failure_cases/ace2b740d70b53fb.png`)
- Question: Material is released from TK-308. Which other tanks can it reach? List every reachable tank label, or answer none.
- Design: trap tags: ignore_direction; pair pr_b65314970c22 (sensitivity/reverse_pipe, variant)
- Reference: **none** (Solver B: none; Solver A/B agree: yes)
- Model FINAL line: `FINAL: TK-301` → parsed **TK-301** → **wrong**
- Category: `op_ignore_direction` (operator-consistent); also consistent with: `op_ignore_direction`, `reach_set_over_inclusion`
- Idealised readers giving the same answer: layout_prior, undirected
- Reasoning excerpt: “Material leaves TK-308, passes through the open valve XV-451”
- Visual evidence: Reverse-pipe variant. The arrowhead on the TK-308 to XV-451 pipe points down into TK-308, so TK-308 has no outflow (reference: none). The model's text has material leaving TK-308 through XV-451. Its answer, TK-301, equals the reference of the base image t_4355e25bc3ac, which is identical except for that arrowhead. On the benchmark this counts as bidirectional reading, not as evidence about arrowhead reading (methodology §11b.3).
- Counterpart: `t_4355e25bc3ac` (pair:sensitivity/reverse_pipe)
- Practical implication (simplified semantics): On the benchmark this is consistent with treating pipes as two-way (not evidence about arrow reading, §11b.3). On the challenge, where layout and flow direction conflict, it means a drawn arrowhead was contradicted.

#### `t_36d0a5783a3b` (benchmark, L5, isolation) — isolation_gate_downstream

- Diagram: `outputs/benchmark/public/images/623c8c721783d8cd.png` (copy: `evidence/analysis/failure_cases/623c8c721783d8cd.png`)
- Question: Suppose valve XV-941 were closed and nothing else changed. Which tanks that can currently receive material from TK-987 would no longer receive any? List their labels, or answer none.
- Design: pair pr_bbeec071a6d2 (sensitivity/remove_pipe, variant)
- Reference: **none** (Solver B: none; Solver A/B agree: yes)
- Model FINAL line: `FINAL: TK-560` → parsed **TK-560** → **wrong**
- Category: `isolation_gate_downstream` (pattern-consistent); also consistent with: `connection_not_drawn`, `insensitive_to_truth_changing_edit`, `isolation_gate_downstream`, `isolation_over_inclusion`
- Idealised readers giving the same answer: spatial_proximity
- Reasoning excerpt: “Material flows from TK-987 through running pump P-624 to a junction.”
- Visual evidence: Remove-pipe variant. TK-987's line ends at the running pump P-624, whose outlet is not connected. XV-941 and TK-560 sit in a separate branch that starts at an unfed dot. The model's text says that P-624 leads to a junction with XV-941; that pipe is absent from this image. The answer equals the tanks downstream of XV-941.
- Counterpart: `t_dda41e6c1f01` (pair:sensitivity/remove_pipe)
- Practical implication (simplified semantics): The answer lists what lies downstream of the valve without checking whether the source currently feeds it; in an isolation question this over-reports affected tanks.

#### `t_4355e25bc3ac` (benchmark, L3, reach_set) — op_crossing_as_junction

- Diagram: `outputs/benchmark/public/images/cd93a70a8e96afa1.png` (copy: `evidence/analysis/failure_cases/cd93a70a8e96afa1.png`)
- Question: Material is released from TK-308. Which other tanks can it reach? List every reachable tank label, or answer none.
- Design: trap tags: crossing_as_junction, ignore_state; pair pr_b65314970c22 (sensitivity/reverse_pipe, base)
- Reference: **TK-301** (Solver B: TK-301; Solver A/B agree: yes)
- Model FINAL line: `FINAL: TK-301, TK-314` → parsed **TK-301, TK-314** → **wrong**
- Category: `op_crossing_as_junction` (operator-consistent); also consistent with: `combo_crossing+direction`, `op_crossing_as_junction`, `reach_set_over_inclusion`, `single_gate_state_flip`
- Single-gate flips reproducing the answer (exploratory): XV-474:closed->open
- Reasoning excerpt: “after the pump, the pipe splits to feed both TK-314 and TK-301”
- Visual evidence: TK-314 is fed only from the loop behind the solid XV-474. P-671's inlet line crosses the vertical line that rises to TK-314 at about (420, 500), with no dot. The model's text says the line splits after the pump to feed both tanks; P-671's outlet in fact goes only to TK-301.
- Counterpart: `t_2ed033fed1e1` (pair:sensitivity/reverse_pipe)
- Practical implication (simplified semantics): A dotless crossing read as a joint invents a connection; downstream conclusions (what is reachable, what is lost) then include tanks that are not connected under R5.

#### `t_4dc786dede5b` (benchmark, L4, reach_set) — reach_set_substitution_unexplained

- Diagram: `outputs/benchmark/public/images/6606627488f5089b.png` (copy: `evidence/analysis/failure_cases/6606627488f5089b.png`)
- Question: Material is released from TK-469. Which other tanks can it reach? List every reachable tank label, or answer none.
- Design: trap tags: crossing_as_junction, ignore_state
- Reference: **TK-899** (Solver B: TK-899; Solver A/B agree: yes)
- Model FINAL line: `FINAL: TK-799` → parsed **TK-799** → **wrong**
- Category: `reach_set_substitution_unexplained` (unexplained); also consistent with: `reach_set_substitution`, `reasoning_misstates_gate_state`
- Reasoning excerpt: “Another branch goes through the open valve XV-635 directly into TK-799.”
- Visual evidence: TK-799 sits behind the solid (closed) XV-635. TK-899 is reached via XV-324 and the running pump P-930. The model's text calls XV-635 open and says the P-930 branch runs into the stopped P-519.

#### `t_9b3a5065411c` (benchmark, L5, reach_set) — combined_operators

- Diagram: `outputs/benchmark/public/images/563fd027d434ae68.png` (copy: `evidence/analysis/failure_cases/563fd027d434ae68.png`)
- Question: Material is released from TK-659. Which other tanks can it reach? List every reachable tank label, or answer none.
- Design: trap tags: ignore_state; matched group mg_dd059bf99e47 (crossing_as_junction, control)
- Reference: **none** (Solver B: none; Solver A/B agree: yes)
- Model FINAL line: `FINAL: TK-236, TK-255, TK-308` → parsed **TK-236, TK-255, TK-308** → **wrong**
- Category: `combined_operators` (operator-consistent); also consistent with: `combo_crossing+state`, `reach_set_over_inclusion`, `reasoning_misstates_gate_state`
- Reasoning excerpt: “Material leaves TK-659 and passes through the open valve XV-227.”
- Visual evidence: XV-227, directly after TK-659, is drawn solid (closed), so TK-659 reaches nothing. The model's text calls XV-227 open. It also routes from TK-236 onward to TK-255, although TK-236 has no outgoing pipe. Only crossing_as_junction + ignore_state together reproduce the three-tank answer. This task is the control member of a crossing matched group.
- Counterpart: `t_f45cb956b9fe` (matched_group:crossing_as_junction)
- Practical implication (simplified semantics): Only two misreadings together reproduce the answer; weak attribution.

#### `t_a0ea968c4673` (benchmark, L3, reach_set) — reach_set_over_inclusion_unexplained

- Diagram: `outputs/benchmark/public/images/10718baffcd810f3.png` (copy: `evidence/analysis/failure_cases/10718baffcd810f3.png`)
- Question: Material is released from TK-342. Which other tanks can it reach? List every reachable tank label, or answer none.
- Design: trap tags: ignore_state; pair pr_dd6089e09bcf (invariance/restyle, base)
- Reference: **TK-398** (Solver B: TK-398; Solver A/B agree: yes)
- Model FINAL line: `FINAL: TK-398, TK-450` → parsed **TK-398, TK-450** → **wrong**
- Category: `reach_set_over_inclusion_unexplained` (unexplained); also consistent with: `changed_under_truth_preserving_edit`, `reach_set_over_inclusion`, `single_gate_state_flip`
- Single-gate flips reproducing the answer (exploratory): XV-372:closed->open
- Reasoning excerpt: “Path 3 (Down): Follows the vertical pipe down into TK-450.”
- Visual evidence: TK-450 is fed only by the vertical line coming from the solid XV-372 branch. The model reads XV-372 correctly as closed, but then attributes the vertical line into TK-450 to the junction after XV-521, a connection not drawn. Flipping XV-372 also reproduces the answer, but the stated reasoning does not support that reading.
- Counterpart: `t_df946f00a571` (pair:invariance/restyle)

#### `t_cec8051f112d` (benchmark, L4, isolation) — isolation_substitution_unexplained

- Diagram: `outputs/benchmark/public/images/6e189e42fbbab223.png` (copy: `evidence/analysis/failure_cases/6e189e42fbbab223.png`)
- Question: Suppose valve XV-390 were closed and nothing else changed. Which tanks that can currently receive material from TK-705 would no longer receive any? List their labels, or answer none.
- Design: trap tags: crossing_as_junction, ignore_direction; matched group mg_8d069f26dcd3 (crossing_as_junction, trap)
- Reference: **TK-425, TK-893** (Solver B: TK-425, TK-893; Solver A/B agree: yes)
- Model FINAL line: `FINAL: TK-502, TK-893` → parsed **TK-502, TK-893** → **wrong**
- Category: `isolation_substitution_unexplained` (unexplained); also consistent with: `isolation_substitution`, `reasoning_misstates_gate_state`
- Reasoning excerpt: “Open valve XV-473 leading to TK-502.”
- Visual evidence: TK-502 sits behind the solid (closed) XV-473, so it is not currently fed. The model's text calls XV-473 open and claims TK-425 has a second feed via XV-382. Solver A finds that TK-425's only feed passes XV-390.
- Counterpart: `t_0e36091fdcc5` (matched_group:crossing_as_junction)

#### `t_ef9656d97c6d` (benchmark, L5, route_gates) — route_gates_unexplained

- Diagram: `outputs/benchmark/public/images/8ef293b727626065.png` (copy: `evidence/analysis/failure_cases/8ef293b727626065.png`)
- Question: There is exactly one route by which material can flow from TK-302 to TK-814. List, in flow order, the labels of the valves and pumps on that route, or answer none if there are none.
- Reference: **XV-388, P-260** (Solver B: XV-388, P-260; Solver A/B agree: yes)
- Model FINAL line: `FINAL: XV-388, P-916, XV-708, XV-531` → parsed **XV-388, P-916, XV-708, XV-531** → **wrong**
- Category: `route_gates_unexplained` (unexplained); also consistent with: `reasoning_misstates_gate_state`
- Reasoning excerpt: “Flow continues to pump P-916 (running).”
- Visual evidence: Dense diagram with 8 dotless crossings. The true route is TK-302 -> XV-388 -> dot -> P-260 -> ... -> TK-814. The model's route includes P-916, which sits on TK-966's line with no drawn connection to TK-302, and XV-531, which is drawn solid but which the text calls open.

#### `t_0190bcc3d64a` (challenge_direction, L2, flow) — op_ignore_direction

- Diagram: `outputs/challenge_direction/public/images/9462a76476565daa.png` (copy: `evidence/analysis/failure_cases/9462a76476565daa.png`)
- Question: Can material flow from TK-540 to TK-392? Answer yes or no.
- Design: trap tags: ignore_direction; pair pr_14067f8c6f6d (sensitivity/reverse_pipe, variant)
- Reference: **no** (Solver B: no; Solver A/B agree: yes)
- Model FINAL line: `FINAL: yes` → parsed **yes** → **wrong**
- Category: `op_ignore_direction` (operator-consistent); also consistent with: `combo_all_three`, `combo_crossing+direction`, `combo_direction+state`, `op_ignore_direction`, `single_arrow_reversal`
- Idealised readers giving the same answer: undirected
- Reasoning excerpt: “the flow direction arrows align correctly”
- Visual evidence: Challenge reverse-pipe variant. The only arrowhead on the TK-392 to XV-813 segment points away from TK-392, toward XV-813, so both pipes at XV-813 point into it and nothing reaches TK-392. This image differs from its base only in that one arrowhead. The model's text says the arrows align.
- Counterpart: `t_d72823e3c98a` (pair:reverse_pipe/reverse_pipe)
- Practical implication (simplified semantics): On the benchmark this is consistent with treating pipes as two-way (not evidence about arrow reading, §11b.3). On the challenge, where layout and flow direction conflict, it means a drawn arrowhead was contradicted.

#### `t_29441171827b` (challenge_direction, L2, flow) — multiple_operators

- Diagram: `outputs/challenge_direction/public/images/cd8496f095439c46.png` (copy: `evidence/analysis/failure_cases/cd8496f095439c46.png`)
- Question: Can material flow from TK-937 to TK-599? Answer yes or no.
- Design: trap tags: ignore_direction, reverse_direction; reverse-query pair rv_483557325844
- Reference: **no** (Solver B: no; Solver A/B agree: yes)
- Model FINAL line: `FINAL: yes` → parsed **yes** → **wrong**
- Category: `multiple_operators` (operator-consistent); also consistent with: `combo_all_three`, `combo_crossing+direction`, `combo_direction+state`, `op_ignore_direction`, `op_reverse_direction`, `same_answer_both_directions`
- Idealised readers giving the same answer: layout_prior, ltr_ignore_closed, spatial_proximity, undirected
- Reasoning excerpt: “Since all arrows on this path point in the direction of flow”
- Visual evidence: Both arrowheads on the TK-599 -> XV-597 -> TK-937 run point toward TK-937, so flow goes from TK-599 to TK-937 only. The model traces the run in the opposite direction and states that the arrows agree.
- Counterpart: `t_63ec7bcf10f9` (pair:reverse_query)
- Practical implication (simplified semantics): Two different misreadings give this answer; the behaviour cannot be attributed to one.

#### `t_bbc318fd065e` (challenge_direction, L2, flow) — op_reverse_direction

- Diagram: `outputs/challenge_direction/public/images/20224bedd4e891a2.png` (copy: `evidence/analysis/failure_cases/20224bedd4e891a2.png`)
- Question: Can material flow from TK-374 to TK-158? Answer yes or no.
- Design: trap tags: reverse_direction; reverse-query pair rv_434f687fedab
- Reference: **yes** (Solver B: yes; Solver A/B agree: yes)
- Model FINAL line: `FINAL: no` → parsed **no** → **wrong**
- Category: `op_reverse_direction` (operator-consistent); also consistent with: `flow_false_no`, `op_reverse_direction`, `reasoning_misstates_gate_state`, `same_answer_both_directions`, `single_arrow_reversal`, `single_gate_state_flip`
- Single-gate flips reproducing the answer (exploratory): P-889:open->closed, XV-660:open->closed
- Idealised readers giving the same answer: layout_prior, ltr_ignore_closed, majority, question_only
- Reasoning excerpt: “Valve XV-660 is solid (filled), meaning it is closed and blocks flow.”
- Visual evidence: Flow runs downward: TK-374 -> P-889 (running) -> dot -> XV-660 (outlined, open) -> TK-158. The answer 'no' equals the reverse-direction reader's answer, but the model's text gives a different reason: it says XV-660 is solid (closed), and XV-660 is drawn outlined. On its reverse-query counterpart t_d7bc49feb228 (TK-158 -> TK-374, reference no) the model also answered 'no', so it gave the same answer in both directions.
- Counterpart: `t_d7bc49feb228` (pair:reverse_query)

### 9.2 Correct answers on matched-group traps (R2)

#### `t_136a42175d44` (benchmark, L2, isolation) — correct

- Diagram: `outputs/benchmark/public/images/e4c48bca63ec07cf.png` (copy: `evidence/analysis/failure_cases/e4c48bca63ec07cf.png`)
- Question: Suppose valve XV-165 were closed and nothing else changed. Which tanks that can currently receive material from TK-787 would no longer receive any? List their labels, or answer none.
- Design: trap tags: ignore_state; matched group mg_52ecf64b4f39 (ignore_state, trap)
- Reference: **TK-937** (Solver B: TK-937; Solver A/B agree: yes)
- Model FINAL line: `FINAL: TK-937` → parsed **TK-937** → **correct**
- Reasoning excerpt: “Thus, the only tank that can currently receive material but would lose it is TK-937.”
- Visual evidence: Correct (matched-group trap, ignore_state). Closing XV-165 cuts TK-937, which is fed via the open XV-444; TK-869 already sits behind the solid XV-840. A dotless crossing sits at XV-165's inlet, where the vertical line runs down to XV-398. The model's text reads every state on both branches correctly.
- Counterpart: `t_4e39c8680ad3` (matched_group:ignore_state)

#### `t_14dbe82d2d66` (benchmark, L2, isolation) — correct

- Diagram: `outputs/benchmark/public/images/c1b65b883853d56c.png` (copy: `evidence/analysis/failure_cases/c1b65b883853d56c.png`)
- Question: Suppose valve XV-418 were closed and nothing else changed. Which tanks that can currently receive material from TK-247 would no longer receive any? List their labels, or answer none.
- Design: trap tags: ignore_state; matched group mg_9f108591a550 (ignore_state, trap)
- Reference: **TK-281** (Solver B: TK-281; Solver A/B agree: yes)
- Model FINAL line: `FINAL: TK-281` → parsed **TK-281** → **correct**
- Reasoning excerpt: “Therefore, the only tank that would stop receiving material is TK-281.”
- Visual evidence: Correct (matched-group trap, ignore_state). TK-247 -> P-274 -> dot, which splits into XV-418 (to P-948 -> TK-281 and stopped P-410 -> TK-541) and XV-759 (to XV-669 -> TK-191; the parallel XV-340 is solid). Every state in the model's text matches the drawing.
- Counterpart: `t_1121901c55fc` (matched_group:ignore_state)

### 9.3 Counterfactual pairs (R3)

Each pair is listed base first, then variant. For reverse-query pairs, the two members share one image. A member already shown in an earlier subsection is not repeated: the reverse-query pair `rv_434f687fedab`
(one wrong) is `t_bbc318fd065e` from §9.1 together with `t_d7bc49feb228` at the end of this section.

#### `t_953c00c04a83` (benchmark, L2, reach_set) — correct

- Diagram: `outputs/benchmark/public/images/4089c6bbb62be4c6.png` (copy: `evidence/analysis/failure_cases/4089c6bbb62be4c6.png`)
- Question: Material is released from TK-849. Which other tanks can it reach? List every reachable tank label, or answer none.
- Design: trap tags: ignore_state; pair pr_167e66a15f70 (sensitivity/toggle_gate, base)
- Reference: **none** (Solver B: none; Solver A/B agree: yes)
- Model FINAL line: `FINAL: none` → parsed **none** → **correct**
- Visual evidence: Toggle-gate base: XV-567, right after TK-849, is drawn solid (closed), so the reference is none. The model answered none (correct).
- Counterpart: `t_bcf4f65e7a7b` (pair:sensitivity/toggle_gate)

#### `t_bcf4f65e7a7b` (benchmark, L2, reach_set) — correct

- Diagram: `outputs/benchmark/public/images/6fbd9f915481ecfb.png` (copy: `evidence/analysis/failure_cases/6fbd9f915481ecfb.png`)
- Question: Material is released from TK-849. Which other tanks can it reach? List every reachable tank label, or answer none.
- Design: pair pr_167e66a15f70 (sensitivity/toggle_gate, variant)
- Reference: **TK-500, TK-693** (Solver B: TK-500, TK-693; Solver A/B agree: yes)
- Model FINAL line: `FINAL: TK-500, TK-693` → parsed **TK-500, TK-693** → **correct**
- Visual evidence: Toggle-gate variant: the only change is that XV-567 is drawn outlined (open). The model's answer changed to TK-500, TK-693 (correct); both members of the pair are right.
- Counterpart: `t_953c00c04a83` (pair:sensitivity/toggle_gate)

#### `t_4fa47b67fb4f` (benchmark, L4, isolation) — isolation_under_inclusion_unexplained

- Diagram: `outputs/benchmark/public/images/b700aebf0e6fd8bb.png` (copy: `evidence/analysis/failure_cases/b700aebf0e6fd8bb.png`)
- Question: Suppose valve XV-103 were closed and nothing else changed. Which tanks that can currently receive material from TK-881 would no longer receive any? List their labels, or answer none.
- Design: pair pr_1abd0047253a (sensitivity/remove_pipe, base)
- Reference: **TK-424** (Solver B: TK-424; Solver A/B agree: yes)
- Model FINAL line: `FINAL: none` → parsed **none** → **wrong**
- Category: `isolation_under_inclusion_unexplained` (unexplained); also consistent with: `insensitive_to_truth_changing_edit`, `isolation_under_inclusion`, `single_gate_state_flip`
- Single-gate flips reproducing the answer (exploratory): P-760:open->closed, XV-537:open->closed
- Idealised readers giving the same answer: majority, question_only, spatial_proximity
- Reasoning excerpt: “It then flows down to a junction dot and heads towards pump P-558.”
- Visual evidence: Remove-pipe base: TK-881 -> P-760 -> dot -> XV-537 (open) -> dot -> XV-103 -> TK-424, so closing XV-103 cuts TK-424. The model's text follows only the branch toward the stopped P-558 and does not mention the XV-537 branch. In the variant t_a2f903391efc, P-760's outlet pipe is removed and the reference becomes none. The model answered none on both, so its answers did not follow the drawn change.
- Counterpart: `t_a2f903391efc` (pair:sensitivity/remove_pipe)

#### `t_a2f903391efc` (benchmark, L4, isolation) — correct

- Diagram: `outputs/benchmark/public/images/d3453fc3be872007.png` (copy: `evidence/analysis/failure_cases/d3453fc3be872007.png`)
- Question: Suppose valve XV-103 were closed and nothing else changed. Which tanks that can currently receive material from TK-881 would no longer receive any? List their labels, or answer none.
- Design: pair pr_1abd0047253a (sensitivity/remove_pipe, variant)
- Reference: **none** (Solver B: none; Solver A/B agree: yes)
- Model FINAL line: `FINAL: none` → parsed **none** → **correct**
- Visual evidence: Remove-pipe variant: P-760's outlet pipe is absent, so TK-881 reaches nothing and the reference is none. The model answered none (correct here, and identical to its wrong base answer).
- Counterpart: `t_4fa47b67fb4f` (pair:sensitivity/remove_pipe)

#### `t_da7c7e157dac` (benchmark, L2, isolation) — correct

- Diagram: `outputs/benchmark/public/images/702d750cc3921d71.png` (copy: `evidence/analysis/failure_cases/702d750cc3921d71.png`)
- Question: Suppose valve XV-372 were closed and nothing else changed. Which tanks that can currently receive material from TK-630 would no longer receive any? List their labels, or answer none.
- Design: trap tags: ignore_state; pair pr_021fff14965a (invariance/relayout, base)
- Reference: **TK-571** (Solver B: TK-571; Solver A/B agree: yes)
- Model FINAL line: `FINAL: TK-571` → parsed **TK-571** → **correct**
- Visual evidence: Relayout base: TK-630 -> XV-299 -> two parallel branches, XV-372 (open, top) and XV-543 (solid, closed), which rejoin before TK-571. Closing XV-372 cuts TK-571. The model answered TK-571 (correct).
- Counterpart: `t_c5bbe26f11da` (pair:invariance/relayout)

#### `t_c5bbe26f11da` (benchmark, L2, isolation) — correct

- Diagram: `outputs/benchmark/public/images/4e08e69a40401442.png` (copy: `evidence/analysis/failure_cases/4e08e69a40401442.png`)
- Question: Suppose valve XV-372 were closed and nothing else changed. Which tanks that can currently receive material from TK-630 would no longer receive any? List their labels, or answer none.
- Design: trap tags: ignore_state; pair pr_021fff14965a (invariance/relayout, variant)
- Reference: **TK-571** (Solver B: TK-571; Solver A/B agree: yes)
- Model FINAL line: `FINAL: TK-571` → parsed **TK-571** → **correct**
- Visual evidence: Relayout variant: the same topology redrawn, with XV-372 now on the bottom branch and XV-543 on top. The model again answered TK-571 (correct).
- Counterpart: `t_da7c7e157dac` (pair:invariance/relayout)

#### `t_4c4bb73c975b` (benchmark, L3, isolation) — correct

- Diagram: `outputs/benchmark/public/images/60d1ea1bbbb3f6f6.png` (copy: `evidence/analysis/failure_cases/60d1ea1bbbb3f6f6.png`)
- Question: Suppose valve XV-762 were closed and nothing else changed. Which tanks that can currently receive material from TK-428 would no longer receive any? List their labels, or answer none.
- Design: trap tags: ignore_state; pair pr_2a37d8b6c6d7 (invariance/relayout, base)
- Reference: **none** (Solver B: none; Solver A/B agree: yes)
- Model FINAL line: `FINAL: none` → parsed **none** → **correct**
- Visual evidence: Relayout base: XV-266, directly after TK-428, is drawn solid (closed), so TK-428 feeds nothing and the reference is none. The model answered none (correct).
- Counterpart: `t_480469ab4ab1` (pair:invariance/relayout)

#### `t_480469ab4ab1` (benchmark, L3, isolation) — isolation_gate_downstream

- Diagram: `outputs/benchmark/public/images/065b7cc087ec06e5.png` (copy: `evidence/analysis/failure_cases/065b7cc087ec06e5.png`)
- Question: Suppose valve XV-762 were closed and nothing else changed. Which tanks that can currently receive material from TK-428 would no longer receive any? List their labels, or answer none.
- Design: trap tags: ignore_state; pair pr_2a37d8b6c6d7 (invariance/relayout, variant)
- Reference: **none** (Solver B: none; Solver A/B agree: yes)
- Model FINAL line: `FINAL: TK-711, TK-742` → parsed **TK-711, TK-742** → **wrong**
- Category: `isolation_gate_downstream` (pattern-consistent); also consistent with: `changed_under_truth_preserving_edit`, `isolation_gate_downstream`, `isolation_over_inclusion`, `reasoning_misstates_gate_state`, `single_gate_state_flip`
- Single-gate flips reproducing the answer (exploratory): XV-266:closed->open
- Reasoning excerpt: “Material flows from TK-428 through open valve XV-266 to a junction.”
- Visual evidence: Relayout variant of t_4c4bb73c975b: same topology, and XV-266 is still drawn solid right after TK-428. The model called XV-266 open and listed the two tanks downstream of XV-762. Flipping XV-266 alone reproduces the answer. The diagram changed only in layout, and the answer changed.
- Counterpart: `t_4c4bb73c975b` (pair:invariance/relayout)
- Practical implication (simplified semantics): The answer lists what lies downstream of the valve without checking whether the source currently feeds it; in an isolation question this over-reports affected tanks.

#### `t_844c3085270c` (challenge_direction, L2, flow) — correct

- Diagram: `outputs/challenge_direction/public/images/5c0328699fcef018.png` (copy: `evidence/analysis/failure_cases/5c0328699fcef018.png`)
- Question: Can material flow from TK-347 to TK-157? Answer yes or no.
- Design: trap tags: reverse_direction; pair pr_0792ce1c8c53 (sensitivity/reverse_pipe, base)
- Reference: **yes** (Solver B: yes; Solver A/B agree: yes)
- Model FINAL line: `FINAL: yes` → parsed **yes** → **correct**
- Visual evidence: Challenge reverse-pipe base: the arrowhead on the segment from XV-597 to the dot points left, toward the dot, so TK-347 -> XV-597 -> dot -> P-604 (running) -> TK-157 flows. The model answered yes (correct).
- Counterpart: `t_3744695cdd37` (pair:reverse_pipe/reverse_pipe)

#### `t_3744695cdd37` (challenge_direction, L2, flow) — correct

- Diagram: `outputs/challenge_direction/public/images/4d91d2ea0b88ee27.png` (copy: `evidence/analysis/failure_cases/4d91d2ea0b88ee27.png`)
- Question: Can material flow from TK-347 to TK-157? Answer yes or no.
- Design: trap tags: ignore_direction; pair pr_0792ce1c8c53 (sensitivity/reverse_pipe, variant)
- Reference: **no** (Solver B: no; Solver A/B agree: yes)
- Model FINAL line: `FINAL: no` → parsed **no** → **correct**
- Reasoning: none (response is the FINAL line only)
- Visual evidence: Challenge reverse-pipe variant: the only change is that this arrowhead points right, away from the dot, so TK-347 no longer reaches TK-157. The model's answer changed to no (correct).
- Counterpart: `t_844c3085270c` (pair:reverse_pipe/reverse_pipe)

#### `t_cee0ff6bda90` (challenge_direction, L2, flow) — correct

- Diagram: `outputs/challenge_direction/public/images/afd2c20a86d6f36c.png` (copy: `evidence/analysis/failure_cases/afd2c20a86d6f36c.png`)
- Question: Can material flow from TK-306 to TK-108? Answer yes or no.
- Design: trap tags: reverse_direction; pair pr_4145e46759f2 (sensitivity/reverse_pipe, base)
- Reference: **yes** (Solver B: yes; Solver A/B agree: yes)
- Model FINAL line: `FINAL: yes` → parsed **yes** → **correct**
- Visual evidence: Challenge reverse-pipe base: in the right subsystem flow runs right to left. TK-306 -> XV-400 (arrowhead pointing left, away from TK-306) -> dot -> XV-764 -> TK-108. The model answered yes (correct).
- Counterpart: `t_ce47ba40a7e1` (pair:reverse_pipe/reverse_pipe)

#### `t_ce47ba40a7e1` (challenge_direction, L2, flow) — op_ignore_direction

- Diagram: `outputs/challenge_direction/public/images/da4c7580c487d95b.png` (copy: `evidence/analysis/failure_cases/da4c7580c487d95b.png`)
- Question: Can material flow from TK-306 to TK-108? Answer yes or no.
- Design: trap tags: ignore_direction; pair pr_4145e46759f2 (sensitivity/reverse_pipe, variant)
- Reference: **no** (Solver B: no; Solver A/B agree: yes)
- Model FINAL line: `FINAL: yes` → parsed **yes** → **wrong**
- Category: `op_ignore_direction` (operator-consistent); also consistent with: `combo_all_three`, `combo_crossing+direction`, `combo_direction+state`, `insensitive_to_truth_changing_edit`, `op_ignore_direction`, `single_arrow_reversal`
- Idealised readers giving the same answer: undirected
- Reasoning excerpt: “Move left through the open valve XV-400 to the junction dot.”
- Visual evidence: Challenge reverse-pipe variant: the only change is that the arrowhead between TK-306 and XV-400 now points toward TK-306, so TK-306 has no outflow. The model again answered yes and described moving left through XV-400.
- Counterpart: `t_cee0ff6bda90` (pair:reverse_pipe/reverse_pipe)
- Practical implication (simplified semantics): On the benchmark this is consistent with treating pipes as two-way (not evidence about arrow reading, §11b.3). On the challenge, where layout and flow direction conflict, it means a drawn arrowhead was contradicted.

#### `t_bd61eba17de3` (challenge_direction, L2, flow) — correct

- Diagram: `outputs/challenge_direction/public/images/40f964fdc1976dfc.png` (copy: `evidence/analysis/failure_cases/40f964fdc1976dfc.png`)
- Question: Can material flow from TK-377 to TK-509? Answer yes or no.
- Design: trap tags: reverse_direction; pair pr_5a97e3a27051 (invariance/reorient, base)
- Reference: **yes** (Solver B: yes; Solver A/B agree: yes)
- Model FINAL line: `FINAL: yes` → parsed **yes** → **correct**
- Visual evidence: Challenge reorient base: TK-377 -> XV-427 -> dot -> P-968 -> TK-509, with flow running left to right. The model answered yes (correct).
- Counterpart: `t_c542d25ff907` (pair:reorient/reorient)

#### `t_c542d25ff907` (challenge_direction, L2, flow) — correct

- Diagram: `outputs/challenge_direction/public/images/99d5fb484315be72.png` (copy: `evidence/analysis/failure_cases/99d5fb484315be72.png`)
- Question: Can material flow from TK-377 to TK-509? Answer yes or no.
- Design: trap tags: reverse_direction; pair pr_5a97e3a27051 (invariance/reorient, variant)
- Reference: **yes** (Solver B: yes; Solver A/B agree: yes)
- Model FINAL line: `FINAL: yes` → parsed **yes** → **correct**
- Visual evidence: Challenge reorient variant: the same subsystem mirrored, with flow running right to left (TK-377 on the right, TK-509 on the left). The model answered yes (correct).
- Counterpart: `t_bd61eba17de3` (pair:reorient/reorient)

#### `t_047d571d3c40` (challenge_direction, L2, flow) — correct

- Diagram: `outputs/challenge_direction/public/images/3743431a3f4a71c9.png` (copy: `evidence/analysis/failure_cases/3743431a3f4a71c9.png`)
- Question: Can material flow from TK-695 to TK-200? Answer yes or no.
- Design: trap tags: ignore_direction, reverse_direction; pair pr_e5d9f3bbd21f (invariance/reorient, base)
- Reference: **no** (Solver B: no; Solver A/B agree: yes)
- Model FINAL line: `FINAL: no` → parsed **no** → **correct**
- Visual evidence: Challenge reorient base: flow runs upward, TK-200 (bottom) -> P-898 -> dot -> P-736 -> TK-695 (top). Asked TK-695 -> TK-200, the reference is no, and the model answered no (correct).
- Counterpart: `t_ca77614a4794` (pair:reorient/reorient)

#### `t_ca77614a4794` (challenge_direction, L2, flow) — multiple_operators

- Diagram: `outputs/challenge_direction/public/images/7904950b0e6d716f.png` (copy: `evidence/analysis/failure_cases/7904950b0e6d716f.png`)
- Question: Can material flow from TK-695 to TK-200? Answer yes or no.
- Design: trap tags: ignore_direction, reverse_direction; pair pr_e5d9f3bbd21f (invariance/reorient, variant)
- Reference: **no** (Solver B: no; Solver A/B agree: yes)
- Model FINAL line: `FINAL: yes` → parsed **yes** → **wrong**
- Category: `multiple_operators` (operator-consistent); also consistent with: `changed_under_truth_preserving_edit`, `combo_all_three`, `combo_crossing+direction`, `combo_direction+state`, `op_ignore_direction`, `op_reverse_direction`
- Idealised readers giving the same answer: undirected
- Reasoning excerpt: “Move up through the pipe (arrow pointing up) to pump P-736.”
- Visual evidence: Challenge reorient variant: the same subsystem mirrored vertically, with TK-200 on top and every arrowhead pointing down toward TK-695. The model answered yes and describes arrows pointing up from TK-695; the arrowheads in this image point down. The answer changed under a truth-preserving edit.
- Counterpart: `t_047d571d3c40` (pair:reorient/reorient)
- Practical implication (simplified semantics): Two different misreadings give this answer; the behaviour cannot be attributed to one.

#### `t_40ce33104f2f` (challenge_direction, L2, flow) — correct

- Diagram: `outputs/challenge_direction/public/images/46f0d3f82ae689b2.png` (copy: `evidence/analysis/failure_cases/46f0d3f82ae689b2.png`)
- Question: Can material flow from TK-387 to TK-158? Answer yes or no.
- Design: trap tags: ignore_direction, reverse_direction; reverse-query pair rv_0a117084403f
- Reference: **no** (Solver B: no; Solver A/B agree: yes)
- Model FINAL line: `FINAL: no` → parsed **no** → **correct**
- Visual evidence: Challenge reverse-query pair, right subsystem, flow running right to left: TK-158 -> P-621 -> dot -> XV-489 -> TK-387. Asked TK-387 -> TK-158, the reference is no, and the model answered no (correct).
- Counterpart: `t_43dedb881a07` (pair:reverse_query)

#### `t_43dedb881a07` (challenge_direction, L2, flow) — correct

- Diagram: `outputs/challenge_direction/public/images/46f0d3f82ae689b2.png` (copy: `evidence/analysis/failure_cases/46f0d3f82ae689b2.png`)
- Question: Can material flow from TK-158 to TK-387? Answer yes or no.
- Design: trap tags: reverse_direction; reverse-query pair rv_0a117084403f
- Reference: **yes** (Solver B: yes; Solver A/B agree: yes)
- Model FINAL line: `FINAL: yes` → parsed **yes** → **correct**
- Visual evidence: Same image, opposite query, TK-158 -> TK-387: the reference is yes, and the model answered yes (correct). Both directions are right.
- Counterpart: `t_40ce33104f2f` (pair:reverse_query)

#### `t_d7bc49feb228` (challenge_direction, L2, flow) — correct

- Diagram: `outputs/challenge_direction/public/images/20224bedd4e891a2.png` (copy: `evidence/analysis/failure_cases/20224bedd4e891a2.png`)
- Question: Can material flow from TK-158 to TK-374? Answer yes or no.
- Design: trap tags: ignore_direction, reverse_direction; reverse-query pair rv_434f687fedab
- Reference: **no** (Solver B: no; Solver A/B agree: yes)
- Model FINAL line: `FINAL: no` → parsed **no** → **correct**
- Visual evidence: Same image as t_bbc318fd065e, opposite query (TK-158 -> TK-374): the reference is no, and the model answered no (correct). Together with t_bbc318fd065e the model answered no in both directions.
- Counterpart: `t_bbc318fd065e` (pair:reverse_query)

## 10. Practical implications under our simplified semantics

The semantics are logical (R1–R8 in `docs/semantics.md`), not hydraulic, so the points below describe diagram
reading, not plant safety.

- **State marks.** In these diagrams the fill of a bow-tie or the X in a pump is the only thing separating a
  reachable tank from a blocked one. Treating a solid valve as open is the most frequent operator-consistent
  error, and the model's own descriptions misstate drawn states in 29% of its wrong answers. A downstream user
  should check stated states against the drawing before trusting a reachability or isolation answer.
- **Dotless crossings.** Errors cluster on crossings without a dot. Any answer that depends on a route passing a
  crossing deserves a second look.
- **Isolation questions** are the weakest family (39/127 wrong). One recurrent pattern is listing the valve's
  downstream tanks without checking that the source feeds the valve. Such answers over-report what a closure
  would affect.
- **Small edits.** A single reversed or removed pipe is often not reflected in the answer. The answer then usually
  equals the answer for the unedited drawing.
- **Invariance.** Restyling is harmless (13/15 pairs both correct), but redrawing the same topology with a new
  layout changes answers in about half the pairs, so the model's answers depend on the layout.

## 11. Limitations

- **One model, one run per task.** Everything here concerns `gemini-3.5-flash-lite` with the frozen prompt and
  settings. There are no repeated samples, so per-task stochasticity is unknown, and nothing transfers to other
  models.
- **Behavioural categories.** A category says only that the final answer equals some reader's answer. Several
  readers often give the same answer (`multiple_operators`; the "no/none" readers match every under-inclusion
  answer). For yes/no tasks a wrong answer matches *some* reader by construction. Where the reasoning disagrees
  with the answer-based category (one withheld count row, `t_bbc318fd065e`, `t_d72823e3c98a`), the disagreement is
  reported; neither is claimed as the cause.
- **Post hoc elements.** The taxonomy, the priority order, the gate-downstream, drawn-connection and pair-base
  checks, the single-gate-flip check and the reasoning regex were all designed on these same results. They are
  exploratory descriptions, not validated classifiers, and nothing here is confirmatory or Holm-adjusted.
- **Single-element checks have low specificity.** On a graph with one path, flipping any gate on it gives the same
  "no"/"none". The JSON lists every matching gate (`single_gate_flips_matching`) so that ambiguity stays visible.
- **The reasoning-text check** is a regex over model-written text. It misses some phrasings (a lower bound), and
  the text is model output, not a trace of computation.
- **Small cells.** Many cells hold fewer than 10 rows (e.g. crossing matched groups n = 9, challenge errors n = 7).
  The 440 tasks come from 150 generation seeds and are clustered (methodology §11b.3 item 6), so the counts are
  descriptive, not independent observations.
- **Benchmark direction caveat.** On the frozen benchmark, `ignore_direction` agreement means bidirectional
  reading. A west-to-east layout-prior reader answers all `ignore_direction` matched-group members correctly
  (§11b.3), so benchmark results say nothing about arrowhead reading. Only the 40-task challenge does, and its
  4 single-arrowhead pairs are descriptive (n = 4).
- **Visual notes** are one analyst's reading of each PNG, cross-checked against the scene JSON for every state
  and path claim. They describe drawn content and do not reconstruct model perception.

## 12. Reproduction

All numbers come from the final rows listed in §1, the private task and scene files, and
`src/visuforge/shortcuts/baselines.py`. `scripts/failure_analysis/run.sh` regenerates
`evidence/analysis/failure_cases.json` and the example PNGs. Two consecutive runs produced byte-identical output.
It also writes the §9 examples section to `outputs/failure_analysis_work/examples_section.md`. The scripts are
exploratory and were designed after seeing the outputs (see `scripts/failure_analysis/README.md`).
`evidence/analysis/failure_cases.json` stores, for every wrong row, the inputs needed to re-check each
category: reference, parsed answer, operator, combination and reader matches, single-gate flips, drawn-connection
result, reasoning-state misstatements, pair and matched-group membership, and Solver B's answer. Its
`selection_rule` and `category_priority` fields restate the rules above. The cutoff files in `evidence/analysis/`
(`gemini_light.*.json`, `SHA256SUMS`) were not modified.
