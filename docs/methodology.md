# Evaluation methodology and pre-registration

| | |
|---|---|
| Version | Pre-registration v2 |
| Date | 2026-12-03 |
| Status | **Frozen before any test-split request.** Sections 2–6 were completed (v2.1, below) before any benchmark (`test`) task was sent to a model. Gemini discovery sent one synthetic 96×96 probe image per model (`evidence/gemini_models.json`); the dev pilot sent `dev`-split tasks only (`evidence/pilot_report.md`). Before the pilot, only the offline mock provider had answered benchmark-format tasks (tests, `visuforge demo`); mock numbers test the pipeline and are never reported as model performance. |
| Supersedes | v1 (same file, written for the 447-task benchmark). v1 described a benchmark that no longer exists and an unmatched H3; it was never used for a run. Changes are listed in section 11. |
| Benchmark | `configs/benchmark.toml`, hashes in section 1 (regenerated at git `4867388` with identical hashes: `evidence/benchmark_regen_check.txt`) |
| Code at writing | git `4867388` |

Sections 2–6 (hypotheses, statistics, protocol, sampling plan) may not change after the first test-split request.
Section 12 (freeze record) is appended once per model before its first test request. Anything decided after
results are seen is reported as exploratory and labelled as such.

Exact metric definitions are in `src/visuforge/metrics.py` (`DEFINITIONS`, copied into every `metrics.json`).
Where this document and code disagree, this document defines the confirmatory analysis and the code is fixed
before the run.

## 1. Frozen artefacts

**Benchmark (test split).** `uv run visuforge generate --config configs/benchmark.toml --out outputs/benchmark`
(`evidence/benchmark_manifest.json`, `evidence/validation_summary.json`):

| Quantity | Value |
|---|---|
| tasks (all accepted, 0 quarantined) | 498 |
| scenes (incl. counterfactual pair scenes) | 240 |
| by family | count 59, flow 124, reach_set 134, isolation 131, route_gates 43, bottleneck 7 |
| by level | L1 56, L2 122, L3 120, L4 105, L5 95 |
| counterfactual pairs | 90 (60 sensitivity, 30 invariance; 180 rows) |
| matched trap–control groups | 37 (74 rows): ignore_state 17, ignore_direction 11, crossing_as_junction 9; by family isolation 19, flow 9, reach_set 9 |
| single tasks (neither pair nor matched) | 244 |
| flow references | 68 `no`, 56 `yes` |

| Hash (`manifest.json` → `hashes`) | Value |
|---|---|
| public_tasks | `58f1ff00062a56a6ba12e5eb79ba36c5ddd96155320b72e8e012a051328a11d5` |
| private_tasks | `e6ceb5c4a63c1f91b16b903265a3663ffc10e31f02336645ce27923701981ec7` |
| images (pixel hashes, ADR-007) | `733024a3c390b36cb49a73d3cce3ddfb0b65492a8ac3ec0c5381302496c55422` |
| scenes | `a0a987cb4d9d669a07fff944c833eee24a4edc8d17cefd04c7c00b7059a629ed` |

The same four hashes are produced on macOS arm64 and on Linux in Docker (`evidence/docker/cross_platform_hashes.txt`).

**Dev split** (pilot only, never reported): `configs/dev.toml`, 137 tasks, 56 scenes, 18 pairs, 10 matched groups,
public_tasks `a8ad77c094346fc1f88787abe75d70921eed0e716913975014dea1b4a331a062` (`evidence/dev_generate.log`,
validates clean: `evidence/dev_validate.log`).

**Prompt.** `PROMPT_VERSION = "p1.0"` (`src/visuforge/evaluate/prompt.py`); `prompt_sha256()` =
`0c0e8e5f86e057eb3c98b0b0ccb2d6e8b107bb524387311271c68c9a8215f985`. Both are stored in every run manifest. Any
prompt change bumps the version and changes the cache key.

**Scoring code at writing** (SHA-256 of the file at `4867388`; the freeze record repeats them at freeze time):
`evaluate/parse.py` `f504e708…`, `evaluate/scoring.py` `a35077a0…`, `metrics.py` `e13faa10…`.

**Evaluation subsets** (`src/visuforge/evaluate/subsets.py`, `visuforge eval run --subset NAME --subset-seed 0`).
Subsets are chosen from design metadata (family, level, match, pair), never from reference answers, and never
split a matched group or a pair. Id-list hash = SHA-256 of the sorted task ids joined by newlines
(`evidence/eval_subsets.txt`):

| Subset | Split | n | Contents | Id-list SHA-256 |
|---|---|---|---|---|
| `pilot` | dev | 27 | 3 singles per family (bottleneck 2 available), 2 matched groups, 2 sensitivity + 1 invariance pair | `083f5c05…a708e` |
| `tierA` | test | 254 | all 37 matched groups (74 rows) + all 90 pairs (180 rows) | `3b6b503b…00dc1` |
| `textB` | test | 100 | seeded sample of single flow / reach_set / isolation tasks (flow 43, reach_set 36, isolation 21; 19–22 per level) | `effa53ad…91005` |
| `levels` | test | 150 | 30 singles per level, all families | `deed733c…3b963` |
| `all` | test | 498 | every task | `0e370ffb…2d4bf` |

## 2. Research questions

| RQ | Question | Slice → metric |
|---|---|---|
| RQ1 Recognition | Can the model identify and count components and states? | `count` → strict accuracy by target |
| RQ2 Directed connectivity | Does it follow arrows rather than lines? | `flow`, `reach_set` accuracy; `ignore_direction` matched groups |
| RQ3 Conditional states | Does it respect closed valves and stopped pumps? | `ignore_state` matched groups; `isolation` accuracy; `toggle_gate` pairs |
| RQ4 Crossing vs junction | Does it treat dot-less crossings as unconnected? | `crossing_as_junction` matched groups |
| RQ5 Sensitivity | Does its answer change when one drawn element changes the truth? | sensitivity pairs (H4) |
| RQ6 Invariance | Is its answer stable under re-layout and re-styling? | invariance pairs → consistency |
| RQ7 Complexity | Does accuracy fall with structural complexity? | accuracy by level (H2) |
| RQ8 Hallucination | Does it name labels that are not in the image? | label answers → hallucination rate |
| RQ9 Image dependence | How much accuracy needs the image? | image vs `text_only` (H1) |
| RQ10 Failure types | Which misreading explains a wrong answer? | misreading attribution (section 8) |

## 3. Confirmatory hypotheses

Four tests per model, image condition unless stated. Scores are **strict** (section 7). Each test has a
minimum-sample condition; a test whose condition fails for a model is reported as exploratory for that model and
drops out of the multiplicity correction.

**Multiplicity.** Holm correction at family-wise α = 0.05 over the confirmatory tests that are eligible for that
model. Each model is its own family of tests. Comparisons between models are exploratory.

**Decision rule.** A hypothesis is supported when its Holm-adjusted p < 0.05 **and** the estimate has the
predicted sign. Every test reports the raw p, the Holm-adjusted p, the estimate and its 95% CI, whatever the outcome.

### H1: the benchmark requires the image (validity check)

