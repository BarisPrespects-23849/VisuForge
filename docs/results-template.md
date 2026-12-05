# Results template (pre-registered layout; values in methodology §13)

> **Status 2026-12-05.** The cutoff analysis has been run. The filled values are in `docs/methodology.md` §13
> (13.1 confirmatory, 13.2 supplementary and exploratory, 13.3 challenge, 13.4 ADR-011 reliability correction),
> in `evidence/analysis/*.json` (source of record, `SHA256SUMS`) and in `docs/technical-report.md` §6–7. One model
> was fully evaluated, `gemini-3.5-flash-lite` (604 + 40 rows, all terminal `ok`). `gemini-4-hydrogen` is deferred to
> the finalist stage (pilot only), so its cells read "not evaluated". Cells filled below are Table R0 (coverage), Table R1 (H1–H4) and
> Tables S0–S2 for the evaluated model, copied from methodology §13; cells that still show a placeholder were not
> transcribed here and are in `evidence/analysis/` and methodology §13. Where this file and §13 differ, §13 governs.


This file fixes, before any test-split result is examined, the tables and figures in which the confirmatory
results of `docs/methodology.md` (pre-registration v2, addenda §11a, §11b, §11b.1, §11b.2, §11b.3) will be reported,
plus the supplementary Directional Shortcut Challenge tables of §14 (marked SUPPLEMENTARY, kept separate). The
layout was fixed before any result was examined. Numbers in cells filled after the cutoff are copied from
methodology §13 (real runs of `gemini-3.5-flash-lite`; no mock data). The layout follows the methodology; where
the two disagree, the methodology governs.

Placeholder in cells not transcribed (see the status note above): `[PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05]`.

Sources when filled: the frozen `visuforge eval hypotheses` JSON (confirmatory verdicts), `metrics.json`
(descriptive metrics), `scripts/supplementary_analysis.py` (supplementary items, never verdicts), all written by
`scripts/cutoff_analysis.sh` into `outputs/analysis/` with a timestamped log (§11b.1).

Reporting rules carried over from the methodology:
- Strict accuracy is primary: every non-`ok` row counts wrong (§7). Conditional accuracy is shown next to it.
- A unit that fails its frozen minimum-sample condition is reported as **not tested (exploratory)**, never
  extrapolated (§3, §11a, §11b.2).
- Infrastructure failures (`api_error`, `timeout`, quota stops, `missing`) are counted per unit and are never
  described as model mistakes (§11b.1). The terminal-rows-only analysis reports estimates, CIs and raw p only:
  no Holm adjustment and no verdict (§11b.2).
- A hypothesis is supported only if Holm-adjusted p < 0.05 **and** the estimate has the predicted sign (§3).
- Results from requests after the cutoff are reported separately as post-cutoff (§11b.1).
- Comparisons between models are exploratory (§3).

## Table R0. Coverage and run integrity, per model

| Model | Tier (frozen) | Unit | Rows planned | Rows terminal | `ok` | `invalid` | `truncated` | `refusal` | Infrastructure failures (non-terminal) | settings_sha256 matches freeze | Subset id hash matches |
|---|---|---|---|---|---|---|---|---|---|---|---|
| gemini-3.5-flash-lite | A+B | step 1 `image` × `tierA_matched` (74) | 74 | 74 | 74 | 0 | 0 | 0 | 15 (HTTP 503, retried) | yes (5 runs match 939ea8ae3ea5) | yes (same check) |
| gemini-3.5-flash-lite | A+B | step 2 `image` × `tierA_pairs` (180) | 180 | 180 | 180 | 0 | 0 | 0 | 21 (HTTP 503, retried) | yes (5 runs match 939ea8ae3ea5) | yes (same check) |
| gemini-3.5-flash-lite | A+B | step 3 `text_only` × `textB` (100) | 100 | 100 | 100 | 0 | 0 | 0 | 0 | yes (5 runs match 939ea8ae3ea5) | yes (same check) |
| gemini-3.5-flash-lite | A+B | step 4 `image` × `textB` (100) | 100 | 100 | 100 | 0 | 0 | 0 | 5 (HTTP 503, retried) | yes (5 runs match 939ea8ae3ea5) | yes (same check) |
| gemini-3.5-flash-lite | A+B | step 5 `image` × `levels` (150) | 150 | 150 | 150 | 0 | 0 | 0 | 6 (HTTP 503, retried) | yes (5 runs match 939ea8ae3ea5) | yes (same check) |
| gemini-4-hydrogen | A (if frozen) | step 1 `image` × `tierA_matched` (74) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) |
| gemini-4-hydrogen | A (if frozen) | step 2 `image` × `tierA_pairs` (180) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) |

