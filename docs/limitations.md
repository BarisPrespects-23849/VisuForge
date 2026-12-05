# Limitations

Known weaknesses of the benchmark and of the evidence so far. Written at git `4867388` (2026-12-03); the section
"Findings of the 2026-12-04 audits" was added at `efeab16` (2026-12-04). Numbers come from `outputs/benchmark`
(hashes in `docs/methodology.md` §1) and from files in `evidence/`. Findings of the separate AI-agent audits
(`docs/audit/`; same model family as the builders, not independent humans) are tracked in `docs/tracker.md`.

## Task design

- **Synthetic simplification.** The diagrams follow a logical reachability model (`docs/semantics.md`), not
  process physics: no pressure, capacity, check valves, backflow or timing. Real P&IDs have many more symbol and
  line types, notes, off-page connectors and line numbers.
- **One visual family.** One canvas size (1280×960), one font and three palettes (`default`, `blueprint`, `warm`;
  the last two appear only in restyle invariance variants: 225/8/7 of 240 scenes). Rendering is clean vector
  graphics: no scans, noise, rotation, skew, handwriting or multi-sheet drawings. Results do not transfer
  directly to real documents.
- **Rules are given to the model.** The system prompt and the in-image legend state every rule, including
  "crossings without a dot are not connected". The benchmark measures reading and applying stated rules, not
  knowledge of drawing conventions.
- **Template questions.** Six families with fixed wording (`questions.py`). Wording is not varied, so
  sensitivity to phrasing is not measured.
- **Label format.** Labels are `TK-###`, `XV-###`, `P-###`. The parser normalises Unicode dashes and case and
  keeps malformed or instrument labels so that they make an answer wrong (`evaluate/parse.py`). Some phrasings
  are still not understood (see Evaluation below).

## Dataset composition

- **Flow trap status equals the answer.** Misreading operators only add connectivity, so every flow trap has the
  true answer `no`. In the benchmark all 68 flow traps are `no` and all 56 untagged flow questions are `yes`. An
  unmatched flow trap-vs-control contrast is therefore exactly a no-vs-yes contrast. The confirmatory test uses
  matched groups whose flow members are all `no`/`no` (`docs/methodology.md` §9). Flow answers overall are
  68 `no` / 56 `yes`, so always answering `no` scores 0.548.
- **Few matched groups.** 37 groups (ignore_state 17, ignore_direction 11, crossing_as_junction 9). The pooled
  test needs an error gap of about 21–35 points to reach 80% power (`docs/methodology.md` H3). Per-operator tests
  are underpowered and exploratory. Groups concentrate at L5 (L1 4, L2 5, L3 8, L4 8, L5 12).
- **Matched groups differ in more than the operator.** The trap always carries exactly one more tag. Gate position
  and answer emptiness can also differ between members (reach_set: trap empty in 3/9 groups, control in 5/9).
  The audit (§5) found that in isolation groups the trap's gate tends to sit nearer the source. The selector
  prefers similar gate distance but does not require it.
- **Unbalanced unmatched trap/control counts.** By family (trap / untagged): reach_set 111/23, isolation 77/54,
  flow 68/56. Tag totals: ignore_state 228, ignore_direction 62, crossing_as_junction 28, disconnected 3,
  proximity 0. This is why the unmatched contrast is exploratory only.
- **Bottleneck is tiny.** 7 tasks (L2 1, L4 1, L5 5), no trap tags. Questions require a decoy open valve, but the
  family is still mostly recognition of an open valve on the path (audit §6). Exploratory only.
- **route_gates has no trap tags.** A misreading makes its premise false instead of producing a specific wrong
  answer (ADR-008).
- **Pair coverage.** Sensitivity pairs: flow 23, reach_set 20, isolation 17. Invariance pairs: isolation 15,
  reach_set 11, flow 4. No count, route_gates or bottleneck pairs.
- **Level composition.** L1 has 56 tasks and no pair scenes (pairs come from L2–L5). Family mix and answer
  distributions differ by level, so H2 is family-standardised. Not every L4/L5 scene has a cycle (42/52 and 23/32),
  because a cycle is added only when the graph permits.
- **Generation selection at L4–L5 (audit F7, open).** Rejection during generation rises with level: the audit
  measured 15/40 rejected seeds at L4 and 25/40 at L5. The benchmark manifest records 55 main-scene `GenerationError`
  rejections: `layout failed after 25 tries` 36 and `too many components` 19 (graphs of 19–32 components), plus 4
  `render_validation` rejections. Accepted
  high-level scenes are a filtered subset, skewed towards smaller or more routable graphs, which may compress
  difficulty differences between L4 and L5. Acceptance rates per level are not yet reported in `run_stats.json`.

