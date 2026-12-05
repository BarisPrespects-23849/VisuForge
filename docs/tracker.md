# Implementation tracker

Last updated: 2026-12-05 (analysis and product completion). Deadline 2026-12-06 11:55 PM IST (participant dashboard). Current test counts: `docs/test-counts.md`.

## Current status

**2026-12-05.** Analysis done; the product is complete apart from participant-only items.
- Attestation re-hashed (23/23 files unchanged) and submitted to OpenTimestamps at 06:31:47Z. Bitcoin proof completed (earliest block 978844, 06:40:48Z, after the analysis began at 06:32:29Z, so it does not independently prove the order; `docs/attestation.md`). Cutoff analysis on the frozen code at 06:32:29Z (`e0ae1c7`). Outputs are
  in `evidence/analysis/` with SHA256SUMS.
- `gemini-3.5-flash-lite`: 604/604 primary rows and 40/40 challenge rows terminal `ok`. H1–H4 all supported under
  the frozen rule; H3 and H4 only at the Holm margin (0.0498) and fragile; H4 not informative beyond item
  accuracy. Challenge S1 29/36: above chance and above the gated readers, not above the orientation oracles.
  Results: methodology §13; technical report §6–7.
- Independent statistical audit: every number reproduced, 0/644 parse disagreements
  (`docs/audit/statistical-audit-2026-12-05.md`). Independent dashboard review: no number mismatches; rounding
  and labelling defects fixed (`9b5fcb0`).
- ADR-011: frozen vs R1–R4 scoring IDENTICAL; R1–R4 merged; frozen code tagged `frozen-eval-2026-12-03`.
- `gemini-4-hydrogen` deferred to the finalist stage by participant decision. There was no scheduled retry
  process to stop: the earlier waiter was session-only. Pilot data, configs and logs are preserved.
- Compliance: Harbor and starter repositories are Track 1 only, confirmed in writing by the organizers
  (2026-12-05; `docs/compliance.md`).
- Raster integrity independently verified: 4,911/4,912, 0/316 false positives. Failure analysis
  (exploratory): `docs/failure-analysis.md`. Human-audit packet scenes are withheld from the examples.
- Dashboard: `bash scripts/build_dashboard.sh`, then open `outputs/dashboard/index.html`.
- Final verification: host pytest 293 passed; Docker 274 passed, 19 skipped (env), offline demo OK (21/21 faults,
  gate PASS); Rust `cargo test` 14 passed, verifier 498/498 and 40/40; benchmark and challenge regenerate with
  identical hashes; `validate` exit 0 on both; frozen artifacts unchanged. Counts: `docs/test-counts.md`.
- **Participant-only, still open:** walkthrough video (required); Hack2skill submission form; optional human audit
  (deferred 2026-12-05, NOT performed).
- Release closure (2026-12-05): Hydrogen evaluation and the human audit are deferred and incomplete; existing
  evidence is preserved. Sanitized snapshot publication authorized by the participant.

## Completed

- [x] Scene model and formal semantics (`scene.py`, `docs/semantics.md`)
- [x] Generator with five difficulty levels, cycles, disconnected parts, distractors (`generate.py`)
- [x] Lattice placement and A* orthogonal router with crossing rules and collinear near-miss prevention (`layout.py`)
- [x] Display list → SVG and PNG renderers, legend, three palettes (`render/`); pixel-hash image identity (ADR-007)
- [x] SVG reconstruction and Solver B; Solver A with misreading operators
- [x] Six question families; trap tags that require a specific wrong answer; balanced selection; within-scene matched
      trap–control groups (ADR-008)
- [x] Dataset export (public/private split, four manifest hashes, all re-checked by `validate`)
- [x] Validators: geometry (incl. near-miss and dot-graze rules), correspondence, pixel probes, matched groups,
      file-level re-validation
- [x] Counterfactual sensitivity and invariance pairs with pixel localisation (bounding box)
- [x] Fault-injection matrix (21 faults) and `visuforge faults`
- [x] Code mutation testing of both solvers (mutmut) with a misreading-operator test oracle
- [x] Evaluation harness: providers (Anthropic, OpenAI, Gemini, mock), cache/resume with settings in the identity,
      retries, hardened parser, `truncated` status, design-aware subsets (`--subset`)
