# Audit: research methodology and evaluation scoring

Independent adversarial audit, 2026-12-03, before any real model evaluation. Scope: `docs/semantics.md`,
`docs/methodology.md`, `docs/limitations.md`, `src/visuforge/evaluate/**`, `src/visuforge/metrics.py`,
`src/visuforge/tasks.py` (matched trap-control design), `src/visuforge/questions.py`,
`src/visuforge/validate/dataset.py`, and the frozen benchmark `outputs/benchmark` (509 tasks, 240 scenes, all
`split = test`). No code, tests, configs or other docs were changed. No network or API calls were made.

Analysis scripts (not part of the repo) live in the session scratchpad (`audit_method/a1.py` to `a5.py`). Each
finding gives enough detail to reproduce it with a few lines of Python over `outputs/benchmark/private/`.

Severity scale: **critical** = would invalidate a headline or confirmatory claim; **major** = would bias a
reported number or make a pre-registered test misleading, fix before the test run; **minor** = clarity,
robustness or a small bias.

## Summary

| # | Finding | Severity |
|---|---|---|
| 1 | Pre-registration (`methodology.md`, `limitations.md`) describes a different benchmark (447 tasks, flow 52/52, other trap counts) and an H3 design that is no longer the code's confirmatory H3 | critical |
| 2 | Default `max_tokens = 1024` counts reasoning/thinking tokens on Gemini 2.5+/OpenAI reasoning models; truncation is scored `invalid` (wrong) and cached as terminal | major |
| 3 | Run identity and cache key ignore settings (max_tokens, temperature, extra_body); resuming with changed settings mixes regimes silently | major |
| 4 | `route_gates` and `bottleneck` "traps" all have misread answer `None` (question ill-posed under the misreading), not a wrong answer | major |
| 5 | Matched groups: per-operator n = 16/11/11, so exact McNemar can detect only very large effects; trap members systematically carry more tags; reach_set traps are mostly empty answers; isolation trap gates sit nearer the source | major |
| 6 | Bottleneck is solvable by "the open valve on any flowing path" (19/19); 6/19 scenes have only one open valve | major (family is descriptive only) |
| 7 | Parser mis-normalisations that flip correctness (hedged FINAL lines, "No other tanks", "Yes, …", tanks inside a route, placeholder echo) | major |
| 8 | H4's second comparison is near-tautological and no test statistic is specified | major |
| 9 | Cluster bootstrap treats the two members of a counterfactual pair as independent clusters | minor |
| 10 | Family mix and answer distributions vary by level (confounds H2) | minor |
| 11 | Hallucination metric cannot see instrument tags or malformed labels; non-label tokens are silently dropped | minor |
| 12 | H1 is near-guaranteed: text-only ceiling is about 0.39 by construction | minor |
| 13 | Provider parity details (image order, Gemini temperature 0, refusals, free-tier data use) | minor |
| 14 | CLI subset runs only via `--limit` (first N by task_id) which splits matched groups and pairs | minor |
| 15 | Checks that passed (no leakage found, formulas correct) | — |

Recommended free-tier Gemini plan: section 16.

---

## 1. Pre-registration is stale and contradicts the code's H3 (critical)

**Evidence.** `docs/methodology.md` and `docs/limitations.md` state 447 tasks, flow references 52 `yes` / 52 `no`,
"flow majority baseline is 0.5", trap/control counts reach_set 95/16, isolation 69/39, route_gates 18/37,
bottleneck 3/16, and 51 flow traps vs 53 controls. The benchmark now has:

| Quantity | Docs | Benchmark (`private/tasks.jsonl`) |
|---|---|---|
| tasks | 447 | 509 |
| flow yes / no | 52 / 52 | 60 / 71 (always-`no` = 0.542) |
| flow trap / control | 51 / 53 | 70 / 61 (60 `yes`, 1 `no` untagged) |
| reach_set trap / control | 95 / 16 | 104 / 24 |
| isolation trap / control | 69 / 39 | 77 / 46 |
| route_gates trap / control | 18 / 37 | 12 / 40 |
| bottleneck trap / control | 3 / 16 | 4 / 15 |
| pairs | reach 30, iso 30, flow 27, route 3 | 90 pairs: flow 27, reach 30, iso 30, route 3 (180 rows) |