## Validation

- **Shared semantics and shared structural input (audit F3, open).** Solver A and the Rust verifier read the
  scene JSON. Solver B reads the SVG and binds labels to symbols by SVG group membership. None of the three reads
  the PNG, which is checked only by pixel probes at positions taken from the SVG. A drawing that is structurally
  correct but visually ambiguous makes all three agree. The new geometry rules reject the two known motifs:
  collinear near-misses (gap ≤ 40 px) and pipes passing within 12 px of an unrelated junction dot. Other
  perceptual ambiguities, such as a label placed nearer a foreign symbol, are not checked.
- **Reconstructor assumes our SVG grammar.** `reconstruct.py` recognises symbols by group structure and fill.
  It is independent of the generator's code, not of the drawing conventions.
- **Pixel probes are heuristics.** They sample fixed offsets around SVG-derived locations. They do not read label
  text, and a defect between probe points could pass.
- **Thresholds below observed minima (audit F6, partly open).** Label-to-pipe clearance is validated at < 2 px,
  against an observed minimum of 19 px. Arrowhead-to-crossing clearance checks only the arrow tip (tail clearance
  was added in `9bcac2a`).
- **Counterfactual localisation is bounding-box based (audit F4, open).** A sensitivity pair is accepted when the
  bounding box of changed pixels lies inside the mutated element's expected region. For `remove_pipe` the
  element's own pixels cover a median 14% of that region, so an unintended change inside the box would pass. The
  audit's mask-based re-check found all 60 sensitivity pairs clean at the time, but the shipped check is still
  the bbox test, and `validate` does not re-check localisation from files.
- **Label size check is approximate.** Text width is estimated at 0.64 × font size per character.
- **Code mutation testing covers only the solvers** (95.0%, 19 survivors judged equivalent;
  `evidence/mutation_testing_solvers.md`, run at `cc8b5da`, before the audit-driven changes). Validators,
  reconstructor, generator and evaluation code were not mutation-tested.
- **Human audit not performed.** No reviewer has received a packet and no human answers have been collected.
  The current packet is v2 (`evidence/human_audit_packet_v2.zip`, drawn 2026-12-04, seed 20261204; 40 test-split
  tasks, 8 per level, on 40 distinct scenes). It excludes the 23 benchmark scenes whose image, ids or question text
  appear in published material (`examples/`, `docs/figures/`, docs, evidence logs), the scene the dashboard shows as
  its trap specimen on a benchmark build, and their counterfactual partners
  (`evidence/human_audit_v2_exclusions.txt`; `docs/human-audit.md`). Packet v1 (`evidence/human_audit_packet/`) is
  superseded and was never sent: its items A03, A09 and A29 are images in `examples/` whose references are
  published. Both answer keys are kept in `evidence/AUDITOR_DO_NOT_OPEN/` in the private development repository and
  are excluded from the public snapshot (`docs/publication.md`). Two exposures remain that sampling cannot remove:
  all 40 v2 images are byte-identical to images the public code regenerates, and
  `evidence/shortcut_baselines_benchmark.json` lists the reference of every benchmark task by task id (linking an
  id to an image needs the regenerated dataset). A blind audit therefore needs reviewers who receive only the zip
  and do not consult the repository or run the code until they have returned the sheet; the packet's instructions
  say so, and running the audit before publication is recommended.

## Evaluation

- **No real model results yet.** Every results section is a placeholder.
- **Parser limits that remain.** Measured at `4867388`, these are scored `invalid` (counted wrong under strict
  accuracy): number words (`three`), the answer on the line after `Final answer:`, `FINAL - yes`, `TK 123` with a
  space, and a single label followed by a parenthetical naming another label (`XV-123 (the valve after P-456)`).
  A negated label in a list (`TK-1, TK-2 (not TK-3)`) is kept as a third label and scored wrong. The other
  mis-normalisations from audit §7 (hedged `none (…)`, `No other tanks`, leading `Yes,`/`No,`, unit words, route
  endpoints, echoed `<answer>` templates, Unicode dashes and colons, malformed or instrument labels) are fixed and
  pinned by 19 regression cases in `tests/unit/test_eval_parse_hardening.py`.
- **Text-only baseline semantics.** `text_only` sends the rules and the question without the image and asks for a
  guess. It measures answer priors and wording cues, not a model with a broken image encoder.