- [x] Metrics: Wilson CIs, pair-clustered bootstrap, exact McNemar, pair metrics, matched-trap metrics with the
      pooled confirmatory entry (`matched_traps._pooled`)
- [x] Static offline dashboard (`visuforge report build`) with the pooled confirmatory H3 card and per-operator
      exploratory cards
- [x] Offline demo (`visuforge demo`)
- [x] Rust cross-language verifier
- [x] Docker image, entrypoint, CI workflow, verified (`evidence/docker/`)
- [x] Three independent audits (`docs/audit/`) and pre-registration v2 (`docs/methodology.md`)
- [x] Documentation set, evidence, examples, blind human-audit packet

## Test results (actual)

| Run | Command | Result | Evidence |
|---|---|---|---|
| Python suite | `uv run pytest -q` | see `docs/test-counts.md` (per environment, measured 2026-12-04) | `evidence/pytest.log` |
| Rust suite | `cargo test --release --locked` | 11 unit + 3 integration tests passed | `evidence/rust_cargo_test.log` |
| Benchmark validate | `uv run visuforge validate outputs/benchmark` | ok, 0 issues (incl. matched_groups 37) | `evidence/benchmark_validate.log`, `evidence/validation_summary.json` |
| Dev validate | `uv run visuforge validate outputs/dev` (git `4867388`) | ok, 0 issues; 137 tasks | `evidence/dev_validate.log` |
| Fault matrix | `uv run visuforge faults outputs/benchmark` | 21/21 detected | `evidence/fault_matrix.json` |
| Code mutation testing | `uv run mutmut run --max-children 4` (solvers only, `cc8b5da`) | 95.0% (363 killed, 1 timeout, 19 equivalent survivors); reproduced by the audit | `evidence/mutation_testing_solvers.md` |
| Determinism (same machine) | benchmark regenerated | identical hashes | `evidence/determinism.txt`, `evidence/benchmark_regen_check.txt` (at `4867388`) |
| Determinism (cross-platform) | macOS host vs Linux arm64/amd64 containers | all four hashes match | `evidence/docker/cross_platform_hashes.txt` |
| Rust agreement | `visuforge-verify outputs/benchmark` | 498/498 agree | `evidence/rust_verify_summary.json`, `evidence/rust_verify.log` |
| Demo | `uv run visuforge demo` (git `4867388`) | exit 0; 73 tasks, 10 pairs; validate ok (648 checks); 21/21 faults; mock evaluation | `evidence/demo.log` |
| Docker | build, `test`, offline demo as non-root, Rust image, amd64 | all succeeded during the Docker audit | `evidence/docker/`, `docs/audit/docker-reproducibility.md` |

## Audit findings: status

Commit references: `9bcac2a` applied the audit findings; `ab308ca` added the pooled H3 metric; `4867388` added
evaluation subsets and the Gemini config; "docs (this update)" means this documentation change (not yet committed).

### Methodology and scoring (`docs/audit/methodology-and-scoring.md`)

