# Independent statistical audit of the 2026-12-05 cutoff analysis (`gemini-3.5-flash-lite`)

| | |
|---|---|
| Date | 2026-12-05 |
| Scope | `evidence/analysis/gemini_light.{hypotheses,supplementary,challenge}.json` (SHA256SUMS verified: all 17 files OK) against the raw runs in `outputs/runs/test/gemini_light/step1..5_*`, `outputs/runs/supp/gemini_light/challenge_direction_image`, `outputs/benchmark`, `outputs/challenge_direction`, `evidence/challenge_direction/gate.json` |
| Protocol | `docs/methodology.md` §3, §5–7, §11a–11b.3, §12, §14 |
| Method | Independent scripts (system Python 3 + numpy 1.26 / scipy 1.15, not the project's `uv` env). Nothing from `visuforge.evaluate.*` or `visuforge.metrics` was imported. `metrics.cluster_id`, `bootstrap_ci` and `hypotheses.h1/h2` were read only to learn the cluster and bootstrap definitions; answer parsing, scoring, McNemar, Fisher, Wilson, Newcombe, Holm, the H2 and H1 bootstraps, S1/S2 and the H4 null simulation were re-implemented. |
| Scripts | outside the repo, in the auditor's session scratchpad (`audit/`: `load.py`, `myparse.py`, `rescore.py`, `denom.py`, `st.py`, `hyp.py`, `h4sim.py`, `chal.py`) |
| Constraints kept | No API or network call. No repo file other than this one created or modified. Nothing committed. |

**Bottom line.** Every headline number in the three output files reproduces exactly (bootstrap intervals agree to
≈0.001). No row-level scoring disagreement in 644 terminal rows. All four confirmatory verdicts follow correctly from
the frozen decision rule. The findings are about interpretation, not arithmetic: H3 and H4 are each one pair away
from losing support, the two verdicts are coupled through Holm, and H4's effect is what item accuracy alone
predicts.

## 1. Reported vs recomputed

### 1.1 Denominators and statuses

The final row per `task_id` is the last line in `responses.jsonl`. No terminal row was ever superseded. Every
superseded line is an `api_error`.

| Unit | Planned (manifest) | Response lines | Superseded `api_error` lines | Final rows | Final statuses | Cached reuse | Provider calls (Σ sessions) | Subset id hash = pre-registered |
|---|---|---|---|---|---|---|---|---|
| step1 image tierA_matched | 74 | 89 | 15 | 74 | 74 ok | 0 | 89 | yes (`4503c651…`) |
| step2 image tierA_pairs | 180 | 201 | 21 | 180 | 180 ok | 0 | 203 (one row has `attempts`=3) | yes (`b0100ada…`) |
| step3 text_only textB | 100 | 100 | 0 | 100 | 100 ok | 0 | 100 | yes (`effa53ad…`) |
| step4 image textB | 100 | 105 | 5 | 100 | 100 ok | 0 | 107 (2 calls without a row: quota stops logged as `quota_exhausted`) | yes (`effa53ad…`) |
| step5 image levels | 150 | 156 | 6 | 150 | 150 ok | **64** | 92 | yes (`deed733c…`) |
| **Primary total** | 604 | 651 | 47 | **604** | 604 ok; 0 invalid / truncated / refusal / timeout / missing | 64 | **591** | |
| challenge image all | 40 | 42 | 2 | **40** | 40 ok | 0 | 42 | yes (`6030a8dc…`) |

- 604 terminal primary rows cover 540 distinct task × condition units: 440 image tasks (74 + 180 + 100 + 150 − 64)
  and 100 text-only tasks. The 64 step-5 cache reuses are exactly textB ∩ levels. Their `raw_text` is byte-identical
  to the step-4 rows, so merging cannot produce conflicting answers. tierA does not overlap textB or levels.
- Unique API attempts: 591 primary plus 42 challenge. The difference to 604 terminal rows is 47 `api_error` lines +
  2 unrecorded quota-stop calls + 2 extra in-row attempts − 64 cached rows.
- All runs carry `settings_sha256` `939ea8ae…`, equal to the freeze record. `model_reported` is
  `gemini-3.5-flash-lite` on every final row (limitation m7: a single served model id).
- Non-terminal rows at analysis time: **0** in every unit. The §11b.2 rule for unfinished units never applies, and
  the "terminal rows only" supplementary analysis is necessarily identical to the confirmatory one.
- Freeze precedes the first test request (15:59:57Z vs 16:00:20Z on 2026-12-03). §14 was committed at
  2026-12-04T08:01Z, before the first challenge request (12:26Z). No commit touched `src/visuforge/evaluate/` or
  `metrics.py` between the freeze (`fbc37da`) and the analysis commit (`e0ae1c7`). At `e0ae1c7`, `scoring.py` and
  `runner.py` have the frozen hashes (`a35077a0…`, `6d23daac…`).

### 1.2 Scoring (row by row)

My parser follows only the written rules: the last `FINAL:` marker wins; markdown and full-width colons are
stripped; `yes`/`no` with trailing text is accepted unless the other polarity also appears; integers;
`none`-prefixed answers give an empty set; label regex; set equality for `label_set`; ordered gate list without
endpoint tanks for `label_seq`.

- 644 final rows (604 primary + 40 challenge): **0 disagreements** with `scored.jsonl` in status, parsed value or
  correctness. `responses.jsonl` `parsed`/`status` also equal `scored.jsonl` on every row.
- 13 replies contain two `FINAL` markers (7 step2, 2 step4, 3 step5, 1 challenge). Last-wins is applied
  consistently.
- None of the known parser edge cases in `docs/limitations.md` (`N/A`, `None except …`, `3-4`, `Yes, … no …`)
  occurs. Every final line has one of 18 clean shapes (`FINAL: none`, `FINAL: TK-###, …`, `FINAL: yes`, …).
- Correct counts: step1 56/74, step2 127/180, step3 45/100, step4 78/100, step5 128/150, challenge 33/40 (identical
  to the frozen scoring).

### 1.3 Confirmatory hypotheses

| Quantity | Reported | Recomputed | Agree |
|---|---|---|---|
| H1 \|S1\|, terminal in both | 100, 100 | 100, 100 | yes |
| H1 acc image / text_only | 0.78 / 0.45 | 78/100 / 45/100 | yes |
| H1 b / c | 40 / 7 | 40 / 7 | yes |
| H1 Δ1 | 0.33 | 0.33 | yes |
| H1 exact McNemar p | 1.0709e-06 | 1.0709e-06 | yes |
| H1 95% CI (scene-cluster bootstrap, 2000) | 0.2019–0.4632 | 0.2019–0.4632 (same definition); 0.2041–0.4625 (10,000, other RNG seed) | yes |
| H2 band n (low / high) | 153 / 172 | 153 / 172 | yes |
| H2 per-family n, acc (low → high) | count 14,0.929→14,0.714; flow 51,0.961→45,0.756; isolation 32,0.938→46,0.522; reach_set 48,0.896→57,0.596; route_gates 8,1.0→10,0.7 | identical (k: 13→10, 49→34, 30→24, 43→34, 8→7) | yes |
| H2 D2 | 0.29219 | 0.29219 | yes |
| H2 95% CI (110 clusters, 10,000) | 0.2150–0.3688 | 0.2139–0.3678 (own RNG); plant-cluster 0.2141–0.3690 | yes (approx.) |
| H2 p | 0.0 | 0 of 10,000 resamples ≤ 0 (min D2* = 0.133) | yes, see D1 |
| H2 per-level acc L1…L5 | 42/43, 102/111, 80/111, 64/93, 47/82 | same, Wilson CIs identical | yes |
| H3 groups, both terminal | 37, 37 | 37, 37 | yes |
| H3 (both right, b, c, both wrong) | b = 10, c = 2 | 22, 10, 2, 3 | yes |
| H3 ctrl / trap acc | 0.8649 / 0.6486 | 32/37 / 24/37 | yes |
| H3 Δ3 | 0.2162 | 0.2162 | yes |
| H3 exact McNemar p | 0.038574 | 0.038574 | yes |
| H3 Newcombe paired CI (supplementary) | 0.0321–0.3856 | 0.0321–0.3856 | yes |
| H3 per operator (b/c) | cross 6/0 (p 0.031), ign_dir 2/2 (p 1), ign_state 2/0 (p 0.5) | same; both-right/both-wrong: cross 0/3, ign_dir 7/0, ign_state 15/0 | yes |
| H3 without ignore_direction | 8/0, p 0.0078, CI 0.105–0.488 | same | yes |
| H4 pairs both ok (sens / inv) | 60 / 30, 0 excluded | 60 / 30, 0 excluded | yes |
| H4 identical | I_sens 0.40, I_inv 0.667 | 24/60, 20/30 | yes |
| H4 Δ4 | 0.2667 | 0.2667 | yes |
| H4 Fisher two-sided p | 0.024916 | 0.024916 (scipy and own hypergeometric) | yes |
| H4 Wilson CIs | I_sens 0.286–0.526; I_inv 0.488–0.808 | same | yes |
| H4 Newcombe CI (supplementary) | 0.0477–0.4482 | 0.0477–0.4482 | yes |
| Holm adjusted (H1, H2, H3, H4) | 3.21e-06, 0.0, 0.04983, 0.04983 | 3.21e-06, 0, 0.04983, 0.04983 | yes |
| Verdicts | all four supported | all four follow from the rule (Holm p < 0.05 and predicted sign) | yes |

### 1.4 Supplementary / exploratory (spot checks)

| Quantity | Reported | Recomputed |
|---|---|---|
| H2 singles only | 0.2652, n 71 / 72 | 0.2652, 71 / 72 |
| H4 simulated reference q̂ | 0.7619 (16/21) | 16/21 |
| H4 null at q̂: mean Δ4, P(null ≥ obs) | 0.293, 0.629 | 0.297, 0.647 (own simulation, 20,000 reps, other seed) |
| H4 null at q = 0: mean, P(null ≥ obs) | 0.520, 0.996 | 0.525, 0.998 |
| Plant-cluster accuracy, all 440 | 0.7614 | 335/440 |

### 1.5 §14 Directional Shortcut Challenge

| Quantity | Reported | Recomputed |
|---|---|---|
| Direction-sensitive n (graph-family tasks tagged reverse/ignore_direction) | 36 | 36 (flow 32 + reach_set 4, all tagged) |
| S1 correct | 29/36 = 0.806 | 29/36 |
| S1 one-sided exact binomial vs 0.5 | 1.5628e-04 | 1.5628e-04 (own and scipy `binomtest`) |
| Threshold "≥ 24/36" (P = 0.033) | stated in §14 | P(X ≥ 24) = 0.0326; P(X ≥ 23) = 0.066 |
| Wilson 95% | 0.6497–0.9025 | 0.6497–0.9025 |
| Seed-cluster bootstrap 95% (12 seeds) | 0.6364–0.9231 | 0.6364–0.9231 (seed 0); 0.6363–0.9231 (seed 11) |
| Best gated reader | spatial proximity 21/36 | 21/36 (gate.json) |
| S2 reverse_query / reverse_pipe / reorient both correct | 6/8, 1/4, 3/4 | 6/8, 1/4, 3/4 (reverse-query pairs re-derived from swapped src/dst on one image) |
| By family | flow 25/32, reach_set 4/4, count 4/4 | same |

## 2. Discrepancies

No numerical discrepancy was found. The items below are presentation issues, protocol-vs-code differences and
documentation risks.

| ID | Severity | Finding |
|---|---|---|
| D1 | Low (presentation) | H2 `p = 0.0` and `p_holm = 0.0`. A bootstrap p cannot be 0. With 10,000 resamples and the two-sided rule p = 2·min(…), the resolution is 2×10⁻⁴: report "p < 2×10⁻⁴ (0 of 10,000 resamples ≤ 0)" and Holm-adjusted "< 8×10⁻⁴". The verdict does not change. |
| D2 | Moderate (interpretation) | **H3's Holm-adjusted p (0.0498) comes from H4's step, not from H3's own step.** Holm on sorted p gives H4 0.0249 × 2 = 0.0498, and H3's own step is 0.0386 × 1; step-down monotonicity raises H3 to 0.0498. So H3 and H4 are both supported only because p₄ < 0.025. Written as "H3 p_holm = 0.0498", it suggests H3 itself barely cleared ×k. It actually cleared its own step comfortably, but the two verdicts are coupled (see §3.3). |
| D3 | Low (documentation risk) | The working tree no longer matches the freeze record. `scoring.py` (`0d97753f…`) and `runner.py` (`f22e916f…`) at HEAD differ from §12.1 (`a35077a0…`, `6d23daac…`) because R1–R4 were merged after the cutoff (`d030ed3`, ADR-011). The analysis itself ran at `e0ae1c7`, where both hashes are the frozen ones, and the scoring diff only concerns a torn last line, which no run has. Anyone re-checking §12.1 at HEAD will see a mismatch, so the methodology/README should say which commit to verify against. |
| D4 | Low (provenance) | Every `run_manifest.json` records `git_sha` `26e92c4` (2026-12-04 12:21Z), including runs whose sessions began on 2026-12-03 under `fbc37da`. The field reflects the last session, not the code of each session. It is harmless here only because no evaluation file changed between `fbc37da` and `e0ae1c7` (checked with `git log`). |
| D5 | Low (protocol vs code, disclosed) | §3 asks for "the estimate and its 95% CI" for every test, but the frozen output has `ci95: null` for H3 and H4. The intervals come from `supplementary.json` (pre-declared in §11b item 2 and §11b.2). Acceptable, but any results table must take the H3/H4 CIs from the supplementary file and label them as such. |
| D6 | Very low (protocol vs code) | §3 defines D2 with fixed weights w_f. The point estimate uses them, but the bootstrap recomputes w_f from each resample's counts. This is standard, and no resample dropped a family (`n_boot_valid` = 10,000), so it has no effect here. |
| D7 | Low (completeness of the comparison) | `challenge.json` compares S1 and S2 only with the gated readers. The two ungated orientation oracles in `gate.json` match or beat the model: per-scene best orientation 28/36 and per-band oracle 32/36 on S1 (model 29/36), and 11/16 and 12/16 both-correct pairs on S2 (model 10/16). §14.3(c) discloses the 32/36 oracle, but the headline JSON does not, so prose should state it next to "beats shortcuts". |
| D8 | Not verifiable | §11b.3 (07:34Z on 2026-12-04) and §14 were written while step 4 was in progress, after steps 1–3 had finished, and `run_plan.sh` wrote `scored.jsonl` into run directories as a side effect (tracker note R8). The claim that no result had been *examined* cannot be verified from files. §11b.3 only narrows the reading of H3 and adds analyses labelled exploratory, and the confirmatory test is unchanged, so the risk to the confirmatory verdicts is low. |

## 3. Validity assessment

### 3.1 H1 (validity check)

- **Dependence.** The 100 tasks sit on **56 scenes** (56 seeds): 20 scenes carry 1 task, 29 carry 2, 6 carry 3 and
  1 carries 4. McNemar treats the 100 tasks as independent. The conclusion survives clustering: the scene-cluster
  bootstrap CI is 0.20–0.46 and a scene-level sign test gives 32 scenes favouring the image vs 6, p = 2.4×10⁻⁵.
- **What it shows.** Text-only accuracy is exactly the always-`no`/`none` baseline (45/100): the text-only model
  answered `no`/`none` on 78/100 items. H1 confirms that the image is used. It is not a finding about reasoning.
- **Exploratory observation.** The image gain comes from flow (38 vs 22 of 43) and reach_set (29 vs 12 of 36).
  On isolation, image and text-only are equal (11/21 each; b = 4, c = 4).
- **Minimum sample.** \|S1\| = 100 meets the threshold exactly.

### 3.2 H2 (level)

- **Clustering.** 325 band rows in 110 clusters (pairs and scenes; plant clusters coincide). The effect is far from
  0 under either clustering: the smallest of 10,000 resampled D2 values is 0.133.
- **Polarity (audit M5).** Not the driver. Accuracy falls by about 0.3 on both negative references (low 44/48 →
  high 44/71) and positive references (86/91 → 55/87).
- **Design mix.** The high band holds more matched rows (40 vs 18), and trap rows are harder. With pair and matched
  rows removed, D2 is still 0.265.
- **Confounds that remain.**
  - "Level" bundles component count, gates, crossings, depth and cycles, so H2 cannot attribute the decline to any
    one factor.
  - Accepted L4–L5 scenes are a filtered subset (F7).
  - The 12 L1 scenes share one topology (M4), and L1 count references are constant (3 tanks, 1 junction).
  - The level effect is a property of this generator's levels, for this model.

### 3.3 H3 (matched traps)

- **Independence is good.** The 37 groups lie in 37 distinct scenes and seeds, so McNemar's independence
  assumption is reasonable.
- **Fragility.**
  - b = 10, c = 2, p = 0.0386. Each of these single changes loses significance: one fewer b (9/2) gives p = 0.065;
    one more c (10/3) gives p = 0.092.
  - Through Holm, H3 also needs p₄ < 0.025. If H4 had moved by a single pair (for example 19/30 identical
    invariance pairs, p₄ = 0.045, or 25/60 identical sensitivity pairs, p₄ = 0.043), the smallest of p₃ and p₄ would
    be about 0.04, × 2 ≈ 0.08, and **both H3 and H4 would be unsupported**.
  - The pilot showed 24/27 identical correctness on repeated dev runs, so run-to-run variance is of the same order as
    the margin. A re-run could plausibly reverse the H3 (and H4) verdict.
- **Directional shortcut.** The 11 `ignore_direction` groups contribute nothing (b = 2, c = 2; both right 7). Per
  §11b.3 they test only bidirectional reading, because an arrow-blind west-to-east reader gets all 22 members right.
  The pooled effect therefore rests on `crossing_as_junction` (6/0 of 9 groups; no group with both members right;
  all at L4–L5) and `ignore_state` (2/0 of 17). Without `ignore_direction` the result is 8/0, p = 0.0078
  (exploratory, unadjusted, defined in an amendment written before results). Pooling `ignore_direction` into the
  confirmatory test dilutes the effect rather than inflating it.
- **Mechanism.** H3's b counts any wrong trap answer.
  - In only 6 of the 10 b-groups does the wrong trap answer equal the operator's predicted misread answer
    (crossing 3/6, ignore_direction 2/2, ignore_state 1/2). The other 4 are different errors, for example omitting
    a reachable tank.
  - In 3 of the 10 b-groups the control's reference is empty and the trap's is not, so a `none` bias alone would
    produce those discordances.
  - H3 supports "trap questions were answered wrongly more often than matched controls". It does not establish that
    the named misreading caused the errors.

### 3.4 H4 (sensitivity vs invariance)

H4 adds essentially no information beyond per-item accuracy (audit M1 is confirmed on the real data):

- **Composition of I_sens.** Identical answers on sensitivity pairs come almost entirely from pairs with exactly one
  member correct: 21 of 26 such pairs give identical answers, and none of the 27 both-correct pairs can. For yes/no
  pairs, one-right implies identical, so that part is mechanical.
- **Composition of I_inv.** I_inv is almost the invariance both-correct rate (19 of the 20 identical pairs are both
  correct).
- **Null reference.** The supplementary null (each item answered independently at its stratum accuracy, with the
  observed set-family "partner answer" rate q̂ = 16/21) gives a mean null Δ4 of 0.29–0.30 against an observed 0.27,
  and 63–65% of null replicates reach or exceed the observed value. I reproduced this independently. Under that
  null, H4 reaches "supported" at the strictest Holm step in about half of the replicates.
- **Conclusion.** The formal verdict stands under the frozen rule, but it must not be read as evidence that the
  model tracks truth-changing edits.
- **Side observation (exploratory).** Invariance consistency is 20/30: the answer changed under pure re-layout or
  re-style in a third of the pairs.

### 3.5 Multiplicity and analysis flexibility

- **Holm family.** Holm over the four eligible tests is correct, and the family is fixed in advance.
- **Untested exploratory results.** The supplementary and exploratory files contain many more p-values (per
  operator, no-ignore_direction, per level, challenge), none of them adjusted. Results such as `crossing_as_junction`
  6/0 (p = 0.031) and the no-ignore_direction result (p = 0.0078) are hypothesis-generating only.
- **Challenge S1.** S1 is a single pre-registered supplementary test. It is not Holm-adjusted with H1–H4, as §14
  specifies.

### 3.6 Missing data and deviations from the frozen protocol

- **Missing data.** No non-terminal, invalid, truncated or refusal rows exist in any unit. The infrastructure
  failures (47 primary and 2 challenge `api_error` attempts, 2 quota-stop calls) were all retried to an `ok` row
  before the cutoff. Scoring non-terminal rows as wrong therefore had no effect. That bias towards H3, noted in
  §11b.2, did not materialise.
- **Deviations.** I found no deviation of the executed analysis from the frozen methodology beyond D5 and D6. The
  run identity checks (settings hash, prompt hash, subset id hashes, model) all pass.
- **Not verified.**
  - That the PNG sent to the API equals the benchmark image: I did not recompute `image_sha256` against
    `public/images`.
  - That the 13 dual-FINAL replies were not prompted differently.
  - The chronology claim in D8.

### 3.7 Challenge S1

- **Reading.** 29/36 is above chance and above every gated reader. The seed-cluster interval (0.64–0.92) still
  excludes 0.5 and 21/36 ≈ 0.58.
- **Limits.**
  - The model does not beat the ungated orientation oracles (D7).
  - Flow accuracy is 14/16 on `yes` items and 11/16 on `no` items; the model answered `yes` on 19/32.
  - The only per-arrowhead evidence is the `reverse_pipe` pairs, with 1/4 both correct, which is weak.

## 4. Recommended wording

All wording is behavioural, for one model (`gemini-3.5-flash-lite`), on one run, at free-tier settings. Report the
numbers as "N tasks on K scenes", not as independent observations.

- **H1 (validity check), supported.** "With the image, accuracy on the 100 text-matched tasks (56 scenes) was
  78/100, against 45/100 without it (Δ = 0.33, 95% cluster-bootstrap CI 0.20–0.46; exact McNemar b = 40, c = 7,
  p = 1.1×10⁻⁶, Holm 3.2×10⁻⁶). Text-only accuracy equals the always-'no/none' baseline, so the benchmark
  requires the image for this model. This is a manipulation check, not a finding about reasoning."
- **H2, supported.** "Family-standardised accuracy was 0.29 lower on levels 4–5 than on levels 1–2 (95%
  cluster-bootstrap CI 0.21–0.37; none of 10,000 resamples ≤ 0, p < 2×10⁻⁴; Holm < 10⁻³). Per-level accuracy fell
  from 0.98 (L1) to 0.57 (L5). Level bundles several structural factors and the high band is a filtered subset of
  generated scenes, so the decline is not attributed to any single factor."