- **Provider image handling.** The 1280×960 PNG is sent unchanged. Providers may resize server-side, and small
  cues (dots, fills, arrowheads) could degrade differently per provider. Input token counts are recorded as a proxy.
- **Thinking budgets differ by provider.** Thinking tokens count against the output budget on some APIs.
  Truncation now has its own status, and the pilot gate requires zero truncated rows before freezing
  (`docs/methodology.md` §5). Reasoning regimes still differ across providers and are reported next to each model.
- **Sample sizes.** Wilson half-width at accuracy 0.5: about ±0.04 for all 498 tasks, ±0.10 for n = 100, ±0.15
  for the 37 matched groups and ±0.30 for bottleneck (n = 7).
- **Clustered items.** A main scene carries 4–8 tasks, and the two members of a pair share a graph. The bootstrap
  resamples whole scenes or pairs. Per-cell Wilson intervals assume independence and are optimistic.
- **Hallucination metric.** Labels that are drawn in the scene, instrument tags included, count as present. A
  wrong-type label (a valve named in a tank list) makes the answer wrong but is not counted as a hallucination.
- **Misreading attribution is correlational.** A wrong answer equal to a misreading operator's answer is
  consistent with that misreading but does not prove it.
- **Single run per model.** Run-to-run variance is not measured. Temperature 0 is not deterministic on the APIs.
- **Free-tier data use.** Free-tier Gemini prompts may be used for training, so the benchmark could be
  contaminated for later evaluations (`docs/disclosure.md`).

## Limitations of the model results (2026-12-05)

Numbers: `docs/methodology.md` §13; independent recomputation `docs/audit/statistical-audit-2026-12-05.md`.

- **Single model.** Only `gemini-3.5-flash-lite` was fully evaluated (604 + 40 rows, all terminal `ok`). The
  findings are behavioural statements about that model on this benchmark, not about multimodal models in general.
  `gemini-4-hydrogen` is deferred to the finalist stage (pilot only; `docs/future-evaluation.md`).
- **H3 and H4 are marginal.** Both are supported with Holm p = 0.0498; one flipped H3 discordant pair gives raw
  p 0.065, and one changed H4 pair lifts their common Holm p above 0.05. Treat them as supported at the margin and
  fragile.
- **H4 is not informative beyond item accuracy.** 63% of simulated replicates with no pair-specific behaviour reach
  the observed Δ4 at the observed member accuracy.
- **S1 is consistent with a one-arrow-per-subsystem reading.** 29/36 is above chance and above all gated readers,
  but a reader that checks one arrowhead per subsystem scores 32/36 and a per-scene best-orientation oracle 28/36;
  per-arrowhead evidence is 4 `reverse_pipe` pairs (1/4 both correct).
- **The failure taxonomy is exploratory and post hoc** (`docs/failure-analysis.md`). Its categories are behavioural
  ("consistent with" an idealised misreading), not causal, and were written after the cutoff analysis.
- **About 45% of errors are unexplained** (47 of 105 benchmark image errors) by any category in that taxonomy; do not read the explained share as a
  complete account of the model's failures.
- **Raster check residual.** 4,911 of 4,912 injected PNG-only faults detected over the benchmark, dev and challenge sets (`evidence/raster_integrity.md`).
- **Human audit not performed.** Packet v2 is prepared; no human has audited any item.

## Findings of the 2026-12-04 audits

Sources: the adversarial judge audit `docs/audit/judge-audit-2026-12-04.md` (IDs C, M, m) and the engineering
reliability audit `docs/audit/reliability-2026-12-04.md` (IDs R). Only confirmed findings are listed, plus two
suspected ones marked as such. Every number is quoted from the cited file. No finding below was derived from model
outputs.

Status terms: **disclosed** (stated here and in the results; no analysis change), **mitigated by §11b.3** (a dated
methodology amendment, written before any result was examined, changes how the result is read or adds a
supplementary/exploratory analysis; nothing frozen changes), **fixed** (the defect is gone in the repository),
**deferred** (the fix touches frozen code or data and is postponed until after the 2026-12-05 cutoff), **open**
(not fixed, not frozen).

### Benchmark validity