| # | Finding | Status |
|---|---|---|
| 1 | Pre-registration described an outdated benchmark and a different H3 (critical) | **fixed**: docs (this update): `docs/methodology.md` v2, `limitations.md`, `dataset.md` regenerated from the current benchmark |
| 2 | Thinking tokens truncate under `max_tokens = 1024`; truncation scored as format failure | **fixed** (mechanism): `truncated` status and Gemini `thinking_budget` (`9bcac2a`); `configs/eval.gemini.toml` uses 8192 / 4096 (`4867388`); pilot gate of zero truncations before freezing (methodology §5). `configs/eval.example.toml` still sets 1024, so the pilot gate governs |
| 3 | Settings not in run identity or cache key | **fixed** `9bcac2a` (`settings_sha256` in both) |
| 4 | route_gates / bottleneck "traps" had no concrete wrong answer | **fixed** `9bcac2a`: tags require a specific wrong answer; 0 route/bottleneck tasks are tagged |
| 5 | Matched design: low power, unequal tag load, composition differences | **partly fixed**: exact tag equality (`9bcac2a`, 37/37 groups); pooled test confirmatory (`ab308ca`, ADR-008). **Open:** only 37 groups (audit recommended ≥ 60); reach_set emptiness and isolation gate distance are preferences, not constraints |
| 6 | Bottleneck solvable by "the valve on the path" | **partly fixed** `9bcac2a`: decoy open valve required; family now 7 tasks, exploratory only. **Open:** "only / nearest open valve" baselines are not computed |
| 7 | Parser mis-normalisations | **fixed** for the cases pinned by 19 regression tests (`9bcac2a`). **Open:** number words, answer on the next line, `FINAL - yes`, `TK 123`, a parenthetical second label, negated labels (`docs/limitations.md`). No `PARSER_VERSION` exists; the freeze record pins the file hash instead |
| 8 | H4 near-tautological, no statistic | **fixed** in the pre-registration (docs, this update): I_inv − I_sens, Fisher exact. **Open:** the computation is not yet in `metrics.py` (prerequisite before the test run) |
| 9 | Bootstrap treated pair members as independent | **fixed** `9bcac2a` (`metrics.cluster_id`) |
| 10 | Level confounds for H2 | **fixed** in the pre-registration (family-standardised D2 with a minimum-sample rule). **Open:** implementation (prerequisite) |
| 11 | Hallucination metric blind to instruments and malformed labels | **partly fixed**: the parser keeps every label-like token, so wrong-type labels make answers wrong (`9bcac2a`). **Open:** "absent" and "wrong type" are not reported separately |
| 12 | H1 near-guaranteed | **addressed**: H1 reframed as a validity check (methodology §3) |
| 13 | Provider parity | **fixed**: image before text on every provider (`9bcac2a`); Gemini temperature left at the model default in `configs/eval.gemini.toml` (`4867388`); free-tier data-use caveat in `docs/disclosure.md` (docs, this update). **Accepted:** a Gemini `SAFETY` stop with partial text becomes `invalid` |
| 14 | `--limit` splits groups and pairs | **fixed** `4867388` (`--subset`, never splits). **Open (minor):** `pair_metrics` does not count incomplete pairs |

### Solvers and rendering (`docs/audit/solvers-and-rendering.md`)

| # | Finding | Status |
|---|---|---|
| M | Mutant equivalence mechanism mis-stated for #14/#15 | **open (evidence text)**: `evidence/mutation_testing_solvers.md` is not hand-edited; the correction is stated in `docs/validation.md` |
| F1 | Collinear near-miss pipes (59/240 scenes) | **fixed** `9bcac2a`: the router prevents them and the geometry validator rejects gaps ≤ 40 px. 3 of the 4 benchmark `render_validation` rejections were this rule |
| F2 | Crossing near a dot dropped; pipe through a foreign dot unchecked | **fixed** `9bcac2a`: exemption only for a dot both pipes end at; new rule against pipes within 12 px of an unrelated dot. **Open:** no fault-matrix injections for these motifs |
| F3 | Three engines share structural input; none reads the PNG beyond pixel probes | **open** (documented limitation) |
| F4 | Counterfactual localisation is bbox-based, loose for `remove_pipe` | **open**; not re-checked by `validate` |
| F5 | Malformed specs answered silently | **fixed** `9bcac2a`: `QuestionSpec` validator (required fields, `src ≠ dst`); `Scene.by_label` rejects empty labels. **Open (minor):** Solver B returns `False` rather than raising for an unknown label |
| F6 | Clearance thresholds below observed minima | **partly fixed**: arrow tail clearance (`9bcac2a`). **Open:** label-to-pipe threshold is still < 2 px; label-to-instrument distance unchecked |
| F7 | Generation rejection rises at L4–L5 (selection effect) | **open**: acceptance rates are not reported per level; documented in `docs/limitations.md` and as an H2 caveat |

### Docker and reproducibility (`docs/audit/docker-reproducibility.md`)