`gemini-4-hydrogen` rows apply only if its freeze record is committed before its first test request
(§11a, "Expected coverage"); otherwise the row reads "not run".

## Table R1. Confirmatory hypotheses, per model (frozen `hypotheses.py` output)

One block per model. Status is one of: confirmatory / not tested (minimum-sample condition failed) / not
planned for this tier.

### gemini-3.5-flash-lite (tier A+B)

| Hypothesis | Estimand (predicted sign) | Status | n (units) | Estimate | 95% CI | Raw p | Holm-adjusted p | Supported? | Non-terminal rows in unit |
|---|---|---|---|---|---|---|---|---|---|
| H1 image > text_only (validity check) | Δ1 = acc(image) − acc(text_only) on shared tasks (> 0); exact McNemar; cluster-bootstrap CI | confirmatory | 100 shared tasks | Δ1 = 0.33 (0.78 vs 0.45; b = 40, c = 7) | 0.202 to 0.463 | 1.1e-6 | 3.2e-6 | supported | 0
| H2 level effect, family-standardised | D2 = Σ_f w_f (acc_f,L1–2 − acc_f,L4–5) (> 0); cluster bootstrap 10,000, seed 0 | confirmatory | 153 low / 172 high rows | D2 = 0.292 | 0.215 to 0.369 | < 2e-4 | < 2e-4 | supported | 0
| H3 matched traps, pooled | Δ3 = acc(control) − acc(trap) over 37 groups (> 0); exact McNemar on (b, c) | confirmatory | 37 groups | Δ3 = 0.216 (0.865 vs 0.649; b = 10, c = 2) | 0.032 to 0.386 (Newcombe, suppl.) | 0.0386 | 0.0498 | supported (marginal, fragile) | 0
| H4 sensitivity vs invariance pairs | Δ4 = I_inv − I_sens, identical-answer rates (> 0); Fisher exact | confirmatory | 30 invariance, 60 sensitivity pairs | Δ4 = 0.267 (I_inv 0.667, I_sens 0.400) | 0.048 to 0.448 (Newcombe, suppl.) | 0.0249 | 0.0498 | supported (marginal, fragile; adds nothing beyond item accuracy, methodology §13.2) | 0

CI sources (supplementary, §11b.2): H3 Newcombe method 10 for paired proportions; H4 Newcombe hybrid score
interval; H1 and H2 from the frozen code. Verdicts come from the exact test (H1, H3), the bootstrap (H2) and Fisher
(H4) alone.

### gemini-4-hydrogen (tier A)

| Hypothesis | Estimand (predicted sign) | Status | n (units) | Estimate | 95% CI | Raw p | Holm-adjusted p | Supported? | Non-terminal rows in unit |
|---|---|---|---|---|---|---|---|---|---|
| H1 image > text_only | as above | not planned (tier A has no text_only) | — | — | — | — | — | — | — |
| H2 level effect | as above | not planned as confirmatory (tier A: exploratory per-level curve only) | — | — | — | — | — | — | — |
| H3 matched traps, pooled | as above | not evaluated (deferred) | not evaluated (deferred) | not evaluated (deferred) | not evaluated (deferred) | not evaluated (deferred) | not evaluated (deferred) | not evaluated (deferred) | not evaluated (deferred) |
| H4 sensitivity vs invariance pairs | as above | not evaluated (deferred) | not evaluated (deferred) | not evaluated (deferred) | not evaluated (deferred) | not evaluated (deferred) | not evaluated (deferred) | not evaluated (deferred) | not evaluated (deferred) |

## Table R2. H3 detail: pooled discordant counts (confirmatory input)

| Model | Complete groups | Both correct | b: control correct, trap wrong | c: trap correct, control wrong | Both wrong | Exact McNemar p |
|---|---|---|---|---|---|---|
| gemini-3.5-flash-lite | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] |
| gemini-4-hydrogen | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) |

Exploratory breakdown (labelled as such when filled): per operator (ignore_state 17, ignore_direction 11,
crossing_as_junction 9 groups) and per family (isolation 19, flow 9, reach_set 9). Per-operator tests are
underpowered by design (§3, H3 "Power").