| ID | Finding | Status |
|---|---|---|
| C1 | **Left-to-right layout prior.** 3,392 of 3,475 pipes (97.6%) run west to east; in 234 of 240 scenes every source tank is in the leftmost column. An arrow-blind reader that assumes west-to-east flow scores 421/439 graph tasks and 22/22 members of the 11 `ignore_direction` matched groups (b = c = 0); on the 62 `ignore_direction`-tagged tasks it scores 44/62, the same as always answering "no"/"none" (`evidence/shortcut_baselines_benchmark.md`, methodology §11b.3 items 1 and 9). The 11 groups therefore test bidirectional reading, not arrow reading, and RQ2 is not answered by the frozen benchmark. | **narrowed + challenge**: mitigated by §11b.3 (narrowed reading; supplementary H3 on the other 26 groups; exploratory shortcut baselines), and addressed by the Directional Shortcut Challenge. Frozen benchmark unchanged. Arrow reading is addressed only by the supplementary Directional Shortcut Challenge (`docs/challenge-direction.md`, methodology §14), whose results are in `docs/methodology.md` §13.3 (S1 29/36, above gated readers, not above orientation oracles) |
| M1 | **H4 is largely implied by item accuracy.** A simulated model with no pair-specific behaviour gets H4 "supported" with probability 0.51–0.83 at 70% item accuracy and 0.98–1.00 at 80% (audit table). A supported H4 does not show that answers track the edited element. | **confirmed by the results** (2026-12-05): mitigated by §11b.3 item 7 in advance, and at the observed accuracy (q = 0.762) 63% of simulated no-pair-specific replicates reach the observed Δ4 = 0.267 (`docs/methodology.md` §13.2). H4 is supported but not informative beyond per-item accuracy |
| M2 | **Legend scope in count questions.** Every image's legend draws one tank, open and closed valve, running and stopped pump and junction dot; the question asks how many are "in the diagram". `stopped_pumps` has reference 0 in 8 of 9 tasks. The legend-inclusive reader (reference + 1) scores 0/59 under the frozen references. | **mitigated by §11b.3** item 4 (exploratory count of wrong answers equal to reference + 1; frozen scoring unchanged). Wording fixed only in the challenge set ("above the legend") |
| M4 | **Effective sample.** The 240 test scenes come from 150 generation seeds: 60 main scenes, which carry the non-pair tasks, and 90 counterfactual pairs. All 12 level-1 main scenes share one topology; L1 tank and junction count references are constant (3 and 1). | **mitigated by §11b.3** items 6 and 9 (plant-cluster bootstrap, exploratory; prose reports tasks on seeds, not independent observations). Diversifying L1 needs a new split: not done |
| M5 | **H2 bands differ in answer polarity.** "No"/empty answers make up 48/139 (34.5%) of non-count rows in the low band and 71/158 (44.9%) in the high band; matched-group rows 18 vs 40. A response bias towards "no"/"none" shrinks D2; the opposite bias inflates it. | **disclosed** (§11b.3 item 7). Partly already in methodology §3 "Known confounds" |
| M3 | **PNG-only faults pass every validator.** A reversed arrowhead, an omitted pipe and swapped tank labels injected into the raster only all return no issue from `check_png`. The pixel probes cover junction dots, valve fill, pump glyphs, label contrast and crossings. "Verified" means verified against the SVG and scene; the PNG rests on the rasteriser drawing the display list faithfully. | **disclosed** (§11b.3 item 7); **mitigated** (2026-12-05) by the separate command `visuforge raster-check`. It re-renders each SVG with resvg, an independent renderer, and compares it to the PNG (ink masks plus an OCR-free label test). Benchmark: 240/240 images clean and 3,739/3,739 injected PNG-only faults detected (`evidence/raster_integrity_benchmark.json`). `validate` and the frozen datasets are unchanged; limits are in `docs/validation.md`. Related to audit F3 above. A residual remains: 4,911/4,912 injected raster faults detected across the three datasets (`evidence/raster_integrity.md`), so M3 is mitigated, not eliminated |
| m2 | **`crossing_as_junction` operator is not faithful for pipes crossed more than once.** 61/240 scenes contain such a pipe. A faithful re-implementation finds 1 task (`t_d36a66e7f2b8`, reach_set, L5) whose stored misread answer is wrong; no trap tag and no matched group changes. Trap tags and matched groups are re-checked only by the code that produced them. | **deferred** (solver semantics; affects only exploratory misreading attribution for that task) |
| m3 | **PNG metadata check misses chunks after IDAT and private chunks.** The shipped PNGs contain only IHDR/IDAT/IEND, so this is a validator gap, not a leak. | **open** |
| m4 | **The public file carries cross-item structure.** 174/180 pair rows can be paired from `public/` alone; images with three flow questions have 15 `no` / 3 `yes`; the published config and seed regenerate the private references. No effect on per-item API evaluation; relevant to leaderboard use. | **disclosed** |
| m5 | **Realism (suspected).** Rule R2 treats a stopped pump as blocking flow, which a real isolation plan would not rely on; there are no check valves; topology is a tree grown from one or two sources. The application framing is "rule-following on P&ID-style schematics", not isolation planning (`docs/problem.md`). | **disclosed**; semantics unchanged |
| m6 | **Docs disagreed with each other** (human-audit packet 9/40 vs 40/40 ids; tracker said H2/H4 not implemented). | **fixed** in this file, in `docs/tracker.md` and in `docs/validation.md` (40 of 40 ids current) |
| m7 | **Served model version not compared across multi-day runs (suspected).** `model_reported` is stored but not checked when runs are merged. | **open**: report the distinct `model_reported` values per unit at the cutoff |
| m8 | **Self-crossing routing detours at L1–L2.** 57/472 crossings join two pipes from the same source node; the crossing-as-junction misreading cannot change any answer there. | **disclosed** |
| M6 | **Chronology of §11b.1–11b.2 (suspected).** These amendments were written after the first `gemini-3.5-flash-lite` sessions had started and their status counts (including server errors) were known; no answer or score had been examined. | **disclosed** (§11b.3 item 8: steps 1–2 now have no non-terminal rows, so the §11b.2 rule does not apply to them) |
| M7 | **No related-work positioning.** | **fixed**: `docs/related-work.md` |