| # | Finding | Status |
|---|---|---|
| D1–D5 | Default build target, `.dockerignore`, `MPLCONFIGDIR`, entrypoint passthrough, CI docker job | **fixed** (Docker audit, landed in `9bcac2a`) |
| R1 | Image hashes platform-dependent (zlib builds) | **fixed** `9bcac2a`: pixel-hash identity (ADR-007); macOS = Linux hashes |
| R2 | Missing key printed a full traceback | **fixed** `9bcac2a`: `eval run` prints `configuration error: …` and exits 2 |
| R3 | README said Docker unverified | **fixed** (docs, this update) |
| R4 | Host Python 3.12.1 vs image 3.12.8 | **accepted**: no observed effect (hashes match) |

## Other open items

1. **Human-audit packet**: regenerated from the current benchmark (40/40 task ids in the test split); not yet
   sent to reviewers.
2. **`metrics.DEFINITIONS` text**: fixed before any freeze (`strict_accuracy` lists `truncated`;
   `by_family_and_tag_excl_flow` is labelled exploratory, confirmatory H3 = `matched_traps._pooled`).
3. **`tasks.Balancer.pick` comment**: fixed (flow traps enter the trap analysis only through matched groups).
4. **H2 and H4 analysis code**: done (`evaluate/hypotheses.py`, `visuforge eval hypotheses`, unit tests against
   hand-computed values in `tests/unit/test_eval_hypotheses.py`; methodology §11a).
5. **`evidence/determinism.txt`** records only `identical: True` and the hashes, not the number of runs or files.
   `evidence/benchmark_regen_check.txt` adds one further regeneration at `4867388`.
6. **Mutation testing covers only the solvers**, run before the audit-driven changes.
7. **`matplotlib`** (report extra) is imported lazily by `src/visuforge/report/figures.py` (corrected 2026-12-04; earlier entry was wrong).
8. **Gemini free tier**: prompts may be used for training (contamination for later runs). Disclosed; use a paid
   tier for runs meant to be repeated.
9. **Bottleneck is tiny** (7 tasks): exploratory only.

## Evaluation operations (2026-12-03)

- **gemini-3.5-flash-lite**: frozen `ae2f078`, tier A+B, `scripts/run_plan.sh gemini_light outputs/runs/test/gemini_light 5`.
  Session 1 of step 1: 74 calls, 61 `ok`, 13 `api_error` (HTTP 503, server overloaded; not quota). Resumed per
  protocol step 3 (non-terminal rows only). Analysis waits until each unit is complete (methodology §11b).
  Status 2026-12-03 18:29 UTC (row statuses only; no answers or scores examined before the 2026-12-05 cutoff):
  step 1 (`tierA_matched`, H3) 74/74 terminal after three sessions; step 2 (`tierA_pairs`, H4) 160/180 terminal,
  20 `api_error` (all HTTP 503), retry queued. No quota stop so far for this model.
  Status 2026-12-04 06:34 UTC (row statuses only): steps 1–3 complete (74/74, 180/180, 100/100 terminal, all `ok`);
  step 4 (`image × textB`) 15/100, stopped twice on the daily quota (`GenerateRequestsPerDayPerProjectPerModel-FreeTier`,
  500); step 5 not started. No process was running. Resume of steps 4–5 is queued for 13:47 IST (after the 08:00 UTC reset).
- **gemini-4-hydrogen**: `scripts/hydrogen_resume.sh`, one call per day after the quota resets (08:00 UTC).
  Stage 1: 10-task dev pilot in `outputs/runs/pilot3/strong_image` (frozen settings), gate 10/10 `ok`, 0 truncated.
  Stage 2: writes the freeze record (tier A) and stops until it is appended to methodology §12 and committed.
  Stage 3: tier A test steps 1–2 (H3, then H4). The script refuses stage 3 while the freeze record is uncommitted.
  A session-only scheduled job runs it at 13:47 IST on 2026-12-04 if this Claude session is still open;
  otherwise run it by hand. 2026-12-04 06:34 UTC: the earlier session's job was gone (no pilot directory existed);
  re-queued as a background waiter for 13:47 IST, then Flash-Lite steps 4–5. If the session ends first, run
  `scripts/hydrogen_resume.sh; scripts/run_plan.sh gemini_light outputs/runs/test/gemini_light 5` by hand.
