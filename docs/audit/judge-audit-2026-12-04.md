# Judge audit (skeptical, adversarial), 2026-12-04

Auditor: independent agent acting as a hackathon judge. Read-only on the repository, except for this file and the
scratch directory `outputs/_audit_ws2/`. I did not open `outputs/runs/test/**`, `outputs/analysis/**`,
`evidence/AUDITOR_DO_NOT_OPEN` or `.env`. I made no model API calls and no commits.

Every finding is marked **CONFIRMED** (I reproduced it with a command or script) or **SUSPECTED** (reasoned
only). **ESCALATE** means the fix touches a frozen component: the dataset, prompts, solver semantics or
scoring/analysis code whose hashes are pinned in methodology §12. Audit scripts are in
`outputs/_audit_ws2/scripts/`. Run each one with `uv run python outputs/_audit_ws2/scripts/<name> outputs/benchmark`
(`a5_png_faults.py` takes a scene JSON path instead).

## What I verified and found sound

| Check | Result |
|---|---|
| `uv run pytest -q` | 202 passed (128 s) |
| Regenerate `configs/benchmark.toml` into `outputs/_audit_ws2/bench`, then `visuforge validate` | all four manifest hashes identical to `outputs/benchmark`; validate exit 0 |
| Rust verifier `target/release/visuforge-verify outputs/benchmark` | 498/498 agree |
| Frozen-file SHA-256 (hypotheses, parse, prompt, runner, scoring, subsets, metrics) vs methodology §12.1 | all 7 match HEAD |
| My own re-derivation of `ignore_direction` / `ignore_state` misread answers (plain BFS on scene JSON; `a8_ops.py`) | 389/389 agree with stored answers and tags |
| H2 band sizes under Tier A+B (`a6_h2comp.py`) | 153 / 172, as pre-registered |
| Shipped PNG chunks (`a4_pngchunks.py`) | only IHDR/IDAT/IEND in all 240 images |
| Dev/test overlap | 0 shared images |
| Pump triangle vs flow direction | every pump inlet enters from the west (440/440), so the triangle never contradicts the arrow |
| Prior audit F1 (collinear near-miss), F2 (crossing near a dot), F5 (malformed specs) | fixed in code (`geometry.py` 4b/4c, `reconstruct.py` shared-endpoint exemption, `QuestionSpec` validator) |
| Prior audit F3, F4, F6, F7 | still open, as `docs/tracker.md` says (F4 is still a bbox test; label-to-pipe clearance is still `< 2` px at `geometry.py:97`) |

---

## Critical

### C1. Arrowheads are almost never needed: the layout runs left to right, so a model that ignores arrows passes nearly everything, including every `ignore_direction` matched group. CONFIRMED. ESCALATE (dataset/generator)

**Evidence** (`a7_layoutprior.py`, plus a one-off count over the scene JSON):
- 3,392 of 3,475 pipes (97.6%) run west to east. In 234 of 240 scenes every source tank is in the leftmost column.
- I defined a reader that ignores every arrowhead, assumes each pipe flows from its western end to its eastern end
  (vertical-only pipes both ways), and reads valves, pumps and crossings correctly. Its accuracy:
  - 327/327 flow, reach_set and isolation tasks without an `ignore_direction` tag;
  - 44/62 tasks tagged `ignore_direction`;
  - **22/22 members of the 11 `ignore_direction` matched groups, both trap and control.** Those groups produce no
    discordant pair for such a reader;
  - 18/36 `reverse_pipe` pair members (exactly one per pair). These are the only items where the arrow contradicts
    the layout.