- **Claim.** Strict accuracy with the image exceeds strict accuracy without it (`text_only`) on the same tasks.
- **Role.** A manipulation check, not a finding. The effect is expected to be large. In `text_only` the model never
  sees non-question labels. Always answering `no` / `none` scores 179/498 = 0.359 on the full benchmark (flow 68,
  reach_set 51, isolation 60 empty or `no` references) and 45/100 on `textB`. Adding the per-target count mode, which
  needs dataset knowledge, gives 211/498 = 0.424. The audit's figure of about 0.39 was for the 509-task version
  (`docs/audit/methodology-and-scoring.md` §12). If H1 fails, the benchmark does not measure visual reading for that
  model, and H2–H4 are reported with that caveat.
- **Estimand.** Δ1 = acc(image) − acc(text_only) over the shared task set S1 (task ids scored in both runs).
- **Test.** Exact two-sided McNemar on the discordant counts: b = image correct & text wrong, c = image wrong &
  text correct (`visuforge eval metrics --run IMG --dataset outputs/benchmark --compare-run TXT` → `comparison.mcnemar_exact_p`). CI: cluster
  bootstrap of the paired difference (`comparison.diff_ci95`).
- **Denominator.** |S1|. Full plan: 498. Tier B: the 100 `textB` tasks.
- **Minimum sample.** |S1| ≥ 100 tasks whose rows are terminal (`ok`, `invalid`, `truncated`, `refusal`) in both
  conditions. The estimate and test use every shared planned task (non-`ok` counts wrong).

### H2: accuracy decreases with structural level (family-standardised)

- **Claim.** Accuracy on levels 1–2 exceeds accuracy on levels 4–5 once family mix is held fixed.
- **Families.** F = {count, flow, isolation, reach_set, route_gates}, the families present at every level.
  Bottleneck is excluded: it has no L1 or L3 tasks and only 7 tasks.
- **Bands.** low = L1 ∪ L2, high = L4 ∪ L5. L3 enters only the descriptive per-level curve.
- **Estimand.** D2 = Σ_f w_f · (acc_f,low − acc_f,high), with acc_f,band = strict accuracy of family f's scored
  image rows in that band and w_f = (n_f,low + n_f,high) / Σ_g (n_g,low + n_g,high). This is a difference of
  per-family accuracies averaged over families with fixed weights, so a band cannot look harder only because it
  holds more of a hard family. A family with no scored row in either band is dropped from F, and the drop is reported.
- **Test.** Cluster bootstrap, 10,000 resamples, seed 0. Clusters follow `metrics.cluster_id`: a whole
  counterfactual pair, otherwise a scene. A matched group shares a scene and so forms one cluster. Every
  resample recomputes D2. Two-sided p = min(1, 2·min(P*(D2* ≤ 0), P*(D2* ≥ 0))), so p < α exactly when the
  percentile (1 − α) interval excludes 0. 95% CI: the 2.5/97.5 percentiles.
- **Minimum sample.** Each band holds ≥ 100 terminal image rows from F. Counts: full benchmark low 177 / high 194;
  Tier A + B (image) 153 / 172; Tier A alone 82 / 100, so **H2 is exploratory under Tier A only** (section 6).
- **Also reported (descriptive).** Strict accuracy per level L1–L5 with Wilson CIs, per family and pooled.
  Sensitivity analysis: D2 on single tasks only (pair and matched rows removed). An exploratory alternative:
  a logistic regression with family fixed effects and ordinal level.
- **Known confounds.** Answer distributions and design units differ by level: pair scenes are L2–L5 only, and
  matched groups number L1 4, L2 5, L3 8, L4 8, L5 12. Accepted L4–L5 scenes are a filtered subset, because more
  L4–L5 seeds are rejected during generation (audit F7). The estimand removes family mix only.
- **Implementation.** `evaluate/hypotheses.py::h2` (v2.1 addendum). In a bootstrap resample where a family
  lacks rows in one band, that family is left out of that resample's D2 and the weights are renormalised over the
  rest; `n_boot_valid` counts resamples with a defined D2.

### H3: misreading traps cause errors (matched, pooled)

- **Claim.** Within a scene, a question whose answer flips under a misreading operator M (trap) is answered
  wrongly more often than a question on the same image, same family, whose answer M does not flip (control).
- **Units.** The 37 matched groups, all operators pooled. Within each group, trap and control share scene, image,
  level and family. The control's trap tags equal the trap's tags minus M exactly, so each trap carries exactly one
  more tag than its control: 22 groups are 1 tag vs 0, 15 groups 2 tags vs 1. All 37 groups satisfy this and
  `validate` re-checks it (`matched_groups`, 37 checks).
- **Estimand.** Δ3 = acc(control) − acc(trap) over complete groups = (b − c)/n, with b = control correct & trap
  wrong and c = trap correct & control wrong.
- **Test.** One exact two-sided McNemar test on the pooled (b, c): `metrics.json` → `matched_traps._pooled`
  (`mcnemar_exact_p`, `paired_difference_control_minus_trap`). Any non-`ok` status counts as wrong.
- **Minimum sample.** All 74 rows in the run plan, and ≥ 33 of the 37 groups (90%) with both members in a terminal
  status (`ok`, `invalid`, `truncated`, `refusal`; not `api_error`, `timeout`, `missing`).
- **Power** (computed by enumeration for N = 37, power 0.8; p01 = P(trap right, control wrong)). The smallest
  detectable p10 − p01 is 0.21 / 0.29 / 0.35 at p01 = 0 / 0.05 / 0.10 for α = 0.05. At the strictest Holm step
  (α = 0.0125) it is 0.27 / 0.38 / 0.43. At least 6 discordant pairs, all in one direction, are needed for p < 0.05
  (6–0 gives p = 0.031; 5–0 gives p = 0.0625). Per-operator tests (9–17 groups) cannot detect plausible effects,
  so they are exploratory.
- **Sensitivity analyses (reported, not confirmatory).** The same test restricted to groups with both members
  `ok`. The per-operator and per-family breakdowns.
- **Composition.** References are identical in 23/37 groups and the source tank in 25/37. Answer size is equal in
  27/37 groups (trap larger 7, smaller 3). All 9 flow groups pair a `no` trap with a `no` control, which removes the
  flow yes/no confound (section 9). reach_set: trap reference empty in 3/9 groups, control empty in 5/9.
  isolation: 13/19 groups share the reference and differ only in the valve asked about.

### H4: answers track truth-changing edits more than truth-preserving edits

Reformulated from v1 after audit finding 8. v1 compared the both-correct rate with overall accuracy, and that
comparison is nearly tautological.

- **Claim.** A model gives the *same* answer to both members of a pair less often when one drawn element changes
  the true answer (sensitivity pairs) than when only layout or palette changes (invariance pairs).