- **Adversarial benchmark audit 2026-12-04** (`docs/audit/judge-audit-2026-12-04.md`): 16 findings. C1
  (layout-prior shortcut: an arrow-blind reader passes 22/22 `ignore_direction` matched-group members) reproduced
  by the coordinator. User decision: keep the frozen benchmark and runs, add dated amendment §11b.3 (committed
  `f548378` before any result was examined), build deterministic shortcut baselines and a separate Directional
  Shortcut Challenge set with its own protocol (§14, to be written before any model request on it).
  Reliability audit: `docs/audit/reliability-2026-12-04.md` (R1–R4 strict-xfail tests; fixes to frozen
  `runner.py`/`scoring.py` deferred until after the cutoff). Note R8: `run_plan.sh` writes `scored.jsonl` into
  test run dirs as a side effect of counting statuses; not opened by anyone.
- **Engineering hardening complete 2026-12-04 (17:30 UTC).** Verified at `166a27b`:
  - frozen eval file hashes match both freeze records (7/7);
  - host suite 261 passed, 4 xfailed;
  - benchmark and dev regenerate with identical hashes, and the challenge validates;
  - Docker 253 passed, 8 skipped, 4 xfailed; the demo exits 0 (21/21 faults, challenge gate PASS).

  The R1–R4 fixes stay on `fix/reliability-r1-r4`, pending a decision (ADR-011). The R6–R8 script fixes and the
  determinism-test fix are merged. A sanitized snapshot is in `~/Desktop/VisuForge-submission`
  (`scripts/make_submission_snapshot.sh`): no audit key, no key-shaped strings, one commit, no remote. Not published.
- **Status 2026-12-04 12:40 UTC (row statuses only; nothing examined):** `gemini-3.5-flash-lite` pre-registered
  plan **complete**, steps 1–5 all terminal (74, 180, 100, 100, 150). Directional Shortcut Challenge (§14, freeze
  14.1) run on leftover quota: 40/40 terminal (`outputs/runs/supp/gemini_light/challenge_direction_image`; two 503
  rows resumed once). `gemini-4-hydrogen` pilot 9/10 `ok`; the last task returned HTTP 503 four times (about 18 of
  the 20 daily requests used). A retry is queued for 2026-12-05 13:47 IST. At 20 requests/day its tier A plan
  (254 tasks) cannot finish before the submission deadline; any Hydrogen test results will be partial.
- **Status 2026-12-04 11:44 UTC (row statuses only):** flash-lite steps 1–4 complete (74, 180, 100, 100 terminal);
  step 5 (`image × levels`) 72/150, session stopped on `provider_overloaded` (consecutive 503s, §11a rule); retry
  queued for about 12:15 UTC. gemini-4-hydrogen pilot 9/10 `ok`, 1 `api_error` (503); retry queued with it.
  Challenge run waits for step 5.
- **Built 2026-12-04:** shortcut baselines (`visuforge shortcuts run`, `5dce4c1`); Directional Shortcut Challenge
  v1, 40 tasks (`a64a2d6`): gate pass, validate exit 0, Solver A/B and Rust 40/40; benchmark and dev regenerate with
  identical manifest hashes. §14 protocol and analysis script committed (`3297f68`); flash-lite challenge freeze 14.1
  (`d7f3911`). The challenge run is queued after flash-lite steps 4–5 finish today, on leftover quota only.
- **Independent audit of evaluation code** (read-only agent, 2026-12-03): H1–H4 recomputed from scratch on the mock
  rehearsal, identical to `hypotheses.py`. Findings and responses: methodology §11b. Fixed in the report layer:
  figure/dashboard labels for exploratory tests, figure denominators now all planned rows (same as `per_level`).
  Open (frozen code, recorded not changed): `merge_runs` checks no settings hash; `--limit` resume shrinks the plan;
  `merge_runs` raises on `api_error` vs `ok` for one task across runs; settings hash includes non-semantic fields.