- A cheap no-tracing heuristic for flow ("yes iff dst is right of src and no closed gate lies in their bounding
  box") scores 87/124 = 0.70, against 0.55 for always answering `no` (`a2_stats.py`).

**Impact.** RQ2 ("Does it follow arrows rather than lines?") and the `ignore_direction` part of H3 cannot tell
arrow reading apart from a left-to-right layout prior. That prior is the default convention in real process
diagrams, and VLMs very likely hold it. A null or positive H3 result on these 11 groups says little about arrow
perception. 11 of the 37 confirmatory groups are uninformative about the stated construct, and H3 is already
underpowered (detectable gap 0.21–0.35).

**Remedy.** For the frozen benchmark, state in the results that `ignore_direction` groups test
"bidirectional reading" and not "arrow reading", and report the layout-prior reader as a baseline (exploratory).
For a future split, randomise layout orientation (mirror or rotate a share of scenes), add more westward/recycle
pipes, and add a `layout_prior` misreading operator so traps can be built against it.

---

## Major

### M1. H4 is still mostly a restatement of per-item accuracy. CONFIRMED by simulation. ESCALATE (frozen hypotheses.py; reporting can be fixed without touching it)

**Evidence** (`a3_h4sim.py`, which uses the frozen `fisher_exact_two_sided` and the pair composition from methodology §3):
I simulated a model with **no pair-specific behaviour**: each image is answered independently and correctly with
probability p. For yes/no pairs this alone gives I_inv = p² + (1 − p)² and I_sens = 2p(1 − p), so Δ4 > 0 for every
p ≠ 0.5. Results:

| p | mean Δ4 | P(H4 "supported" at α/3) |
|---|---|---|
| 0.6 | 0.11–0.20 | 0.08–0.31 |
| 0.7 | 0.26–0.34 | 0.51–0.83 |
| 0.8 | 0.47–0.53 | 0.98–1.00 |

(q = probability that a wrong set answer equals the partner's reference; range shown is q = 0.3 to q = 0.)

**Impact.** A "supported" H4 does not show that answers *track the edited element*. Any model above about 70%
accuracy passes it. The v1 to v2 change (audit §8) removed the tautology in form, not in substance.

**Remedy.** Keep the frozen verdict. Next to it, report the null expectation of Δ4 implied by the model's own
member accuracies (independence model, computed per family), and the excess over that null as the substantive
quantity (exploratory, labelled post-hoc). For future versions, condition on base-member correctness, i.e.
P(variant correct | base correct) on sensitivity vs invariance pairs.

### M2. Count questions are ambiguous because the legend draws one exemplar of every counted object, and `stopped_pumps` is 0 in 8/9 items. CONFIRMED. ESCALATE (dataset/question wording)

**Evidence.** `render/primitives.py::legend` draws one tank, one open valve, one closed valve, one running pump,
one stopped pump and one junction dot in every image. The template (`questions.py:88`) asks "How many … in the
diagram?". In the 9 `stopped_pumps` count tasks the reference is 0 in 8 (`a2_stats.py`, and a direct count over
`private/tasks.jsonl`). In those images the only stopped-pump symbol is the legend's (for example
`public/images/839d31e59761f51a.png`, which I inspected). No count task has an `accepted` alternative.

**Impact.** RQ1 (count) accuracy mixes recognition errors with the legend-scope reading, and that bias is +1
in one direction. With 59 count tasks and constant references at L1 (tanks = 3, junctions = 1, see M4), the count
family is a weak measure of recognition.

**Remedy.** Exploratory analysis now: report the share of wrong count answers that equal reference + 1. Future
version: say "in the diagram above the legend", or move the legend outside the image (the system prompt already
gives the rules).

### M3. The PNG, the artifact models actually see, is never checked for direction, pipes or labels. The 21/21 fault matrix only injects PNG faults where probes exist. CONFIRMED (adds a concrete reproduction to the open F3)

**Evidence** (`a5_png_faults.py outputs/benchmark/private/scenes/sc_07931fe03aa5.json`). Three faults injected into
the raster only, leaving the SVG unchanged:
(a) one arrowhead reversed, (b) one pipe and its arrow omitted, (c) two tank labels swapped. `check_png` returns
`[]` for all three. Each changes the answer a viewer would give. `validate/pixels.py` probes only junction
dots, valve fill, pump glyphs, label *contrast* and crossings. The fault matrix's PNG-only faults
(`valve_painted_png_only`, `junction_dot_erased_png`) are exactly the probed features.