- **Definitions.** For a pair, *identical* = both members have status `ok` and equal parsed answers (`parsed`,
  after the parser's normalisation). Let I_sens = identical sensitivity pairs / sensitivity pairs with both
  members `ok`, and I_inv likewise for invariance pairs. On a sensitivity pair an identical answer is always wrong
  on at least one member, because the references differ by construction.
- **Estimand.** Δ4 = I_inv − I_sens. Predicted sign: positive.
- **Test.** Fisher's exact test, two-sided, on the 2×2 table (pair kind × identical / not identical).
- **Denominators.** Pairs with both members `ok`: at most 60 sensitivity and 30 invariance pairs. Pairs with a
  non-`ok` member are counted and reported, not used.
- **Minimum sample.** ≥ 40 sensitivity and ≥ 20 invariance pairs with both members `ok`.
- **Composition.** Sensitivity pairs: flow 23, reach_set 20, isolation 17 (toggle_gate 25, reverse_pipe 18,
  remove_pipe 17). Invariance pairs: isolation 15, reach_set 11, flow 4 (relayout 15, restyle 15). Yes/no pairs
  coincide by chance more often than label-set pairs, and they make up a larger share of sensitivity pairs. That
  raises I_sens, which works *against* H4, so the pooled test is conservative with respect to family mix.
- **Also reported (exploratory).** I_sens alone with a Wilson CI (the "insensitivity rate"). A Mantel–Haenszel
  odds ratio stratified by family. The sensitivity both-correct rate against the product of the two member
  accuracies. Flow sensitivity pairs against the chance both-correct rate of 0.25. Invariance consistency
  (`pairs.invariance.consistency`).
- **Implementation.** `evaluate/hypotheses.py::h4` (Fisher exact implemented directly from the hypergeometric
  distribution; two-sided = sum of table probabilities ≤ the observed one, as in scipy).

## 4. Exploratory analyses (never confirmatory)

- Per-family, per-level and per-count-target accuracy. Model-vs-model paired comparisons (`compare_runs`).
- Per-operator and per-family matched-group results. The unmatched trap-vs-control contrast
  (`trap_metrics`), which compares different questions and, for flow, is fully confounded with the answer (section 9).
- The flow trap contrast in any form other than the matched groups.
- `bottleneck` (7 tasks): report with the "only open valve" and "nearest open valve" baselines.
- `route_gates`: it carries no trap tags. Under a misreading its premise ("exactly one route") breaks rather than
  producing a specific wrong answer (ADR-008).
- `disconnected` tag (3 flow tasks). `proximity` does not occur in the benchmark.
- Hallucination rates, misreading attribution, invariance consistency, latency, tokens and cost.
- Status rates per model and family (`invalid`, `truncated`, `refusal`).
- `text_only` accuracy against the majority baselines (answer-prior exploitation). Per-family image − text_only for
  flow, reach_set and isolation.
- Any re-score after a parser change, any analysis designed after results are seen, and anything on the dev split.

## 5. Protocol

0. **Prerequisites before any test request.** The H2 and H4 analysis code is committed (section 3). Model ids come
   from the provider's own model listing (for Gemini: `visuforge eval discover-gemini`), never guessed.
1. **Dev pilot**, per model: `visuforge eval run --dataset outputs/dev --subset pilot --condition image` (27 tasks,
   id hash in section 1), plus the same in `text_only` if Tier B is planned. Purpose: check the `FINAL:` parser,
   provider settings, truncation and refusals. **Truncation gate:** the pilot must show < 1% `truncated`. With
   27 tasks that means **zero** truncated rows. Otherwise raise `max_tokens` and/or set the thinking budget
   (`thinking_budget` for Gemini, `extra_body` for others) and repeat the pilot in a **new** run directory.
   Settings are part of the run identity and cache key (`settings_sha256`), so old rows cannot mix in. The pilot
   also fixes temperature: `configs/eval.example.toml` uses 0.0 for Anthropic; `configs/eval.gemini.toml` leaves it
   unset (model default) because Google advises against 0 for thinking models. Dev results are never reported.
2. **Freeze**, per model, before its first test request. Append to section 12 and commit: provider, model id,
   the full `public_settings()` JSON and its `settings_sha256`, prompt version and SHA, git SHA, SHA-256 of
   `parse.py`, `scoring.py`, `metrics.py` and the H2/H4 script, benchmark hashes, the tier and subset id hashes,
   and the date.
3. **Single test run** per model × condition × subset. Runs are cached and resumable. Resuming completes the same
   run; the runner refuses a run directory whose identity (provider, model, condition, prompt, settings, dataset
   hash) differs. Only non-terminal rows (`api_error`, `timeout`) are retried on resume. Terminal rows (`ok`,
   `invalid`, `truncated`, `refusal`) are never re-requested. No run is repeated to obtain a better result.
4. **Scoring** with the frozen parser (`evaluate/scoring.py` reads `private/` only there; the runner sends only
   public fields). If the parser is changed after outputs are seen, the frozen score stays the confirmatory one.
   The re-score from stored `raw_text` (no new API calls) is reported alongside as exploratory.
5. **Images** are sent as the original 1280×960 PNG, image before text on every provider. No client-side resizing.
   Providers may downscale server-side (`docs/limitations.md`).
6. **No tools**: no search, grounding or code execution is sent to any provider.

## 6. Free-tier sampling plan

Measured on 2026-12-03 (v2.1): the free tier allows **20 requests per day** for `gemini-4-hydrogen`
(`GenerateRequestsPerDayPerProjectPerModel-FreeTier`, limit 20), failed 503 calls count against it, and Pro-class
models have limit 0 (`evidence/gemini_models.json`). The audit's 100–500/day estimate was wrong for this key. A full run (498 tasks × 2
conditions = 996 requests before retries) may not fit before the deadline. Tiers are fixed now. The tier used for
each model is recorded in section 12 before its first request.

| Tier | Image condition | text_only | Requests per model (before retries) |
|---|---|---|---|
| A | `tierA` (254) | none | 254 |
| A + B | `tierA` ∪ `textB` ∪ `levels` = 440 tasks (`textB` ∩ `levels` = 64) | `textB` (100) | 540 |
| Full | `all` (498) | `all` (498) | 996 |

Status of each hypothesis by tier (minimum-sample conditions from section 3):

| | Tier A | Tier A + B | Full |
|---|---|---|---|
| H1 image > text_only | not tested (no text_only) | confirmatory, \|S1\| = 100 | confirmatory, \|S1\| = 498 |
| H2 level (family-standardised) | exploratory (low band 82 < 100) | confirmatory (153 / 172) | confirmatory (177 / 194) |
| H3 matched traps, pooled | confirmatory (37 groups) | confirmatory | confirmatory |
| H4 sensitivity vs invariance | confirmatory (60 / 30 pairs) | confirmatory | confirmatory |

Holm runs over the confirmatory column that applies. Tier A + B covers all six families in both H2 bands (low:
count 14, flow 51, isolation 32, reach_set 48, route_gates 8; high: 14, 45, 46, 57, 10). Under Tier A only, H2 is
reported as an exploratory per-level curve over flow, reach_set and isolation.

## 7. Statuses and metrics

| Status | Meaning |
|---|---|
| `ok` | a `FINAL:` line parsed into the expected answer type |
| `invalid` | no `FINAL:` line, or its value cannot be parsed or is ambiguous |
| `truncated` | `invalid` and the provider's finish reason is an output-budget stop (`MAX_TOKENS`, `length`, `max_tokens`) |
| `refusal` | the provider flagged a refusal |
| `api_error`, `timeout` | transport failure after retries (not terminal: retried on resume) |
| `missing` | planned task with no response row |

- **Strict accuracy** = correct / n over all planned tasks. Every non-`ok` status counts wrong. Primary metric
  for every hypothesis.