H3 in `methodology.md` defines the confirmatory test as unmatched trap-vs-control per family on
`trap_metrics.by_family` (reach_set, isolation, route_gates, bottleneck). `metrics.matched_trap_metrics`'s docstring
calls the new within-scene matched pairs "Confirmatory H3". Two different confirmatory analyses are now
described, and neither document says which one is primary. The methodology also says pre-registered
hypotheses were "fixed before any real model run", so changing them now is still legitimate, but it must be
done explicitly and before the run.

**Fix.** Before any test run: regenerate every count in `methodology.md`, `limitations.md`, `dataset.md` from
the frozen benchmark and record the benchmark hashes. Choose **one** confirmatory H3. Recommended: the matched
McNemar test pooled over operators, stratified by operator (see 5). Keep the unmatched per-family contrast as
exploratory. Record the change in `docs/decisions.md`.

## 2. Token budget truncates thinking models; truncation scored as wrong and cached (major)

**Evidence.** `configs/eval.example.toml` sets `max_tokens = 1024` for every provider. `GeminiProvider` sends
it as `generationConfig.maxOutputTokens` without `thinkingConfig`. On Gemini 2.5+/3 models with thinking on by
default, thinking tokens count against `maxOutputTokens`. OpenAI's `max_completion_tokens` also includes
reasoning tokens. A response cut off before `FINAL:` becomes `status = invalid`
(`runner.py`: `parse_response` returns invalid). `invalid` is in `TERMINAL`, so it is cached and never retried,
and strict accuracy counts it as wrong. `finish_reason` is stored, but no metric separates truncations from
format failures. Anthropic models without extended thinking are not affected. The result is a
provider-dependent penalty in model-vs-model comparisons, and in H1 because image prompts produce longer
reasoning.

**Reproduction.** Inspect `GeminiProvider.build_request`: the body contains only `maxOutputTokens` and
`temperature`. Run a 10-task dev pilot with a thinking Gemini model and count `finish_reason == "MAX_TOKENS"`.

**Fix.** (a) Add a `truncated` status (finish_reason in {`MAX_TOKENS`, `length`, `max_tokens`} and no FINAL
line), exclude it from `TERMINAL` or report it separately. Keep it in the strict denominator, but report its rate
per run. (b) Fix the reasoning regime per provider explicitly: Gemini `thinkingConfig.thinkingBudget`
(or `thinkingLevel`) through `extra_body`, OpenAI `reasoning_effort`. Set `max_tokens` large enough
(≥ 4096–8192) that the dev pilot shows < 1 % truncation. Record these settings in the results table.
(c) Do not compare "thinking" and "non-thinking" models as if they were equal settings. Report the regime next
to each model.

## 3. Settings are not part of run identity or cache key (major)

**Evidence.** `runner.cache_key` = sha(provider name, model, PROMPT_VERSION, condition, task_id, image sha).
`identity` (the resume clash check) has the same fields plus the dataset hash, but not `max_tokens`,
`temperature`, `extra_body` or the thinking budget. `manifest["settings"]` is **overwritten** on every session.
If a run is restarted with a larger `max_tokens` after seeing truncations, (i) cached truncated rows are
reused, and (ii) the manifest then claims the new settings for rows produced under the old ones.

**Fix.** Include `provider_cfg.public_settings()` (or its hash) in both `identity` and `cache_key`. Keep the
settings per session in `manifest["sessions"]`.

## 4. Route and bottleneck "traps" never have a concrete misread answer (major)

**Evidence.** In `tasks.enumerate_candidates`, a tag is added when `ma != c.answer`. For route and bottleneck,
`primary.solve` returns `None` when the misread graph has no unique route or bottleneck. Benchmark:

- route_gates: all 20 trap tags (crossing_as_junction 11, ignore_state 6, ignore_direction 3) have misread answer `None`.
- bottleneck: all 6 trap tags (crossing 3, ignore_state 3) have misread answer `None`.