### Parser edge cases (frozen `evaluate/parse.py`, audit m1)

Confirmed mis-scorings: `FINAL: N/A` and `FINAL: n/a (no diagram)` parse as `no` (in `text_only` this scores N/A
as correct on every `no` reference, which biases the text-only baseline upwards and makes H1 conservative);
`FINAL: None except TK-123` and `FINAL: No tanks other than TK-123` parse as `[]`; `FINAL: No route; XV-101 is
closed` (route_gates) parses as `['XV-101']`; `FINAL: 3-4` parses as `3`. **Deferred:** the parser is frozen. After
the cutoff the stored raw text is searched for these patterns and an exploratory re-parse is reported next to the
frozen score (methodology §5 step 4).

### Evaluation infrastructure (reliability audit)

| ID | Finding | Status |
|---|---|---|
| R1 | No run-directory lock: two processes on one run dir duplicate every request and lose a session record. | **fixed post-cutoff** (merged after the IDENTICAL comparison, ADR-011); the experiment itself was run with the frozen code (tag `frozen-eval-2026-12-03`) |
| R2 | Cache and manifest writes are not atomic; a torn cache file makes every later resume crash. | **fixed post-cutoff** (ADR-011) |
| R3 | A torn last line in `responses.jsonl` crashes resume and scoring (not seen in 6 kill experiments). | **fixed post-cutoff** (ADR-011) |
| R4 | The runner's "done" set (any terminal row) and scoring (last row) can disagree; reachable only via R1. | **fixed post-cutoff** (ADR-011) |
| R5 | `docker run … visuforge test` failed 2 tests that read `evidence/`, which `.dockerignore` excludes. | **fixed** in `f548378` (skip when `evidence/` is absent) |
| R8 | `scripts/run_plan.sh` calls `score_run` to count statuses, which writes `scored.jsonl` (with `correct` and `reference`) into test run directories before the cutoff. The tracker records that these files have not been opened. | **disclosed**; blinding relies on not opening them |
| R9 | Client-side timeouts and transport errors are retried up to 4 times, and each may count against the daily quota; the 5xx rule does not cover them. | **disclosed**; deferred (no timeouts observed in pilots) |
| R13 | The cache key holds `PROMPT_VERSION` but not the prompt hash or question text. No live risk while `prompt.py` is frozen and dev/test ids do not overlap. | **deferred** |

### Directional Shortcut Challenge (supplementary set)

From `docs/challenge-direction.md`: 40 tasks on 20 images from 12 seeds, so accuracy intervals at n = 36 are wide
(about ±0.16); the shortcut gate is in-sample for this one realisation; a reader that reads one arrowhead per
subsystem and assumes the rest scores 32/36 (0.89) and is separated from full arrow reading only by the four
reversed-arrow variants; mirrored and rotated layouts are less conventional, so a drop in accuracy may reflect
unfamiliar layout as well as arrow neglect (the `reorient` pairs measure this); pump triangles point along flow;
the legend is unchanged (only the count wording is scoped). Results on it are supplementary, never pooled with
H1–H4. Result: 29/36 direction-sensitive tasks correct, above chance and above every gated reader, but not above the two non-gated orientation oracles (32/36, 28/36); the result is consistent with a one-arrow-per-subsystem reading and does not establish arrowhead reading in general (`docs/methodology.md` §13.3).