- **Cross-provider options** (research, official pages, 2026-12-03): GitHub Models retired; Mistral free mode
  has no API; Cerebras and Hugging Face need payment or have no free credit. OpenRouter `:free` vision models (Gemma
  4 31B, Nemotron 3.5 Super VL; 50 requests/day without a credit purchase) and Cloudflare Workers AI (Llama 4 Scout;
  about 85 requests/day, estimated) are free but open-weight, not frontier. Not integrated: needs the user's
  sign-up and keys, and it would be an exploratory addition with its own pilot and freeze.
- **Compliance**: `docs/compliance.md`, from the official page https://hack2skill.com/event/innodata (deadline
  6 Dec 2026 11:59 PM IST; judging weights: implementation 25, accuracy & validation 25, variation 20, originality &
  engineering 15, impact & clarity 15). An earlier version wrongly used a different Innodata event (New York,
  14 Nov); corrected 2026-12-03. Answered 2026-12-04: a walkthrough video is required (participant guide p. 3; `docs/compliance.md`). Open; are AI credits available before
  the finale.

## Blockers

- **Real model evaluation** runs on the Gemini free tier only (budget ₹0; user-approved, ADR-009). Dev pilots
  (`evidence/pilot_report.md`, infrastructure check only, never results): `gemini-3.5-flash-lite` pilots 1–2
  completed (27/27 ok; 26 ok + 1 api_error). `gemini-4-hydrogen` hit its free-tier limit of 20 requests/day after
  6 rows (1 ok, 5 api_error = 503) and resumes when the quota resets, with a 10-task pilot (methodology §11a).
- **Human audit** not performed (see open item 1).
- **Walkthrough video** not recorded (script: `docs/demo-script.md`).

## Remaining acceptance criteria

- [x] `docker build`, `docker run --rm visuforge test` and `... demo` succeed (`evidence/docker/`)
- [x] Pre-registration matching the frozen benchmark (`docs/methodology.md` v2)
- [x] H2/H4 analysis code committed (pre-registration prerequisite)
- [x] Dev pilot with zero truncations and freeze record: `gemini-3.5-flash-lite` (pilot 3, 27/27, freeze `ae2f078`)
- [~] Same for `gemini-4-hydrogen`: deferred to the finalist stage (pilot 9/10 only)
- [x] Test-split runs per the chosen tier; H1–H4 reported per `docs/methodology.md` (§13, 2026-12-05)
- [x] Failure analysis written from real runs; README and methodology results sections filled
- [ ] Human audit of 40 tasks, agreement reported
- [x] Code-level mutation testing of the solvers (`mutmut`, 95.0%)
- [ ] Video recorded

## Significant decisions

Recorded as ADRs in `docs/decisions.md`: ADR-001 Python first, Rust behind a file interface; ADR-002 independence
through a different input; ADR-003 own renderer, one display list, two backends; ADR-004 trap items from
misreading operators; ADR-005 static explorer; ADR-006 fixed canvas and style across levels; ADR-007 image
identity = hash of decoded pixels; ADR-008 audit-driven changes to the trap design (matched groups, pooled
confirmatory H3); ADR-009 pre-registration v2 replaces v1 before any real run.

## Manual fixes log

None. No reference answer or generated file has been edited by hand. Evidence files refreshed by this update were
regenerated by the commands in their header lines: `demo.log`, `dev_generate.log`, `dev_validate.log`,
`eval_estimate_benchmark.txt`, `rust_verify_summary.json`, `pytest.log`, and the new `benchmark_regen_check.txt`
and `eval_subsets.txt`.

## Change history (earlier)

- `5ceb14b`: flow yes/no balancing, property-test flakiness, `answerability` ordering, counterfactual docstring,
  LICENSE, pytest summary.
- `cc8b5da`: mutmut on the solvers.
- `a8d4b83`: `validate` re-checks the manifest `images` and `scenes` hashes.
- `78f4af6`, `1015809`: within-scene matched trap–control groups, flow rebalance, paired McNemar metrics.
- `7411502`: blind human-audit packet and agreement scorer.