- **Conditional accuracy** = correct / n_ok. Always reported next to strict accuracy, never instead of it.
- **Wilson score 95% CI** for every proportion. At accuracy ≈ 0.5 the half-width is about ±0.15 at n = 37,
  ±0.10 at n = 100, ±0.09 at n = 124 and ±0.04 at n = 498 (from `metrics.wilson_ci`).
- **Cluster bootstrap 95% CI** (2000 resamples, seed 0) for overall accuracy and paired differences. Cluster =
  whole counterfactual pair, else scene (`metrics.cluster_id`). Per-cell Wilson intervals ignore clustering.
- **Exact McNemar**: two-sided binomial on discordant counts (H1, H3, model-vs-model).
- **Baselines**: per family, the majority-answer share (flow `no` 68/124 = 0.548). Uniform 0.5 for yes/no.
- **Pairs**: sensitivity both-correct rate; invariance consistency (both `ok` and equal parsed answers) and
  both-correct rate; H4 quantities as defined above.
- **Hallucination**: over `ok` label answers, the share that names at least one label absent from the scene.
  Instrument tags drawn in the scene count as present. Wrong-type labels make an answer wrong but do not count as
  hallucinations. Mean Jaccard for `label_set`.

## 8. Misreading attribution (exploratory)

For a wrong answer on a non-count task, the report lists every operator M whose stored `misread_answers[M]`
differs from the reference and equals the model's parsed answer. That answer is the one a model misreading in way
M would give. It does not prove the cause: several operators can give the same answer, and a model can reach it by
another error. Wrong answers that match more than one operator are counted separately.

## 9. Design facts behind the hypotheses

**Flow traps are always `no`.** Every misreading operator only adds connectivity. `crossing_as_junction` adds
edges at crossings, `ignore_direction` adds reverse edges and `ignore_state` lets blocked components pass. The
misread reachable set therefore contains the true one, so a true `yes` can never flip and only a `no` can become
`yes`. In the benchmark all 68 flow traps are `no` and all 56 untagged flow questions are `yes`. An unmatched flow
trap-vs-control contrast is identical to a no-vs-yes contrast. The matched design handles this by requiring the
flow control to have the same answer as its trap (all 9 flow groups are `no`/`no`). `tasks.select_tasks` then
adds untagged `yes` flow questions on the same image to keep the global flow balance.

**Why matching replaced family-level balancing.** v1 balanced trap vs control within each family during selection
and tested the unmatched contrast. The balancer could not achieve balance. reach_set was 95 traps vs 16 controls
in the 447-task version and 104 vs 24 in the 509-task version audited on 2026-12-03 (audit §1). In the current
benchmark it is 111 vs 23. Even where counts balance, an unmatched contrast compares different scenes, images and
answer distributions. Matching holds the scene, image, level and family fixed and lets the tag sets differ by
exactly one operator, so the pooled McNemar test isolates the misreading. Its cost is power: only 37 groups.

**Trap tags need a specific wrong answer** (ADR-008). Under a misreading, `route_gates` and `bottleneck` questions
become ill-posed ("exactly one route / valve" stops holding) rather than getting a different answer. They
therefore carry no trap tags, and bottleneck questions require a decoy open valve, so the family shrank to 7 tasks.

## 10. Threats to validity (summary; details in `docs/limitations.md`)

- The three answer engines share one structural input, so perceptual ambiguity that is drawn correctly is not
  caught (audit F3). Near-miss and dot-graze rules now reject the known cases (F1, F2).
- More L4–L5 seeds are rejected during generation, so accepted L4–L5 scenes are a filtered subset (F7).
- Free-tier Gemini prompts may be used by Google to improve its products, so benchmark items could enter training
  data. This is contamination for later runs, not for this one. It is disclosed in `docs/disclosure.md`.
- One run per model. Temperature 0 is not deterministic on any provider, and run-to-run variance is not measured.

## 11. Changes from v1

| v1 (447-task benchmark) | v2 (this document) | Reason |
|---|---|---|
| 447 tasks; flow 52/52; trap counts per family | 498 tasks; flow 68 `no` / 56 `yes`; 37 matched groups | regenerated benchmark (audit F1 critical) |
| H3 = unmatched trap vs control per family on reach_set, isolation, route_gates, bottleneck | H3 = one pooled McNemar over 37 within-scene matched groups | unmatched contrast confounded; route/bottleneck tags were premise breaks (audit 4, 5; ADR-008) |
| H2 = raw L1–L2 vs L4–L5 | family-standardised difference with a minimum-sample condition | family and answer mix vary by level (audit 10) |
| H4 = both-correct below overall accuracy / squared accuracy, no statistic | I_inv − I_sens, Fisher exact | near-tautological, no test (audit 8) |
| H1 as a finding | H1 as a validity check | text-only ceiling is low by construction (audit 12) |
| `max_tokens` 1024 for all | pilot truncation gate; settings in run identity and cache key; `truncated` status | thinking tokens consumed the budget (audit 2, 3) |
| `--limit` subsets | design-aware subsets with recorded id hashes | `--limit` split groups and pairs (audit 14) |

## 11a. Addendum v2.1 (2026-12-03, before any test-split request)

Made after the dev pilot and before the first `test` request; no benchmark result had been seen.
- H1–H4 implemented in `evaluate/hypotheses.py` (`visuforge eval hypotheses --run IMG [--text-run TXT]`), with
  unit tests against hand-computed values (`tests/unit/test_eval_hypotheses.py`). "Scored row" in the minimum-sample
  conditions of H1 and H2 now reads "terminal row", the same rule H3 already used.
- Free-tier facts replace the audit's estimate in section 6. Runner: per-day/zero-quota 429 stops the session
  (rows stay `missing`, resumable); 5xx calls are not retried and three consecutive 5xx stop the session, because
  failed calls count against the daily quota.
- Settings changed after the pilots: `max_tokens` 8192 → 16384 → 65536 (the models' output limit from discovery)
  for both Gemini providers. `gemini-3.5-flash-lite` ignores `thinking_budget` 2048: pilot 1 (8192) used up to 7,499
  thinking tokens, pilot 2 (16384) up to 14,141 on one task, which would have truncated under pilot 1's setting. With
  the cap at the model's limit, truncation cannot come from our setting. Pilot 3 repeats the pilot under the frozen
  settings (protocol step 1). Pilots 1–2 on identical tasks: 23/27 identical parsed answers, 24/27 identical
  correctness, so single runs carry visible sampling variance (exploratory; dev split).
- Data use: ADR-009 (`docs/decisions.md`).
- **Run plan (both models, same order).** Each step completes one analysis unit before the next starts, so a
  quota-limited model ends with whole units rather than a scattered partial run:
  1. `image` × `tierA_matched` (74) → H3; 2. `image` × `tierA_pairs` (180) → H4;
  3. `text_only` × `textB` (100) and 4. `image` × `textB` (100) → H1; 5. `image` × `levels` (150) → H2.
  Steps 1–5 together are Tier A + B (540 requests; `tierAB` = 440 image tasks). Subset id hashes:
  `evidence/eval_subsets.txt`. A shared response cache (`outputs/runs/cache`) means a task in two subsets is asked
  once. `visuforge eval hypotheses` merges a model's image runs (`hypotheses.merge_runs`, which rejects two
  different answers for one task). Whatever a model has not finished by the analysis date fails its
  minimum-sample conditions and is reported as such, never extrapolated.