## Table R3. H4 detail: identical-answer table (confirmatory input)

| Model | Pair kind | Pairs with both members `ok` | Identical | Not identical | Identical rate | Pairs excluded (a non-`ok` member) |
|---|---|---|---|---|---|---|
| gemini-3.5-flash-lite | sensitivity (max 60) | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] |
| gemini-3.5-flash-lite | invariance (max 30) | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] |
| gemini-4-hydrogen | sensitivity (max 60) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) |
| gemini-4-hydrogen | invariance (max 30) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) |

Minimum-sample condition: ≥ 40 sensitivity and ≥ 20 invariance pairs with both members `ok` (§3, H4).

## Table R4. Supplementary: terminal-rows-only estimates (no verdicts, §11b.2)

| Model | Hypothesis | Rows / units used | Estimate | 95% CI | Raw p |
|---|---|---|---|---|---|
| gemini-3.5-flash-lite | H1 | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] |
| gemini-3.5-flash-lite | H2 | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] |
| gemini-3.5-flash-lite | H3 | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] |
| gemini-3.5-flash-lite | H4 | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] |
| gemini-4-hydrogen | H3 | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) |
| gemini-4-hydrogen | H4 | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) |

### Table R4b. Supplementary (§11b.3 item 2): H3 without the 11 `ignore_direction` groups (no Holm, no verdict)

| Model | Groups used (of 26) | b | c | Estimate | Newcombe 95% CI | Raw exact McNemar p |
|---|---|---|---|---|---|---|
| gemini-3.5-flash-lite | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] |
| gemini-4-hydrogen | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) |

Reading rule (§11b.3 item 1): results on the 11 `ignore_direction` groups describe "bidirectional reading" (pipes
treated as one-way vs undirected), never arrow reading or arrow misreading. An arrow-blind layout-prior reader
answers all 22 of their members correctly (`evidence/shortcut_baselines_benchmark.md`).

Also supplementary: H3 restricted to groups with both members `ok`; H2 on single tasks only (pair and matched
rows removed). Not computed, stated as not done: the Mantel–Haenszel odds ratio for H4 and the H2 logistic
regression (§11b item 2).

## Table R5. Descriptive (exploratory): strict and conditional accuracy

| Model | Slice | n planned | Strict accuracy [Wilson 95% CI] | Conditional accuracy | Baseline |
|---|---|---|---|---|---|
| gemini-3.5-flash-lite | L1 / L2 / L3 / L4 / L5 (one row each) | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] | — |
| gemini-3.5-flash-lite | count / flow / reach_set / isolation / route_gates / bottleneck (one row each) | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] | flow: majority `no` = 68/124 (design fact, §7) |
| gemini-3.5-flash-lite | text_only on `textB` | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] | always `no`/`none` = 45/100 (design fact, §3 H1) |
| gemini-4-hydrogen | tierA rows by family | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) | — |

Per-cell Wilson intervals ignore clustering and are optimistic (`docs/limitations.md`). The baselines shown are
properties of the benchmark, computed from references, not model results.

## Table R6. Exploratory: misreading attribution and hallucination

| Model | Wrong non-count answers | Equal to `crossing_as_junction` answer | Equal to `ignore_direction` answer | Equal to `ignore_state` answer | Matching > 1 operator | Hallucination rate (label answers) |
|---|---|---|---|---|---|---|
| gemini-3.5-flash-lite | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] | [PENDING — filled by scripts/cutoff_analysis.sh after 2026-12-05] |
| gemini-4-hydrogen | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) |

Attribution is correlational: a wrong answer equal to an operator's answer is consistent with that misreading,
not proof of it (§8).

## SUPPLEMENTARY (audit-driven): Directional Shortcut Challenge, methodology §14

Not confirmatory. Never pooled with Tables R1–R6, never Holm-adjusted with H1–H4, reported under its own heading
as "audit-driven supplementary". Dataset `outputs/challenge_direction` (40 tasks, 20 images; hashes in
methodology §14). Source when filled: `scripts/challenge_analysis.py RUN_DIR`. Placeholder in every model cell:
`[PENDING — supplementary, filled by scripts/challenge_analysis.py after 2026-12-05]`. Reader rows are dataset properties from `evidence/challenge_direction/gate.json` (idealised readers on
scene files), not model results.