- **H3, supported at the margin; fragile.** "Over 37 within-scene matched groups, controls were answered correctly
  more often than traps (32/37 vs 24/37; b = 10, c = 2; Δ = 0.22, Newcombe 95% CI 0.03–0.39; exact McNemar
  p = 0.039; Holm-adjusted p = 0.0498, an adjustment set by H4's Holm step). The verdict reverses if a single
  discordant group changes. The effect comes from crossing-as-junction (6/0) and ignore-state (2/0) groups. The
  11 ignore-direction groups show no difference (2/2) and test only bidirectional reading, not arrow reading. In
  4 of 10 trap errors the answer is not the one the named misreading predicts. This is behavioural evidence that
  trap questions were harder, not evidence of the misreading mechanism."
- **H4, formally supported but not informative.** "Identical answers were more frequent on invariance pairs (20/30)
  than on sensitivity pairs (24/60; Δ = 0.27, Newcombe 95% CI 0.05–0.45; Fisher p = 0.025; Holm 0.0498), meeting
  the pre-registered rule. However, a simulated model with the same per-item accuracy and no pair-specific
  behaviour produces a Δ4 at least this large in about 63% of replicates. The result is therefore what item
  accuracy alone predicts and does not show that the model's answers track truth-changing edits. The verdict also
  depends on a single pair, and its support is coupled with H3's through Holm."
- **Challenge S1 (supplementary, audit-driven), above chance.** "On 36 direction-sensitive challenge tasks
  (12 seeds) the model scored 29/36 (0.81; Wilson 0.65–0.90; seed-cluster bootstrap 0.64–0.92; one-sided exact
  binomial vs 0.5, p = 1.6×10⁻⁴), above every gated shortcut reader (best 21/36). This is consistent with
  reading at least one arrow per subsystem, since an orientation oracle scores 28–32/36. It does not establish
  arrowhead reading in general: on the 4 pairs differing in one arrowhead, both members were correct in 1."
- **Challenge S2 (descriptive).** "Both members correct: reverse-query 6/8, reverse-pipe 1/4, reorient 3/4
  (10/16 overall; best gated reader 7/16; ungated orientation oracles 11–12/16)."