So for these families "trap" means "under misreading M the question's premise ('exactly one route' or 'exactly one
valve') would be false". It does not mean "M produces a specific wrong answer". The mechanism differs from
flow, reach_set and isolation. Misreading attribution (`_misread_matches`) can never fire for them. Yet
`methodology.md` lists route_gates and bottleneck among the confirmatory H3 families.

**Fix.** Either drop route_gates and bottleneck from confirmatory H3, or define their trap as a separate type
(`premise_break:M`). Document that route/bottleneck traps measure premise robustness, not answer
substitution.

## 5. Matched trap-control design: validity and power (major)

**Composition.** 38 groups (76 rows; no overlap with pairs). By operator: ignore_state 16 (isolation 13,
reach 3), ignore_direction 11 (flow 5, reach 3, isolation 3), crossing_as_junction 11 (flow 6, isolation 4,
route 1). By level: L1 4, L2 5, L3 8, L4 9, L5 12. Every group shares scene, image and family, by validation
(`validate/dataset.py` re-solves and checks the flip, the non-flip and the tag subset).

**What is well matched.**

- Answer size: equal in 32/38 groups (trap larger in 2, smaller in 4). The reference is identical in 26/38.
- Same source tank in 30/38 groups. The 8 exceptions include all 6 reach_set groups, which is unavoidable: there
  is one reach_set question per source.
- Flow: all 11 groups are `no`/`no`, so the yes/no confound is removed.
- Mean undirected hop distance from source to targets: trap 6.22 vs control 5.81 (n = 27 groups with a
  target; trap larger 6, equal 16, smaller 5).
- Source out-degree is identical in every group. The number of raw-reachable nodes is equal in 30/38 groups.

**Systematic differences other than the operator.**

1. **Tag load.** By construction (`control.traps ⊆ trap.traps − {M}`), the trap carries strictly more tags in
   38/38 groups (mean 1.50 vs 0.39). In 4/38 groups the control's tags are a strict subset of the trap's other
   tags. Example: an isolation crossing group where the trap is also an ignore_state trap and the control is
   untagged. In those 4 groups the contrast mixes two operators.
2. **Reach_set answer emptiness.** Trap reference is empty in 5/6 groups, control empty in 1/6. A model biased
   towards "none" scores better on traps, which works *against* finding a trap effect. A model that lists
   many tanks shows an inflated effect. With only 6 groups this is small in the pooled test but not negligible.
3. **Isolation gate position.** In 17/20 isolation groups the trap's gate is closer to the source than the
   control's (mean undirected distance 2.15 vs 4.15; equal in 2, farther in 1). This follows from the operator:
   an ignore_state bypass around the gate typically starts near the source. Gate position is a visual and
   search-length difference that is not the operator.
4. **Isolation identical answers.** 14/20 isolation groups have the same reference for trap and control, and
   only the gate differs. A model that ignores the gate and answers "everything downstream" gets both right or
   both wrong, so these groups contribute few discordant pairs. This is good for validity but costs power.

**Power (exact McNemar, two-sided α = .05, power .8; computed by enumeration).** At least 6 discordant pairs,
all in one direction, are needed for p < .05 (6–0 gives p = .031; 5–0 gives p = .0625).

| groups N | minimal detectable p10 − p01 (p01 = 0) | (p01 = .05) | (p01 = .10) |
|---|---|---|---|
| 11 (crossing, direction) | 0.63 | 0.73 | not reachable |
| 16 (ignore_state) | 0.45 | 0.55 | 0.64 |
| 38 (pooled) | 0.21 | 0.29 | 0.34 |
| 60 | 0.13 | 0.21 | 0.25 |
| 100 | 0.08 | 0.15 | 0.18 |

p10 = P(control right, trap wrong), p01 = the reverse. Per-operator tests cannot detect plausible effects
(10–25 points). Only the pooled 38-group test is a realistic confirmatory test, and even that needs an error
gap of about 25 points.