### Table S0. Coverage on the challenge

| Model | Freeze record | Rows planned | Rows terminal | `ok` | Non-`ok` (counted wrong) | Complete? |
|---|---|---|---|---|---|---|
| gemini-3.5-flash-lite | §14.1 | 40 | 40 | 40 | 0 | yes |
| gemini-4-hydrogen | only after its tier A steps | 40 | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) |

A run with non-terminal rows is reported as incomplete, with its status counts and no S1 verdict (§14).

### Table S1. Direction-sensitive accuracy (primary supplementary test)

One-sided exact binomial test against 0.5, α = 0.05, one test per model, no multiplicity adjustment across models.
"Above chance" requires ≥ 24/36 (P = 0.033). A non-significant result reads "not distinguishable from shortcut
readers", not "uses shortcuts".

| Row | Correct / 36 | Accuracy [Wilson 95% CI] | One-sided exact p | Above chance (≥ 24/36)? |
|---|---|---|---|---|
| gemini-3.5-flash-lite | 29 / 36 | 0.806 [0.650, 0.902] | 0.00016 | yes (not above the 32/36 and 28/36 orientation oracles) |
| gemini-4-hydrogen | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) |
| reader: spatial proximity (best gated reader; dataset property) | 21 | 0.58 | — | no |
| reader: layout prior W→E (the audit's reader; dataset property) | 19 | 0.53 | — | no |
| reader: always "no"/"none" (dataset property) | 18 | 0.50 | — | no |
| reader: per-band orientation oracle (not gated; reads one arrowhead per subsystem) | 32 | 0.89 | — | — |

### Table S2. Pairs with both members correct (descriptive)

| Row | Reverse-query pairs (8) | `reverse_pipe` pairs (4) | `reorient` invariance pairs (4) | Total (16) |
|---|---|---|---|---|
| gemini-3.5-flash-lite | 6 / 8 | 1 / 4 | 3 / 4 | 10 / 16 |
| gemini-4-hydrogen | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) | not evaluated (deferred; no test-split request) |
| largest gated reader (spatial proximity; dataset property) | not broken down in `gate.json` | not broken down | not broken down | 7 |

Note: methodology §14 states the largest gated reader as "6 of 16"; `evidence/challenge_direction/gate.json` gives
7 of 16 for spatial proximity (6 for the dominant-arrow reader). The gate file is the source; the discrepancy is
recorded for the coordinator.

Descriptive only (§14), filled with the same placeholder: per-family accuracy, legend-scoped count accuracy
(4 tasks), behavioural agreement with each gated reader on yes/no tasks (never read as the model's strategy).

## Result figures (written by `visuforge report figures` inside `scripts/cutoff_analysis.sh`)

| Figure | Content | Role | File |
|---|---|---|---|
| R-F1 | control vs trap accuracy on pooled matched groups | confirmatory H3 | `fig_h3_matched_traps` produced: `evidence/analysis/figures/fig_h3_matched_traps.png` |
| R-F2 | identical-answer rate, sensitivity vs invariance pairs | confirmatory H4 | `fig_h4_counterfactual` produced: `evidence/analysis/figures/fig_h4_counterfactual.png` |
| R-F3 | image vs text_only on shared tasks | confirmatory H1 (validity) | `fig_h1_text_only` produced: `evidence/analysis/figures/fig_h1_text_only.png` |
| R-F4 | accuracy by level with clustered bootstrap CIs | descriptive for H2 | `fig_level_curve` produced: `evidence/analysis/figures/fig_level_curve.png` |
| R-F5 | accuracy by family | exploratory | `fig_family` produced: `evidence/analysis/figures/fig_family.png` |

Figures that need no results (benchmark design and verification) are already produced by
`scripts/paper_figures.py` in `docs/figures/` (Fig. 1–6 of `docs/technical-report.md`).

## Text to be written from the tables (after filling)

- One sentence per hypothesis per model, quoting estimate, CI, Holm-adjusted p, status and the non-terminal row
  count, whatever the outcome. Null results are reported as null results.
- A unit that is not tested is named with its reason (minimum-sample condition and the count that failed it).
- Any parser re-score is reported beside the frozen score as exploratory (§5 step 4).
- Post-cutoff requests, if any, in a separate section headed "Post-cutoff (not confirmatory)".