- **Expected coverage.** `gemini-3.5-flash-lite`: Tier A + B, quota permitting (its daily limit is not yet known;
  > 57 requests were served on 2026-12-03). `gemini-4-hydrogen`: 20 requests/day gives H3 after ~4 days and H4
  after ~13 more, i.e. Tier A at best by the 2026-12-20 finale and not by the 2026-12-06 submission.
- **Pilot deviation for `gemini-4-hydrogen`.** Its pilot is cut to the first 10 pilot tasks in task-id order
  (one day's half-quota), because a 27-task pilot would cost 1.4 days of its quota. The adapter, prompt and parser
  are shared with `gemini-3.5-flash-lite`, whose three pilots passed; the hydrogen pilot checks only model-specific
  output format and truncation. Gate: 10/10 parsed and zero truncated.

## 11b. Addendum v2.2 (2026-12-03, after the `gemini-3.5-flash-lite` freeze; no test-split result seen)

Written after the first test-split session of `gemini-3.5-flash-lite` (step 1, 74 requests). Only row
*statuses* had been looked at (61 `ok`, 13 `api_error` = HTTP 503); no answer, score or estimate had been
computed. Prompted by an independent read-only audit of the evaluation code (recomputed H1–H4 from scratch on the
mock rehearsal: all estimates, p-values and Holm values identical). Nothing frozen changes: dataset, prompt,
settings, subsets, `hypotheses.py`, `metrics.py`, `scoring.py` and `parse.py` keep the hashes in section 12.

1. **When the confirmatory analysis runs (clarifies §5 step 3 and §11a).** Non-terminal rows (`api_error`,
   `timeout`, `missing`) are retried on resume until every row of an analysis unit is terminal, and only then is
   `visuforge eval hypotheses` run on that unit. `scripts/run_plan.sh` already refuses to start a step while the
   previous one has a non-terminal row. Reason: under §7 a non-terminal row counts as wrong, and the minimum-sample
   conditions tolerate a few such rows (H3: up to 4 groups), so analysing early could turn server errors into
   apparent effects. If rows are still non-terminal on the analysis date (2026-12-05 for the submission), the
   frozen code is run as is and its output stays the confirmatory one, and the count of non-terminal rows per
   unit is reported next to every result.
2. **Supplementary items (not confirmatory).** §3 promises a 95% CI for every estimate and some "also reported"
   analyses that the frozen `hypotheses.py` does not compute (H3 and H4 have `ci95: null`). They are computed
   by `scripts/supplementary_analysis.py`, which reuses the frozen functions unchanged: H3 Δ3 CI by group bootstrap
   (10,000 resamples, seed 0, percentile); H3 restricted to groups with both members `ok`; H4 Δ4 CI by the
   Newcombe hybrid score interval (checked against Newcombe 1998's worked example, 0.0524 to 0.3339); H2 on single
   tasks only; completeness counts. They never change a verdict. Not computed (stated as not done): the
   Mantel–Haenszel odds ratio for H4 and the H2 logistic regression.
3. **Operational rules from the audit.** Test runs never use `--limit` (a limited resume rewrites the planned task
   list without marking rows missing). All image runs of one model are merged only if their run manifests share
   one `settings_sha256` (checked by hand at analysis time; `merge_runs` checks only provider/model/condition).
4. **Parser edge cases** found by the audit (an explained `FINAL: Yes, … no …` is `invalid`; `FINAL: 2 or 3`
   parses as 2) do not occur in any pilot or step-1 reply. If they occur, the frozen parse is confirmatory and an
   exploratory re-parse is reported beside it (§5 step 4).

### 11b.1 Amendment (2026-12-03T17:45:33Z, before any test-split answer, score or estimate was examined)

- **Analysis cutoff, approved by the project lead:** the confirmatory analysis runs on 2026-12-05 (IST) on whatever
  each unit holds at that time. 2026-12-06 is for preparing the submission (deadline 6 Dec 2026 11:59 PM IST).
  Requests may continue after the cutoff; their results are reported separately as post-cutoff and never replace
  the cutoff analysis.
- **Infrastructure failures are not visual-reasoning errors.** `api_error` (HTTP 5xx, transport), `timeout`,
  quota stops and `missing` rows are reported as *infrastructure failures*, with counts per unit, and are never
  described as model mistakes. The frozen confirmatory code still scores them as wrong (§7). This cannot be
  changed after the freeze, and it is conservative for H3 and H4 [corrected in 11b.2: not conservative for H3]. Next to every confirmatory result the report
  gives (a) the number of such rows and (b) a supplementary analysis on terminal rows only
  (`scripts/supplementary_analysis.py`). The confirmatory verdict comes from the frozen output alone.
  `invalid`, `truncated` and `refusal` are model outcomes and stay in all analyses.
- **No selective exclusion.** Every terminal row stays in every analysis. No test, interval method or subset
  changes after results are seen.
- **Procedure** (committed before any result was examined): `scripts/cutoff_analysis.sh` checks that every run
  matches its model's freeze record (settings, model, prompt hashes), refusing that model otherwise, then runs
  `eval hypotheses`, `scripts/supplementary_analysis.py`, `report figures` and `report build` into
  `outputs/analysis/`, with a timestamped log.

### 11b.2 Amendment (2026-12-03T17:54:32Z, after a second independent audit pass; no test-split result examined)

- **Correction to 11b.1.** Scoring infrastructure failures as wrong is *not* conservative for H3. A trap lost to a
  503 with a correct control adds a discordant pair in the predicted direction, so it can bias H3 towards support.
  H4 excludes pairs with a non-`ok` member. For H2 the direction depends on which band loses rows. This is why the
  completeness rule of 11b item 1 (retry until terminal) comes first.
- **Which rule governs an unfinished unit.** §11a says an unfinished unit "fails its minimum-sample conditions".
  Here that means the minimum-sample conditions of §3 *as implemented in the frozen `hypotheses.py`* (`eligible`).
  Those conditions decide whether a unit is confirmatory. A unit that meets them with some non-terminal rows is
  reported as confirmatory, with its non-terminal row count beside the verdict. The terminal-rows-only estimate
  goes next to it. The frozen rule is applied unchanged rather than replaced by a stricter one chosen now.
- **Terminal-rows-only analysis** reports estimates, CIs and raw p only. It applies no minimum-sample check, no
  Holm adjustment and gives no verdict: removing rows trips count rules (H3's 74-row rule) and shrinks the Holm
  family, which would make its adjusted p incomparable.
- **H3 interval.** The group-bootstrap percentile interval is withdrawn: with sparse discordant pairs it excluded 0
  while the exact test was far from significant (b = 4, c = 0: p = 0.125). It is replaced by Newcombe's method 10
  for paired proportions (Wilson margins, adjusted φ), checked against the PSI CAMIS worked example (20/15/6/5 →
  0.002602 to 0.369943; φ = 0 there, so the φ term is checked only by construction). Near the significance
  boundary a score interval can disagree with the exact test (b = 5, c = 0: interval just above 0, p = 0.0625).
  The verdict comes from the exact McNemar test alone.
- **H4 interval** (Newcombe hybrid score, independent proportions) is kept. Pairs are independent units: each pair
  has its own two scenes, no other task uses them, and no generation seed spans two pairs. Fisher (conditional) and
  Newcombe (unconditional) can disagree near the boundary; the verdict comes from Fisher alone.
- **Completeness** counts H2 band rows only from the H2 families. The cutoff script checks every run's task list
  against the pre-registered subset id hash (this catches a run shrunk by `--limit`).

### 11b.3 Amendment (2026-12-04T07:34Z, after an adversarial audit of the benchmark; no test-split answer, score or estimate examined)

Source: `docs/audit/judge-audit-2026-12-04.md`. Every finding cited here was computed from benchmark references and
scene files only. Model outputs played no part. At the time of writing, the only facts known about the test-split
runs are row status counts (`docs/tracker.md`).
Nothing frozen changes: code, prompts, settings, subsets, the Holm family and every verdict rule stay as in
§§1–11b.2 and §12. This amendment narrows how one part of H3 is read, and it adds exploratory and supplementary
analyses that are kept apart from the confirmatory ones.

1. **Layout-prior shortcut (audit C1; pipe count and reader results re-run by the coordinator).** 3,392 of 3,475 pipes (97.6%) run west to
   east, and in 234 of 240 scenes every source tank sits in the leftmost column. Consider a deterministic reader
   that ignores every arrowhead and assumes west-to-east flow, while reading valves, pumps and crossings
   correctly. It answers all 22 members of the 11 `ignore_direction` matched groups correctly. It also answers
   44 of the 62 tasks tagged `ignore_direction` and 327 of the 327 other flow/reach_set/isolation tasks correctly.
   **Interpretation, narrowed:** for these 11 groups, H3 tests whether a model treats pipes as one-directional
   rather than as undirected connections ("bidirectional reading"). It does **not** test whether a model reads
   arrowheads. No result from these groups will be described as evidence of arrow reading or arrow misreading.
   RQ2 ("follows arrows rather than lines") is not answered by the frozen benchmark. It is addressed only by the
   supplementary set in item 5.
   The confirmatory H3 test, its 37 groups and its verdict rule are unchanged.
2. **Supplementary sensitivity analysis (not confirmatory).** The H3 exact McNemar test is also run on the 26
   matched groups that are not `ignore_direction`. It reports the estimate, the Newcombe interval and the raw p,
   with no Holm adjustment and no verdict. The same is shown per operator (already exploratory, §3).
3. **Deterministic shortcut baselines (exploratory).** Each baseline is a fixed program run on the scene files.
   It is an idealised reader, not a model:
   - an arrow-blind layout-prior reader;
   - a left-to-right traversal that also ignores closed valves;
   - an undirected (bidirectional) connectivity reader;
   - a spatial-proximity heuristic: flow = yes iff the destination is east of the source and no closed gate lies
     in their bounding box;
   - the per-family majority answer;
   - a question-only baseline;
   - a legend-inclusive counter (reference + 1 for each counted class drawn in the legend).
   Each is reported per family, per level, per trap tag and per matched group. Where a model's answers agree with a
   baseline, the agreement is reported as behavioural agreement only. It is never claimed as evidence of the
   model's internal strategy.
4. **Legend scope in count questions (audit M2).** The legend draws one exemplar of each counted class, and the
   question asks how many are "in the diagram". The frozen scoring is unchanged. The exploratory analysis reports,
   per count class, how many wrong count answers equal reference + 1. Those answers are described as consistent
   with a legend-inclusive reading, not as recognition failures. They are not rescored in any confirmatory number.
5. **Supplementary Directional Shortcut Challenge (separate dataset, separate protocol).** This is a compact
   (~20–40 task), separately versioned and hashed dataset. It has mixed, mirrored and vertical flow directions,
   cases where layout and flow direction conflict, pairs that differ only in arrowheads, and count questions that
   explicitly exclude the legend. A configuration is rejected if the item 3 baselines score above chance on it. Its
   protocol (subset, hypotheses, tests, settings, freeze record) is written and committed in a new §14 **before any
   model request on it**. Its results are reported as "audit-driven supplementary", never pooled with §3. It runs
   only with quota left over after the pre-registered steps for that day, and never displaces them.
6. **Dependence and effective sample (audit M4).** The 240 test scenes come from 60 independently generated
   plants (12 per level); the 12 level-1 plants share one topology. Confirmatory tests are unchanged. H4 pairs remain
   independent units (§11b.2). As an exploratory addition, accuracy intervals are also given by a plant-cluster
   bootstrap. Prose reports "N tasks on 60 plants", not "N independent observations".
7. **Other disclosed limitations, no analysis change.** Answers are verified against the SVG. Faults injected into
   the PNG only (a reversed arrowhead, a missing pipe, swapped labels) pass every validator (audit M3).
   H4 support is largely implied by per-item accuracy (audit M1). It is reported next to a simulated "no pair-specific
   behaviour" reference, as an exploratory addition.
   The H2 level bands differ in their share of "no"/empty answers (audit M5).
8. **Chronology (audit M6).** §11b.1 (17:45:33Z) and §11b.2 (17:54:32Z) were committed after the first
   `gemini-3.5-flash-lite` sessions had started (16:00:12Z). At that time the step-1 and step-2 status counts,
   including server-error rows, were known; no answer, score or estimate had been examined. At this amendment,
   steps 1 and 2 have no non-terminal rows (74/74 and 180/180 `ok`), so the §11b.2 rule for unfinished units does
   not apply to them.
9. **Erratum to item 6 (2026-12-04, added after the baseline implementation; still no result examined).**
   The 240 test scenes come from 150 generation seeds ("plants"): 60 main scenes (one seed each), which carry the
   non-pair tasks, and 90 counterfactual pairs (two scenes per seed). "60 plants" applies only to the main scenes.
   The plant-cluster bootstrap clusters by seed, so a pair's two scenes form one cluster.
   Baseline note: on the 62 `ignore_direction`-tagged tasks, always answering "no"/"none" scores as well as the
   layout-prior reader (44/62). Direction-sensitive accuracy is therefore compared with the majority baseline, not
   with 0.5 (`evidence/shortcut_baselines_benchmark.md`).

## 12. Freeze record

(Appended per model before its first test-split request.)

### 12.1 `gemini_light` / `gemini-3.5-flash-lite` (frozen 2026-12-03T15:59:57+00:00)

Full record: `evidence/freeze/gemini_light__gemini-3.5-flash-lite.json`.
- Tier **A+B**; plan in order: `image` × `tierA_matched`, `image` × `tierA_pairs`, `text_only` × `textB`, `image` × `textB`, `image` × `levels`.
- Dev pilot 3 under these settings: 27/27 parsed, 0 truncated (`evidence/pilot_report.md`).
- settings_sha256 `939ea8ae3ea5325e983b5db34fa634295290c17578e285d4d7ec5871ea026d63`; prompt p1.0 `0c0e8e5f86e057eb3c98b0b0ccb2d6e8b107bb524387311271c68c9a8215f985`; git `fbc37dabb0d4bed7b7c08f44910ca453c913685f`.
- Settings: `{"api_key_env": "GEMINI_API_KEY", "base_url": null, "extra_body": {}, "image_tokens_estimate": null, "kind": "gemini", "max_tokens": 65536, "max_tokens_field": "max_completion_tokens", "model": "gemini-3.5-flash-lite", "output_tokens_estimate": null, "pricing": null, "temperature": null, "thinking_budget": 2048, "timeout_s": 120.0}`
- Code SHA-256:
  - `evaluate/hypotheses.py`: `a32ca365bc76c15dd7f2c5ef9afa18e3413cd1719338c9e47c6d3104a178d6fa`
  - `evaluate/parse.py`: `f504e7080c684f9b355290e45576029c3e6f65acacdf42114c242da5aa3612cd`
  - `evaluate/prompt.py`: `43ac567f737367b5a8369bdccd8559acbf8554cf81191077edb2f8fe6f52578d`
  - `evaluate/runner.py`: `6d23daac1c93a5eb30dda56200e7ed9e97c0d157a03d6390a8d34ad47e925035`
  - `evaluate/scoring.py`: `a35077a0cc72cef73e9faf5d2158d7337662b2cddfd44bc5fd0c20db08fa3908`
  - `evaluate/subsets.py`: `5111a6f25fa220a499880a9cd7d2e9c52d7e4641aefee37bb6f44a8ecb583184`
  - `metrics.py`: `c1d6633877666430e3936fcf7f4ec713b6c5045726c98ccdf8f183b51b6ec0a5`
- Benchmark hashes: public_tasks `58f1ff00062a56a6ba12e5eb79ba36c5ddd96155320b72e8e012a051328a11d5`, private_tasks `e6ceb5c4a63c1f91b16b903265a3663ffc10e31f02336645ce27923701981ec7`,
  images `733024a3c390b36cb49a73d3cce3ddfb0b65492a8ac3ec0c5381302496c55422`, scenes `a0a987cb4d9d669a07fff944c833eee24a4edc8d17cefd04c7c00b7059a629ed`.
- Subset id hashes match section 1 and `evidence/eval_subsets.txt` (tierA_matched `4503c651…`, tierA_pairs
  `b0100ada…`, textB `effa53ad…`, levels `deed733c…`).
- data_use: gemini free tier: prompts/responses may be used by Google (ADR-009).

## 13. Results

Model: `gemini-3.5-flash-lite` only (one fully evaluated model; `gemini-4-hydrogen` deferred, pilot only, no
test-split request). Cutoff analysis 2026-12-05T06:32:29Z, git `e0ae1c7`, frozen code (tag
`frozen-eval-2026-12-03`); outputs unchanged in `evidence/analysis/` with `SHA256SUMS`. Before it ran, the
pre-analysis attestation was re-hashed (23/23 files unchanged) and submitted to OpenTimestamps (06:31:47Z, local record).
Bitcoin proof completed (earliest block 978844, 06:40:48Z, after the analysis began at 06:32:29Z, so it does not independently prove the order; `docs/attestation.md`).
Independent recomputation: `docs/audit/statistical-audit-2026-12-05.md`. Interpretation, failure analysis and
limitations: `docs/technical-report.md`, `docs/failure-analysis.md`.

**Completeness.** 604 planned primary rows (H3 74, H4 180, H1 image 100, H1 text-only 100, H2 levels 150), all
terminal with status `ok` (0 `api_error`/`timeout`/`missing`/`invalid`/`truncated`/`refusal` in final rows); 47
earlier HTTP 503 attempts were retried under §11a and replaced. 64 of the 150 `levels` rows reused cached
responses for identical requests made in earlier steps (same task, image, prompt and settings). Challenge: 40/40
`ok` (2 earlier 503 attempts retried). No mock row anywhere.

### 13.1 Confirmatory (frozen `visuforge eval hypotheses`; Holm over H1–H4)

| | Estimate | 95% CI | raw p | Holm p | Verdict |
|---|---|---|---|---|---|
| H1 image vs text-only (100 shared tasks) | Δ1 = 0.33 (0.78 vs 0.45; b = 40, c = 7) | 0.202 to 0.463 | 1.1e-6 | 3.2e-6 | supported |
| H2 low (L1–2) vs high (L4–5), family-standardised | D2 = 0.292 (153 / 172 rows) | 0.215 to 0.369 | < 2e-4 (0 of 10,000 resamples ≤ 0) | < 2e-4 | supported |
| H3 control vs trap, 37 matched groups | Δ3 = 0.216 (0.865 vs 0.649; b = 10, c = 2) | 0.032 to 0.386 (Newcombe, suppl.) | 0.0386 | 0.0498 | supported (marginal) |
| H4 identical-answer rate, invariance vs sensitivity | Δ4 = 0.267 (I_inv 0.667 of 30, I_sens 0.400 of 60) | 0.048 to 0.448 (Newcombe, suppl.) | 0.0249 | 0.0498 | supported (marginal) |

H2 per level: L1 0.977 (43), L2 0.919 (111), L3 0.721 (111), L4 0.688 (93), L5 0.573 (82). The frozen code
prints the H2 bootstrap p as 0.0; with 10,000 resamples it is reported as p < 2×10⁻⁴.

**Reading the verdicts (independent audit).** H1 is a validity check: text-only accuracy (45/100) equals the
always-"no/none" answer, and the effect survives clustering by scene (56 scenes, scene-level p 2.4e-5). H3 and H4
share the last Holm step: one H3 discordant pair flipping gives raw p 0.065, and one H4 pair changing raises
their common Holm p above 0.05, so both are **supported at the margin and fragile**. H4 adds no information beyond
per-item accuracy (13.2). All verdicts are behavioural statements about one model on this benchmark.
Totals: 604 terminal primary rows = 540 distinct task × condition units answered by the API (440 image, 100
text-only) + 64 cache reuses (the `textB` ∩ `levels` tasks, byte-identical raw text). Provider calls: 591 primary
(including 47 retried 503 attempts and 2 quota-stop calls) and 42 challenge.

### 13.2 Supplementary and exploratory (no verdicts; never replace 13.1)

- **H3 without the 11 `ignore_direction` groups (§11b.3 item 2):** b = 8, c = 0 over 26 groups, Δ3 = 0.308
  (0.105 to 0.488), raw p = 0.0078. The `ignore_direction` groups alone: b = 2, c = 2, Δ3 = 0. Per operator:
  `crossing_as_junction` 6–0 of 9 (raw p = 0.031), `ignore_state` 2–0 of 17 (raw p = 0.5). The confirmatory H3
  effect therefore comes from the crossing and state groups, not from the direction groups, which (§11b.3 item 1)
  test bidirectional reading, not arrow reading.
- **H4 against a "no pair-specific behaviour" reference (§11b.3 item 7):** at the observed member accuracy
  (q = 0.762), simulated Δ4 averages 0.293 and 63% of replicates are ≥ the observed 0.267. H4's support is fully
  accounted for by per-item accuracy; it adds no evidence of pair-specific sensitivity beyond it.
- **H2 single tasks only:** D2 = 0.265 (0.160 to 0.370).
- **Plant-cluster bootstrap:** overall image accuracy 0.761 on 440 tasks from 150 plants (0.715 to 0.805).
- **Count legend scope:** 6 of 36 count answers wrong; 2 equal reference + 1, 2 equal reference − 1.

### 13.3 Directional Shortcut Challenge (§14, audit-driven supplementary)

- **S1:** 29/36 direction-sensitive tasks correct (0.806; Wilson 0.650 to 0.902; one-sided binomial vs 0.5
  p = 0.00016): above chance by the §14 rule. Best gated reader (spatial proximity) 21/36; difference +0.22.
  Exploratory seed-cluster bootstrap 0.636 to 0.923. As stated in advance (§14.3c), a reader that checks one
  arrowhead per subsystem scores 32/36, so S1 does not establish arrowhead reading in general. A per-scene best-orientation oracle scores 28/36; the
  model is above every gated reader but not distinguishable from these two (non-gated) orientation oracles.
- **S2 (descriptive):** both members correct in 6/8 reverse-query pairs, 3/4 `reorient` invariance pairs and
  1/4 `reverse_pipe` pairs (the only per-arrowhead evidence; n = 4). Largest gated reader: 7/16 pairs.
- Counts with the legend explicitly excluded: 4/4.

### 13.4 Post-evaluation reliability correction (ADR-011)

After the cutoff analysis, `scripts/compare_r1r4.sh` scored copies of every collected run with the frozen code
(`b73e92c`, matches the freeze record) and with `fix/reliability-r1-r4` (`aeabb7e`): per-task scores, H1–H4 and
challenge scoring are IDENTICAL (`evidence/analysis/r1r4_compare/`). R1–R4 were then merged. From that merge on,
`runner.py` and `scoring.py` on `main` no longer match the §12 hashes; the original experiment is reproduced
from tag `frozen-eval-2026-12-03`, and any later run needs a new freeze record.

## 14. Supplementary protocol: Directional Shortcut Challenge (2026-12-04, before any model request on it)

Audit-driven supplementary experiment (§11b.3 item 5). It is kept apart from H1–H4: never pooled, never
Holm-adjusted with them, and reported under its own heading. Written and committed before any model request on
this dataset.

- **Dataset.** `outputs/challenge_direction` from `configs/challenge_direction.toml` (ADR-010,
  `docs/challenge-direction.md`): 40 tasks, 20 images, 12 seeds. Manifest hashes: public_tasks
  `dfd035ba4468ad63d12f448640667987a5bc23563801782036ff1b1eeaa7fcb9`, private_tasks
  `c75dfd54e1b57076c0af79fe723ba6ccf89ecfcb051056f1c4b98e4454d93d39`, images
  `dc9725566bb9bb49cba03c48cb47ec791263025743d5d180d48526862a8cc6bd`, scenes
  `b3fecd4cab28c08b3847007d6e530641cd9a79285f42013dc61467138c2c61aa` (`evidence/challenge_direction/`).
  Validated (exit 0), Solver A/B and the Rust verifier agree 40/40, and it regenerates deterministically.
  Shortcut gate: every gated reader scores 0.47–0.58 on the 36 direction-sensitive tasks (`gate.json`).
- **Models and settings.** The frozen settings, prompt and code of §12 (same config `configs/eval.gemini.toml`),
  condition `image`, subset `all` (40 tasks). There is no separate pilot: the prompt and settings are those already
  piloted (pilot 3); only the dataset differs. A per-model freeze record goes to
  `evidence/freeze/challenge_direction/` before the first request.
- **Order and quota.** A model is run on this set only after its pre-registered steps scheduled for that day have
  finished, using leftover free-tier quota. It never displaces a pre-registered step. `gemini-3.5-flash-lite`
  first; `gemini-4-hydrogen` only after its tier A steps are complete. Retry protocol as in §11a. A run with
  non-terminal rows is reported as incomplete, with its status counts and no S1 verdict.
- **S1 (primary supplementary).** Accuracy on the 36 direction-sensitive (graph-family) tasks, with any non-`ok`
  status counted wrong. One-sided exact binomial test against 0.5 at α = 0.05: "above chance" requires ≥ 24/36
  (P = 0.033). The Wilson interval is reported next to the best gated reader (spatial proximity, 21/36). Exactly
  one test per model, with no multiplicity adjustment across models; a statement such as "beats shortcuts" needs
  S1 above chance.
- **S2 (descriptive).** Pairs with both members correct: 8 reverse-query pairs (A→B and B→A on one image),
  4 `reverse_pipe` sensitivity pairs (only one arrowhead differs) and 4 `reorient` invariance pairs. Each is
  compared with the readers' both-correct counts on the 16 pairs (largest gated: 6 of 16).
- **Descriptive only.** Per-family accuracy; legend-scoped count accuracy (4 tasks); behavioural agreement with
  each gated reader on yes/no tasks. Agreement is never read as evidence of a model's internal strategy.
- **Power, stated in advance.** n = 36 gives a Wilson half-width of about ±0.16. S1 can detect only large
  departures from chance. A non-significant S1 is "not distinguishable from shortcut readers", not "uses
  shortcuts".
- **Analysis.** `scripts/challenge_analysis.py RUN_DIR`, committed with this section and checked on a mock run
  only. Results are examined no earlier than the 2026-12-05 cutoff, together with the main analysis, and reported
  as "audit-driven supplementary".
- **Freeze 14.1** `gemini_light` / `gemini-3.5-flash-lite` on the challenge:
  `evidence/freeze/challenge_direction/gemini_light__gemini-3.5-flash-lite.json`, tier `S`, plan `image:all`
  (40 tasks, id hash `6030a8dc12e095dfa69a37530bfffc222e34a87b57e31f756466d93a0e2e31b8`). Settings, prompt and code
  hashes are identical to §12.1.
- **Erratum 14.2 (2026-12-04, before any model request on the challenge).** In S2, the largest gated reader's
  both-correct count is **7 of 16** (spatial proximity), not 6; 6 is the dominant-arrow reader
  (`evidence/challenge_direction/gate.json`). The analysis script reads these counts from the gate, so nothing
  else changes.
- **Addition 14.3 (2026-12-04, after the final judge review; before any model request on the challenge).** These
  are exploratory additions; S1's test and rule are unchanged.
  (a) The 36 items cluster within 12 generation seeds, and 4 main scenes carry 24 of the 40 tasks. S1's binomial
  test assumes independent items, so a seed-cluster bootstrap interval (10,000 resamples, RNG seed 0) is reported
  next to it.
  (b) Accuracy is also reported as a difference from the best gated reader (21/36), not only against 0.5.
  (c) What S1 cannot show: a reader that checks one arrowhead per subsystem scores 32/36 (`gate.json`,
  `per_band_orientation_oracle`). An S1 result above chance is therefore consistent with checking one arrow per
  subsystem and does not establish arrowhead reading in general. The 4 `reverse_pipe` pairs, where only one
  arrowhead differs, are the only direct per-arrowhead evidence, and with n = 4 they are descriptive.
- **Note 14.4 (2026-12-04, before any result was examined).** `scripts/cutoff_analysis.sh` now also runs the §14
  analysis. Each challenge run is first checked against its own freeze record (settings, model, prompt and the `all`
  subset hash); the script then writes `<provider>.challenge.json` and passes the run to the dashboard. The full
  script was rehearsed offline on mock runs with mock freeze records, end to end. The collected `gemini_light` runs
  were checked against their freeze records using manifests only: all 5 steps and the challenge run are consistent.