**Edge cases in `matched_trap_metrics`.** An errored member (`api_error`/`timeout`/`invalid`) counts as wrong, so
it can create a discordant pair. This is unbiased only if errors are independent of role. Incomplete groups
are counted but excluded, which is correct. Hand check: b = 6, c = 0 gives p = 0.03125; b = 10, c = 3 gives
p = 0.0923. `mcnemar_exact` returns these values.

**Recommendations.**
- Make the pooled matched McNemar (all 38 groups) the single confirmatory H3. Use a stratified variant
  (Mantel–Haenszel or a conditional exact test stratified by operator) or plain pooling, fixed in advance.
  Per operator and per family remain exploratory.
- Report a sensitivity analysis restricted to groups where both members are `ok`.
- For v2: raise matched groups to ≥ 60 by allowing up to 2 groups per scene, or by matched slots on pair scenes.
  Require `control.traps == trap.traps − {M}` (exact, not subset). Balance reach_set empty/non-empty between
  roles. For isolation, prefer controls whose gate is at the same hop distance from the source.

## 6. Bottleneck reduces to "name the valve on a flowing path" (major, descriptive family)

**Evidence** (`a2.py`, using `private/scenes/*.json`). For all 19 bottleneck tasks, the shortest flowing path from
source to destination has **exactly one valve**, and that valve is the answer (19/19). In 6/19 scenes the scene
has only one open valve, so "the only open valve" is correct on 6/6 of those. "The open valve nearest the
source" (Euclidean) is correct on 14/19 (0.74). Uniform choice among the scene's open valves has expected
accuracy 0.50. No cut or dominator reasoning is needed: the "exactly one valve, if closed, would stop all flow"
property is never tested against a path with several valves.

**Fix.** Report bottleneck as recognition of an open valve on a path, not as a cut task, and keep it out of any
claim about reasoning depth. For v2, require the shortest flowing path to contain ≥ 2 open valves, at least
one of which is bypassed. Also report the "nearest open valve" and "only open valve" baselines next to
bottleneck accuracy.

## 7. Parser mis-normalisations (major)

Probed `parse_response` with 70 constructed outputs (`a4.py`). Behaviour that is fine: markdown bold
around the line or the value, backticks, quotes, trailing period, `final answer:`, `- FINAL:`, `> FINAL:`,
lowercase labels (`tk-123` → `TK-123`), duplicate labels in sets (deduplicated), `none`/`None.`/`nothing.`/`No tanks`,
`FINAL:no`, trailing text on later lines, Gemini `thought` parts (filtered in the provider), and multiple
FINAL lines (the last one wins).

Mis-normalisations that would change correctness:

| Output | Type | Parsed | Problem |
|---|---|---|---|
| `FINAL: none (TK-123 is blocked)` | label_set | `["TK-123"]` | intended "none" becomes a non-empty set: **flips a correct answer to wrong** |
| `FINAL: TK-123, TK-456 (not TK-789)` | label_set | 3 labels | negated label counted: flips correct to wrong |
| `FINAL: TK-111 → XV-123 → P-456 → TK-222` | label_seq | includes tanks | route listed with its endpoint tanks is scored wrong. The question asks for valves and pumps, but including the endpoints is a natural reading. Note that `TK-1 -> …` (non-3-digit) is accepted because those tokens are dropped |
| `FINAL: XV-123 (the valve after P-456)` | label | invalid | two labels → invalid; correct answer scored wrong |
| `FINAL: No other tanks`, `FINAL: no tank`, `FINAL: none of them`, `FINAL: no tanks would lose supply` | label_set | invalid | common phrasings for an empty answer; reference is empty in 46/128 reach_set and 59/123 isolation tasks |
| `FINAL: No, it cannot` / `FINAL: Yes, material can flow` / `FINAL: yes (via XV-101)` | bool | invalid | leading yes/no not taken |
| `FINAL: 3 valves`, `FINAL: three` | int | invalid | unit word or number word |
| `FINAL: none\n\nFINAL: <answer>` | label_set | invalid | an echoed template line overrides the real answer |
| `FINAL: TK-123, TK-12` / `FINAL: TK-123, PI-456` | label_set | `["TK-123"]` | malformed or instrument labels silently dropped, so a **wrong answer can be scored correct** |
| `FINAL: TK–123` (en dash), `TK‑123` (U+2011), `TK 123` | label_set | invalid | documented, but cheap to normalise |
| `FINAL：yes` (full-width colon), `FINAL - yes`, `The answer is FINAL: yes` (not at line start) | any | invalid | FINAL not recognised |
| `**Final answer:**\n\nyes` | bool | invalid | answer on the next line |
| `I cannot answer without the diagram. FINAL: no` (one line) | bool | refusal | inline FINAL plus refusal wording becomes a refusal, although an answer was given |