**Impact.** "Independently verified answers" holds for the SVG. For the PNG it rests on the untested assumption
that the Pillow backend draws the display list faithfully. Solver A, Solver B and Rust all agree upstream of the
rasteriser. A rasteriser regression (polygon orientation, a dropped primitive, font fallback) would pass every
gate. The README and technical report ("Python (two solvers with different inputs) and Rust verify every
reference answer independently") overstate the independence: Rust and Solver A read the same scene JSON.

**Remedy.** Add PNG probes for arrowhead orientation (sample the triangle's base vs tip), for pipe presence (sample
along each SVG segment), and OCR or template-match the labels. Add the three faults above to `validate/faults.py`.
Not frozen.

### M4. The effective sample is much smaller than "498 tasks on 240 scenes", and level 1 is a single graph template. CONFIRMED

**Evidence.** `configs/benchmark.toml`: 12 main scenes per level, so 60 independently generated plants. The other
180 scenes are the two members of 90 counterfactual pairs, which share a graph (relayout and restyle) or differ by
one element. A Weisfeiler–Lehman hash over typed graphs of non-mutated scenes gives **one distinct topology for
all 12 L1 scenes** (tank → valve → junction → two valve → tank branches; 6 components each). L1 count references
are constant (tanks = 3, junctions = 1). The 37 matched groups come from those 60 main scenes. The `levels`
subset draws 30 singles per level from 11–12 scenes.

**Impact.** Generalisation claims per level rest on 12 plants. L1 measures one template under different valve
states and layouts. Per-level Wilson intervals that treat 56 L1 tasks as independent are far too narrow (the
docs acknowledge this for Wilson in general, but the headline counts do not).

**Remedy.** Report "60 independent plants + 90 pairs" as the unit count next to "498 tasks". Report per-level
results with scene-clustered intervals only. For a future split, increase scenes per level and diversify L1.

### M5. H2 is confounded by answer polarity and by design rows, which family standardisation does not remove. CONFIRMED (partly disclosed in methodology §3 "Known confounds")

**Evidence** (`a6_h2comp.py`, Tier A+B rows):

| Band | rows | matched-group rows | answers that are `no` or empty (non-count) | trap-tagged (non-count) |
|---|---|---|---|---|
| low (L1–2) | 153 | 18 | 48/139 = 34.5% | 87/139 |
| high (L4–5) | 172 | 40 | 71/158 = 44.9% | 92/158 |

Within families the polarity moves sharply by level. For example, isolation is empty in 4/15 tasks at L1 but
32/49 at L3, and reach_set is empty in 4/12 at L1 vs 15/30 at L4 (`a2_stats.py`).

**Impact.** A model biased towards "no / none" (under-connecting) gains in the high band, which shrinks D2. An
over-connecting model is penalised there, which inflates D2. A significant or null H2 therefore partly reflects
response bias, not structural difficulty.

**Remedy.** Exploratory: compute D2 additionally stratified by family × answer polarity (empty/non-empty, yes/no)
and report both. The frozen D2 stays confirmatory.

### M6. A verdict-relevant analysis rule was added after test collection had started, with the H3 unit's failure counts known. SUSPECTED (procedure; no results examined by me). ESCALATE (scoring/analysis rule)

**Evidence.** Methodology §11b.2 (2026-12-03T17:54Z) was written after step 1 of `gemini-3.5-flash-lite` had
returned 61 `ok` and 13 `api_error` rows out of 74 (§11b). It fixes that a unit which meets the minimum-sample
rule while still holding non-terminal rows "is reported as confirmatory". The frozen H3 rule tolerates up to 4
groups without both members terminal (≥ 33/37), and those rows score as wrong. Exact McNemar: 2–0 gives p = 0.5,
6–0 gives p = 0.031, 7–0 gives p = 0.016. Four infrastructure failures on traps whose controls are correct are
enough to change the verdict at α = 0.05.

**Impact.** Under a true null, failures hit traps and controls equally in expectation, so type-I error is not
inflated on average. But 503s and timeouts may correlate with item difficulty (long thinking on trap items), and
the rule was chosen knowing the failure count. Judges will read this as a researcher degree of freedom.

**Remedy.** Report the frozen verdict, plus two bounds: (i) every infrastructure failure scored against H3 (as
`c`), and (ii) terminal rows only. State explicitly whether the verdict is robust to them.

### M7. The docs contain no related-work or novelty positioning. CONFIRMED (absence); comparisons below from auditor knowledge, citations not checked in this session

**Evidence.** `grep -riE "AI2D|ChartQA|FigureQA|VisionGraph|FlowVQA|related work|prior work" docs README.md` finds
nothing relevant.

**Impact on the novelty judgement.** The core skill, directed reachability on rendered graphs with crossing vs
junction, overlaps with existing work:
- VisionGraph (rendered-graph connectivity and shortest path);
- "Vision language models are blind" (line intersections, path following in subway maps);
- FlowVQA (flowchart QA);
- synthetic P&ID digitisation datasets (e.g. Digitize-PID, PID2Graph);
- programmatic-answer benchmarks such as CLEVR and contrast-set / counterfactual evaluation.

What is new here is the verification and design machinery: an SVG-reading second solver, misreading-operator
traps with within-image matched controls, localised counterfactual pairs, and a hash-frozen pre-registration. The
docs never say so, so a judge has to infer it.

**Remedy.** Add a half-page related-work table to `docs/technical-report.md` that names the delta to each of
these. Not frozen.

---

## Minor

### m1. The frozen parser mis-scores some plausible replies. CONFIRMED. ESCALATE (frozen `parse.py`)

`uv run python -c "from visuforge.evaluate.parse import parse_response as p; ..."`:
- `FINAL: N/A` and `FINAL: n/a (no diagram)` → **`no` (ok)**. `^(…|n)\b` matches "n" before "/". In `text_only`,
  where the model is told to guess, this scores N/A as correct on every `no` reference (68/124 flow). That biases
  the text-only baseline upwards, so H1 becomes conservative.
- `FINAL: None except TK-123` and `FINAL: No tanks other than TK-123` → `[]`, the opposite of the meaning.
- `FINAL: No route; XV-101 is closed` (route) → `['XV-101']`. `FINAL: 3-4` → `3`.

Remedy: after the cutoff, grep the stored `raw_text` for these patterns and report counts plus an exploratory
re-parse (§5 step 4 already allows this).

### m2. Trap tags and matched groups are checked only by the code that produced them, and `crossing_as_junction` is not faithful for pipes crossed more than once. CONFIRMED. ESCALATE (solver semantics)

`validate/dataset.py:212–248` re-derives matched groups with `primary.solve(..., misreading=op)`, the same
function that tagged them. Neither Rust nor Solver B re-derives misread answers (`docs/rust-verifier.md`
admits this). The operator (`primary.py:31–34`) adds u→y and x→v per crossing. A faithful "crossing read as a
dot" splits each pipe at its crossings, which allows chains along a pipe that is crossed several times. 61/240
scenes contain such a pipe (L2 5, L3 20, L4 19, L5 17). My faithful re-implementation (`a1_operator.py`) finds 1
task (`t_d36a66e7f2b8`, reach_set, L5, pair member) whose stored `crossing_as_junction` misread answer is wrong.
No trap tag and no matched group changes. My independent re-derivation of the other two operators agrees 389/389.

Impact: small on this split. Misreading attribution (§8) for that task is wrong. Remedy: make the operator split
pipes at crossings, and add an independent operator check to `validate` or to Rust.

### m3. The PNG metadata leak check misses chunks after IDAT and private chunks. CONFIRMED

`a4_pngchunks.py`: a `tEXt` chunk with answer text placed after IDAT, and a private `vfAn` chunk, both pass
`check_png` with no issue. `load_png` copies `img.info` before the pixel data is loaded, and Pillow ignores
unknown chunks. The pixel-hash id does not change either, so the `leakage` and `image_checksum` checks also pass. The shipped
PNGs are clean (IHDR/IDAT/IEND only), so this is a validator gap, not a leak. Remedy: whitelist the raw chunk types
by walking the PNG byte stream.

### m4. The public split carries cross-item structure that leaks answers to anyone scoring a whole file (not to a model queried per item). CONFIRMED

(`a2_stats.py`)
- 174/180 pair rows can be paired from the public file alone, because they share question text across exactly two
  images. Sensitivity pairs have different answers and invariance pairs the same answer, and restyle pairs show
  a non-white background.
- Images with 3 flow questions have 15 `no` / 3 `yes`, against 47/47 on images with one flow question.
- The generator, `configs/benchmark.toml` and `master_seed = 20261206` are public, and regenerating reproduces the
  private references bit-for-bit (verified above).

Impact: none on the current per-item API evaluation. Relevant if the split is used as a leaderboard. Remedy: say
so in `docs/dataset.md`. Leaderboard use needs a sealed seed (ADR-009 already plans one).

### m5. Industrial realism. SUSPECTED (domain reasoning). ESCALATE (semantics)

- Rule R2 says a stopped pump blocks flow. In practice a stopped centrifugal pump is not an isolation barrier,
  and isolation plans never rely on one.
- There are no check valves, reducers, line numbers, off-page connectors or tees without dots.
- Topology is always a tree grown from one or two sources, with left-to-right flow (C1).

The "isolation planning" framing in `docs/problem.md` is therefore stronger than the task supports. Remedy:
rephrase the application claims as "rule-following on P&ID-style schematics". If the semantics are revised,
treat pumps as passing and add a check-valve symbol.

### m6. The docs disagree with each other and with the repository. CONFIRMED

- `docs/limitations.md:83` and `docs/validation.md:214` say only 9 of 40 human-audit task ids are current.
  `docs/human-audit.md` says 40/40, and all 40 sheet questions occur verbatim in the current
  `public/tasks.jsonl`. I checked this against the sheet only; the key was not opened.
- `docs/tracker.md` rows 8 and 10 say the H4 and H2 computations are "not yet" implemented. They are, in the
  frozen `evaluate/hypotheses.py`.

### m7. The served model version is recorded but never compared across multi-day runs. SUSPECTED

`gemini.py:118` stores `model_reported`. `hypotheses.merge_runs` checks only provider/model/condition, and §11b
item 3 checks `settings_sha256` by hand. A run that spans several days against an aliased model id could merge
two model versions. Remedy: at the cutoff, report the distinct `model_reported` values per unit.

### m8. Crossings at L1–L2 are mostly self-crossings caused by routing detours. CONFIRMED (visual inspection)

In `12085815466e4969.png` (L1) and `839d31e59761f51a.png` (L2), a junction's outlet loops back and crosses its own
inlet or sibling outlet. 57/472 crossings join two pipes from the same source node, so the crossing-as-junction
misreading cannot change any answer there. These are harmless for references but add unnatural clutter.
Remedy: penalise self-crossing detours in the router.

---

## Visual inspection notes

At 1280×960 the images I inspected (`e298733871561b14.png` L5 with 9 crossings, `12085815466e4969.png` L1,
`839d31e59761f51a.png` L2) are unambiguous on dots vs crossings, valve fill and pump glyphs. The L5 image has
20 px parallel pipe runs (about 760–1140, 140–440) and an arrowhead about 30 px from a crossing (XV-235 outlet).
They are legible at full size but likely to blur under the server-side downscaling that the protocol allows (§5
step 5). Label-to-symbol binding is visually clear in these samples.

## Summary table

| ID | Severity | Status | ESCALATE | One line |
|---|---|---|---|---|
| C1 | critical | CONFIRMED | yes | 97.6% of pipes run east; a layout-prior reader that ignores arrows scores 371/389 and gets all 11 `ignore_direction` groups right |
| M1 | major | CONFIRMED (sim) | yes | H4 is "supported" with P ≥ 0.5 for any model with ≥ 70% item accuracy and no pair-specific behaviour |
| M2 | major | CONFIRMED | yes | legend draws one of every counted object; `stopped_pumps` reference = 0 in 8/9 |
| M3 | major | CONFIRMED | no | PNG-only arrow reversal, pipe omission and label swap pass every validator |
| M4 | major | CONFIRMED | no | 60 independent plants; all 12 L1 scenes share one topology |
| M5 | major | CONFIRMED | no (exploratory fix) | H2 bands differ in no/empty share (34.5% vs 44.9%) and matched rows (18 vs 40) |
| M6 | major | SUSPECTED | yes | §11b.2 confirmatory-with-non-terminal rule set after the H3 unit's 13/74 failures were known; 4 failures can flip H3 |
| M7 | major | CONFIRMED | no | no related-work positioning against VisionGraph, "VLMs are blind", FlowVQA, P&ID digitisation |
| m1 | minor | CONFIRMED | yes | parser: `N/A` → no; `None except TK-123` → []; `No route; XV-101 is closed` → [XV-101] |
| m2 | minor | CONFIRMED | yes | trap tags checked only by their own generator; `crossing_as_junction` unfaithful on multiply crossed pipes (1 wrong misread answer) |
| m3 | minor | CONFIRMED | no | metadata check misses post-IDAT tEXt and private chunks |
| m4 | minor | CONFIRMED | no | public file reveals pair structure; the published seed regenerates references |
| m5 | minor | SUSPECTED | yes | stopped pump as a barrier and tree-only, left-to-right topology limit P&ID realism |
| m6 | minor | CONFIRMED | no | stale docs: human-audit ids (9/40 vs 40/40); tracker says H2/H4 not implemented |
| m7 | minor | SUSPECTED | no | `model_reported` not checked across merged multi-day runs |
| m8 | minor | CONFIRMED | no | self-crossing routing detours at L1–L2 |