The direction of these errors depends on the model's style, so they bias model-vs-model comparisons, not just
absolute accuracy.

**Fix (needs a parser version bump, recorded in the run manifest).**
- bool: accept a leading `yes|no|true|false` token followed by punctuation or text.
- label_set: if the stripped value *starts with* a none-word (`none`, `no tanks`, `no other tanks`, `nothing`, `∅`,
  `-`), treat it as empty only when no label follows. Otherwise mark it `ambiguous` (invalid) rather than
  extracting labels. Mark sets with negation words (`not`, `except`, `excluding`) before a label as `ambiguous`.
- label_seq: drop `TK-` labels before comparing (the question asks only for valves and pumps), or say "do not
  include tanks" in the question.
- label: if one label is followed by a parenthetical, take the first label.
- Ignore FINAL lines whose value is `<answer>`. Normalise Unicode dashes (U+2010–2015, U+2212) and full-width
  colons. Accept `TK 123` → `TK-123`. Count tokens matching `[A-Z]{1,3}-?\d+` that are not valid labels as
  `invalid_tokens` instead of silently dropping them.
- int: accept `^\d+\b` followed by a unit word.
- Freeze the parser before the run and **re-score from `raw_text`** (already stored) so that parser fixes never
  need new API calls. Report `invalid` rates per model and family.

## 8. H4 is partly tautological and has no test (major)

H4: "both-correct rate is lower than the squared single-item accuracy ... and lower than the model's overall
image accuracy". Both-correct ≤ min(acc_base, acc_variant) for every model, so the second clause holds
whenever pair members are not much easier than the rest. It is near-guaranteed and not informative. The first
clause compares against p_base × p_variant (not "squared accuracy" when the two differ) but specifies no
statistic. Note also that `chance_both_correct` is `null` on this benchmark, because sensitivity pairs mix
flow (23 pairs), reach_set (21) and isolation (16); it is 0.25 only when all pairs are bool.

**Fix.** Pre-register: H4 statistic = observed both-correct − Σ p_base·p_variant / n (or the stricter
"invariant-answer rate": share of sensitivity pairs where the model gives the **same** parsed answer although
the reference changed). Use a pair-level bootstrap CI and a one-sided test. Drop the "overall accuracy"
comparison. Report flow pairs separately with chance 0.25.

## 9. Cluster bootstrap ignores pair structure (minor)

Each of the 180 pair rows is on its own scene (`tasks per scene` = 1 for 180 scenes). Base and variant have
different `scene_id`s although they share the same graph (sensitivity) or layout (invariance). The
scene-cluster bootstrap and `compare_runs` therefore treat them as independent, so overall CIs are slightly too
narrow. **Fix.** Cluster key = `pair_id` for pair rows (or the base scene id), `scene_id` otherwise.

## 10. Level confounds for H2 (minor)

- Family mix per level differs. Bottleneck: L1 0, L2 7, L3 2, L4 1, L5 9. route_gates: L4 6 vs L5 14. Isolation:
  L5 13 vs L3 34. L1 has 56 tasks (no pair scenes), L2–L5 106–121.
- Answer distributions differ by level. Isolation empty share is L3 25/34 = 74 % vs L5 2/13 = 15 %. Flow L4 is
  20 `no` / 9 `yes`. Route mean length L4 3.0 vs L5 1.29.
- Matched groups and pairs concentrate at L4–L5.

A raw L1–L2 vs L4–L5 difference can therefore come from family and answer composition, not structural
complexity. **Fix.** For H2, use a family-standardised difference: the mean of per-family accuracy differences
weighted by pooled family counts, with a scene-cluster bootstrap. Alternatively, run a logistic regression with
family fixed effects and level as ordinal. Exclude bottleneck (missing at L1).

## 11. Hallucination metric (minor)

`LABEL_RE` only matches `TK|XV|P-\d{3}`. Instrument tags (`PI-123` …) and malformed labels (`TK-12`, `TK-1234`)
are never extracted. So (a) the statement "instrument tags count as present" (`limitations.md`,
`methodology.md`) is moot: they cannot be counted at all. (b) A model that names an instrument or a wrong-type
token in a tank list is neither flagged nor penalised, and may be scored correct (see 7). A valve label named
in a tank list (`reach_set`) is in the scene, so it is not counted as a hallucination either. It is still scored
wrong. **Fix.** Extract all `[A-Z]{1,3}[-–‑ ]?\d{2,4}` tokens for the hallucination metric. Report
"absent from scene" and "wrong type for question" separately. Correct the docs.

## 12. H1 is weakly informative (minor)

In `text_only` the model never sees non-question labels. Its accuracy is bounded by answering
`no`/`none`: flow 71/131, reach_set 46/128, isolation 59/123, count ≤ per-target mode 24/56 (unknowable without
the dataset), route_gates 0/52 (no answer is empty), bottleneck 0/19. The upper bound is about 200/509 = 0.39.
H1 (image > text) is near-certain for any model above chance and says little. **Fix.** Keep H1, but also report
per-family "image − text_only" for flow, reach_set and isolation only (where text has a non-zero ceiling), and
compare text_only with the majority baseline to quantify answer-prior exploitation.

## 13. Provider parity (minor)

- No tools, search or grounding are sent to Gemini (`contents`, `systemInstruction`, `generationConfig` only),
  unless someone puts them in `extra_body`. Confirmed: no `tools` key anywhere in the provider code.
- OpenAI places the text **before** the image. Anthropic and Gemini place the image first. This is minor, but
  it is an uncontrolled difference.
- `temperature = 0.0` for Gemini: Google's guidance for Gemini 3 models is to keep the default temperature
  (1.0), because lower values can cause looping or degraded reasoning. Decide the setting from the dev pilot and
  record it. Temperature 0 is not deterministic on any of the three APIs, and one run per model is planned
  (already in limitations).
- Gemini `refused` requires a block reason and empty text. A `SAFETY` finish with partial text becomes `invalid`.
  This is rare here and acceptable, but report finish reasons.
- Free-tier Gemini: under Google's free-tier terms, prompts may be used to improve products, so benchmark images
  and questions could enter training data (contamination for future runs). State this in `disclosure.md` or
  use a paid tier for the final run.
- Providers may resize images server-side (documented). Record `input_tokens` per provider as a proxy.

## 14. Subsets via CLI split groups (minor)

`evaluate()` accepts `task_filter`, but `evaluate/cli.py` exposes only `--limit`, which takes the first N
task_ids. Task_ids are hashes, so this is a pseudo-random subset, but matched groups and pairs are split.
`matched_trap_metrics` then reports them as `incomplete`, and `pair_metrics` drops them silently (it does not
count incomplete pairs). **Fix.** Add `--task-ids FILE` to the CLI and add an `incomplete` count to
`pair_metrics`.

## 15. Checks that passed

- **No answer leakage in public fields.** Public records have exactly {task_id, image, question,
  answer_format}. task_id = sha256(scene|spec)[:12]. Image file name = PNG sha256 prefix. `answer_format` is
  constant per family. Public order is by task_id (a hash), so it is unrelated to answers. `answer_format` for
  bottleneck contains the example `XV-123`. That label exists in 2 scenes but in no task, and it is never an
  answer.
- **Label-number cue.** "yes iff src# < dst#" scores 54/131 on flow (the inverse scores 77/131 = 0.59;
  two-sided binomial p = 0.054 vs 0.5, uncorrected over the several cues tried). This is consistent with chance
  for random labels. Treat it as noise, but report it next to flow accuracy.
- **Trivial strategies** (per family, the accuracy of the strategy):

  | Strategy | Accuracy |
  |---|---|
  | flow: always `no` | 71/131 = 0.542 |
  | flow: always `yes` | 60/131 = 0.458 |
  | flow: "yes iff directed path ignoring valve/pump state" | 81/131 = 0.618 |
  | flow: "yes iff same drawn component" | 69/131 = 0.527 |
  | reach_set: `none` | 46/128 = 0.359 |
  | reach_set: all other tanks | 9/128 = 0.070 |
  | reach_set: all tanks in the same drawn component | 24/128 = 0.188 |
  | isolation: `none` | 59/123 = 0.480 |
  | isolation: all other tanks | 1/123 |
  | isolation: "none iff the gate is not downstream of the source" | 113/123 = 0.919 (a correct sub-step, not a leak) |
  | route_gates: `none` | 0/52 |
  | count: global mode (3) | 13/56 = 0.232; per-target mode 24/56 = 0.429 (needs dataset knowledge) |
  | bottleneck | see 6 |

  `chance_baselines` computes the majority baseline from the data, so the metric is correct (0.542 for flow).
  Only the docs are stale (finding 1). The "ignore state" flow heuristic at 0.618 is the number a model reading
  arrows but not valve fills would get. Report it as a reference line.
- **Statistics.** `wilson_ci(0, 10)` = [0, 0.2775] (correct). `mcnemar_exact` matches the two-sided exact
  binomial (b = 5, c = 0 gives 0.0625). The bootstrap resamples whole clusters with a fixed seed. Strict
  accuracy uses n = planned tasks, and `missing` rows are created for planned tasks without a response.
  `correct` requires `status == ok`.
- **Prompt vs semantics.** SYSTEM rules 1–6 match R1–R7 of `docs/semantics.md` (R3 "every component before B passes
  flow" is stated). The prompt is versioned and hashed. text_only never attaches the image.

## 16. Free-tier Gemini sample plan (about 100–500 requests per day per model)

Assumptions: one image run counts 1 request per task (more with retries; 429s may not count). Deadline
2026-12-06 leaves about 3 days. Fix the parser and token budget (findings 2, 3, 7) first, and run the dev pilot
(30 dev tasks) on day 0.

**Tier A, confirmatory core: 256 tasks per model, image condition.**
- All 38 matched groups (76 rows) → H3 pooled McNemar (detectable gap about 0.21–0.29).
- All 60 sensitivity pairs (120 rows) → H4 (reformulated as in 8).
- All 30 invariance pairs (60 rows) → exploratory consistency.

**Tier B, H1 and H2: about 150 more tasks.**
- text_only on a seeded stratified sample of 100 Tier A + Tier B tasks, restricted to flow, reach_set and
  isolation. Image accuracy minus 0.39 ceiling should give a gap far beyond the MDE at n = 100 (about 0.15).
- For H2 add every L1 single (48 non-matched L1 tasks) and a stratified sample of L2 and L4–L5 singles, so that
  L1–L2 vs L4–L5 each have ≥ 100 tasks with comparable family mix. Tier A is L2–L5 heavy.

**Tier C, if quota remains.** The rest of the 509 for full per-family tables.

At 250 requests per day, Tiers A and B for one model take 2 days. At 100 per day, run Tier A only and pre-register
H1 and H2 as exploratory for Gemini. **Confirmatory with Tier A + B:** H1, H3 (pooled matched, one test), H4.
H2 is confirmatory only if the L1–L2 and L4–L5 strata both reach ≥ 100 tasks. **Exploratory:** per-operator
and per-family traps, bottleneck, route_gates, invariance, hallucination, attribution, the flow trap contrast.
Use Holm across the confirmatory tests actually run, and state the subset ids (hash of the id list) in
`methodology.md` before the first request.
