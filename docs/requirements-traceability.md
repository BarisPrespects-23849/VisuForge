# Requirements traceability

Every requirement that applies to this Track 2 entry, mapped to the files that satisfy it, with a status. Audit
of 2026-12-04 at git `28fe62e`; rows B6, B7, B14 and the gaps table updated on 2026-12-04 at `26e92c4` (the stale
`run_stats`, pytest index row, matplotlib note and ADR-009 numbering had been fixed). Every path in the "Artifact / evidence" column was checked to exist, and the
file was opened to confirm that its content supports the row.

**Sources** (details, verbatim quotes and discrepancies in `docs/compliance.md`):

- **P**: the public event page, https://hack2skill.com/event/innodata (Challenge 02 "Visual Task Factory").
- **G**: the organizer's participant guide, "Innodata AI Hackathon — Participant Guide & Technical
  Specifications" (PDF, 4 pages, supplied by the participant; cited by page, not copied into the repository).
- **D**: the participant dashboard, as reported by the participant on 2026-12-04 (not seen by any agent).

**Status values:** **met** (the artifact exists and its content satisfies the requirement); **partial** (exists,
with a stated gap); **pending-results** (waited for real model results after the 2026-12-05 analysis cutoff; none remain open); **participant-only** (only the human participant can do it); **not-applicable
(Track 1)** (the guide assigns it to Track 1 only).

## Summary

| Status | Count |
|---|---|
| met | 31 |
| partial | 0 |
| pending-results | 0 |
| participant-only | 9 |
| not-applicable (Track 1) | 12 (C3 and E1–E11) |
| **total** | **52** |

Participant-only blockers (must be done before **6 Dec 2026, 11:55 PM IST**, the earlier of the two published
times; `docs/compliance.md` discrepancy 1): record and upload the walkthrough video (B17), make the code reachable
by judges (B3), fill the official submission form (D8) and submit on the dashboard (D6, D7). Also
participant-only: confirm team and eligibility (D1, D9), confirm the AI-tool declaration is complete (D3b), and
the live finale presentation if shortlisted (D5).

## A. Track 2 challenge (P; G p. 1)

| # | Requirement | Src | Artifact / evidence | Status |
|---|---|---|---|---|
| A1 | "A pipeline that generates synthetic images and visual questions." | P | `src/visuforge/generate.py`, `layout.py`, `render/`, `questions.py`, `tasks.py`; `visuforge generate`; `evidence/benchmark_generate.log` (240 scenes, 498 tasks) | met |
| A2 | "Verified answers to evaluate model responses"; "uses independently verified answers" | P | Solver A (`solvers/primary.py`) + Solver B on the SVG (`reconstruct.py`, `solvers/independent.py`), import ban `tests/unit/test_independence.py`; Rust `rust/verifier/`; `evidence/benchmark_validation_report.json` (498/498), `evidence/rust_verify_summary.json` (498 agree, 0 disagree) | met (verified against SVG and scene; the PNG only by pixel probes, `docs/limitations.md` M3) |
| A3 | Automatically verify whether a model's answer is correct (the bar-chart example) | P | `src/visuforge/evaluate/parse.py`, `scoring.py`, `visuforge eval score`; mock end to end in `docs/submission-checklist.md` §4 | met (parser edge cases disclosed, `docs/limitations.md`) |
| A4 | "A testing framework that reveals where multimodal AI succeeds or struggles" (the framework) | P | `evaluate/`, `metrics.py`, `evaluate/hypotheses.py`, trap tags, matched groups, counterfactual pairs, shortcut baselines (`src/visuforge/shortcuts/`), explorer (`report/`); `docs/methodology.md` | met (framework); findings are A9 |
| A5 | "select their own image family" | G p. 1 | process-flow / P&ID-style schematics: `docs/problem.md`, `docs/semantics.md` | met |
| A6 | "define a visual problem with practical impact" | G p. 1 | `docs/problem.md` (isolation planning, incident analysis, digitisation; scoped as rule-following on simplified schematics) | met (realism limits disclosed, `docs/limitations.md` m5) |
| A7 | "submit their pipeline" | G p. 1 | the repository (`src/`, `rust/`, `scripts/`, `configs/`, `Dockerfile`) | met (content); access is B3 |
| A8 | "task outputs" | G p. 1 | `examples/` (16 tasks, 6 images, public and private records, scenes); benchmark and challenge set regenerate deterministically (`evidence/benchmark_manifest.json`, `evidence/challenge_direction/manifest.json`) | met |
| A9 | "findings on model strengths and weaknesses" | G p. 1; P | `docs/technical-report.md` §6–7, `docs/results-template.md`, `docs/methodology.md` §13, `evidence/analysis/`, `docs/failure-analysis.md` | met (2026-12-05; one model, H3/H4 marginal) |

## B. The five deliverables, "Both tracks must submit" (G p. 3; P "What to submit")

| # | Requirement | Src | Artifact / evidence | Status |
|---|---|---|---|---|
| B1 | Runnable source code: "Clean repository" | G, P | git tree clean at `28fe62e` apart from in-progress workstream edits; fresh-clone run 2026-12-04 (`docs/submission-checklist.md` §4); `uv.lock`, `LICENSE` (MIT); secrets excluded (`.gitignore`, `.dockerignore`) | met |
| B2 | "complete setup and execution instructions" | G, P | `README.md` Quickstart, Docker, Build the benchmark, CLI reference; `docs/JUDGES.md` | met (every command re-run from a fresh clone, `docs/submission-checklist.md` §4) |
| B3 | Code reachable by judges (repository link or archive) | G, P | `git remote -v` is empty; `docs/submission-checklist.md` §5 lists what not to upload | **participant-only** |
| B4 | Sample outputs: "generated tasks" | G | `examples/README.md` (one matched group of each kind, a sensitivity and an invariance pair) | met |
| B5 | Sample outputs: "model evaluation findings" | G | `docs/technical-report.md` §6–7, `docs/methodology.md` §13, `evidence/analysis/` | met (2026-12-05) |
| B6 | Validation evidence: "Test logs" | G | `evidence/pytest.log` (historic host log: 254 passed, 4 xfailed at `a158370`), `evidence/rust_cargo_test.log`, `evidence/docker/02_test.log`; current counts per environment (host checkout, fresh clone, Docker), each re-measured with every skip and xfail explained: `docs/test-counts.md` | met |
| B7 | Validation evidence: "execution metrics" | G | `evidence/benchmark_run_stats.json` (refreshed 2026-12-04: 498 tasks, 78.3 s total); wall times in `evidence/benchmark_regen_check.txt` (79.4 s), `evidence/pytest.log`, `evidence/rust_verify_summary.json` (elapsed and load ms), `docs/test-counts.md`, `docs/submission-checklist.md` §4; generation rejections per reason (`evidence/benchmark_manifest.json`); eval latency and tokens for dev pilots (`evidence/pilot_report.md`) | met (acceptance rates per level are not in `run_stats.json`; disclosed in `docs/limitations.md`) |
| B8 | Validation evidence: "failure cases" (pipeline) | G | rejected generation attempts by reason, with the 4 `render_validation` examples (`docs/validation.md`, `evidence/benchmark_validation_report.json`); fault matrix rows (`evidence/fault_matrix.json`, 21/21); 0 quarantined tasks; confirmed audit findings with status (`docs/limitations.md`); known defects pinned by strict-xfail tests (`tests/unit/test_reliability_eval.py`) | met |
| B9 | Validation evidence: "failure cases" (model) | G | `docs/technical-report.md` §7 (misreading attribution, per-family/level errors, failure explorer), `docs/failure-analysis.md` (exploratory taxonomy of 105 + 7 image errors; 45% of errors unexplained), `evidence/analysis/failure_cases/` | met (2026-12-05) |
| B10 | Validation evidence: "documented manual fixes" | G | `docs/technical-report.md` §10c (complete record: no output hand-edited; every manual step by kind); `docs/tracker.md` "Manual fixes log"; `docs/validation.md` "Manual checks" | met |
| B11 | Mutation testing ("strongly recommended") | G | code: `evidence/mutation_testing_solvers.md` (mutmut on both solvers, 95.0%, 19 survivors classified equivalent), `tests/unit/test_solver_mutation_guard.py`; data: `evidence/fault_matrix.json` (21/21) | met (validators, reconstructor, generator and evaluation code not mutation-tested; disclosed) |
| B12 | Technical explanation: "design decisions" | G | `docs/technical-report.md` §10a; `docs/decisions.md` (ADR-001–010); `docs/architecture.md` | met |
| B13 | … "core assumptions" | G | `docs/technical-report.md` §10a (seven assumptions); `docs/semantics.md`; `docs/limitations.md` | met |
| B14 | … "reused components" | G | `docs/technical-report.md` §10b (versions and licences); `docs/disclosure.md` (full table) | met |
| B15 | … "model choices" | G | `docs/technical-report.md` §10d; `docs/disclosure.md` "Models evaluated"; `configs/eval.gemini.toml`; `evidence/gemini_models.json`; freeze record `docs/methodology.md` §12.1, `evidence/freeze/` | met (choice and rationale; `gemini-4-hydrogen` deferred to the finalist stage, not frozen, no test-split request; `docs/future-evaluation.md`) |
| B16 | … "task variation strategies" | G | `docs/technical-report.md` §10e; `docs/dataset.md` (levels, families, balancing, traps, pairs); `docs/challenge-direction.md` | met |
| B17 | Walkthrough demo: "A video demonstration showing the pipeline operating end-to-end" | G p. 3 | script with exact commands: `docs/demo-script.md` (5 min) | **participant-only** (required; NOT yet recorded, planned 2026-12-06) |

## C. Judging (G p. 3; P weights)

| # | Requirement | Src | Artifact / evidence | Status |
|---|---|---|---|---|
| C1 | "Judges will execute submissions in a standardized Docker environment" | G | `Dockerfile`, `docker/entrypoint.sh`, `.dockerignore`; `evidence/docker/` (clean build, test, offline demo as non-root, Rust image, linux/amd64); macOS = Linux hashes (`evidence/docker/cross_platform_hashes.txt`); `docker run --network none visuforge test` re-run 2026-12-04 at `28fe62e`: exit 0 | met (judges' network/GPU policy unknown; `demo` and `test` need neither) |
| C2 | "Automated pipeline reliability takes precedence over manual output corrections" | G | one-command pipeline (`visuforge demo`, `generate`, `validate`); deterministic regeneration reproduces all hashes (`evidence/benchmark_regen_check.txt`); no hand-edited output (`docs/technical-report.md` §10c) | met |
| C3 | "strict adherence to the validation matrix" (Harbor nop/oracle) | G | Track 2 analogue: `visuforge validate` (15 checks from files, `evidence/validation_summary.json`) and the fault matrix | **not-applicable (Track 1)**; analogue met (`docs/compliance.md` discrepancy 8) |
| C4 | "test suite integrity" | G | no test weakened (`CLAUDE.md` rule); known defects kept as strict xfail, not deleted (`tests/unit/test_reliability_eval.py`); skips in Docker are environment-only and named in the log | met |
| C5 | Task quality and novelty: realism, requirement clarity, meaningful variation; P weights (Working Implementation 25, Accuracy & Validation 25, Meaningful Variation 20, Originality & Engineering 15, Practical Impact & Clarity 15) | G, P | `docs/compliance.md` "Evaluation criteria → strongest evidence"; `docs/semantics.md` (requirement clarity); `docs/technical-report.md` §2, §10e | met (synthetic, clean style; disclosed) |

## D. Administrative (G p. 4; P; D)

| # | Requirement | Src | Artifact / evidence | Status |
|---|---|---|---|---|
| D1 | "Teams of 1 to 4 individuals"; P: "solo or teams of up to 4" | G, P | git history shows one participant | **participant-only** (confirm registration) |
| D2 | Security scope: no vulnerability tasks, malicious code, or "tests requiring external network access or real credentials" | G | tests and demo run under `--network none` with no keys (`docs/submission-checklist.md` §4); provider tests use mock transports | met |
| D3 | "all tools and models are declared in the technical documentation" (worded for Track 1) | G | `docs/disclosure.md` (Claude Code + Claude Opus 5.5; agents; tools; Gemini models; probes); `docs/technical-report.md` §10d; git trailers checked (47/47 `Co-Authored-By: Claude Opus 5.5`) | met |
| D3b | Confirm no undeclared AI tool or model was used outside the repository's record | — | `docs/disclosure.md` "Participant to confirm" | **participant-only** |
| D4 | API keys "kept in environment variables" (Track 1 list; followed anyway) | G p. 2 | `.env.example`; `.env` git- and docker-ignored; `api_key_env` in `configs/eval*.toml` | met |
| D5 | "Finalist teams will present live on December 20" | G p. 4 | `docs/demo-3min.md` | **participant-only** (if shortlisted) |
| D6 | Submit "via your Participant Dashboard" | P | — | **participant-only** |
| D7 | Deadline: page "11:59 PM IST", dashboard "11:55 PM IST", 6 Dec 2026 | P, D | `docs/compliance.md` discrepancy 1 (use 11:55 PM) | **participant-only** |
| D8 | Official submission form (the Hack2skill dashboard; the four-page guide is not a fillable template) | D | not available to agents | **participant-only** (pending) |
| D9 | Eligibility: "aged 18 and above from across India" | P | — | **participant-only** |

## E. Track 1 only (G pp. 1–3): not applicable

All rows are **not-applicable (Track 1)**. The earlier discrepancy between the dashboard's mention of compulsory
repositories and Harbor v0.25.x and the guide's assignment of these items to Track 1 is **RESOLVED by written
organizer confirmation (2026-12-05)**: they apply to Track 1 only, and Track 2 may use its own pipeline
(`docs/compliance.md` discrepancy 2).

| # | Track 1 requirement | Note |
|---|---|---|
| E1 | Choose one starter repository (pallets/click, colinhacks/zod, open-source-parsers/jsoncpp) | Track 2 chooses its own image family (A5) |
| E2 | Starting commit, full hash in `task.toml` as `base_commit`; features must not exist upstream | no upstream repository is modified |
| E3 | Generated tasks run in the chosen repository's language and test runner | tasks are images + questions |
| E4 | Harbor 0.25.x (`pip install "harbor==0.25.*"`), Harbor CLI on PATH | not required for Track 2 (organizer confirmation, 2026-12-05) |
| E5 | Task package: `instruction.md`, `solution/`, `tests/` with `fail_to_pass.json` / `pass_to_pass.json`, `environment/`, `task.toml` | VisuForge's package is `public/` + `private/` + `manifest.json` (`docs/dataset.md`) |
| E6 | Baseline (nop) check, expected reward 0.0 | analogue: fault matrix clean baseline passes (`evidence/fault_matrix.json`) |
| E7 | Oracle check, expected reward 1.0 | analogue: Solver A/B and Rust agree on every reference |
| E8 | Reward rule (regression fail → 0.0; share of passing feature tests; null = environment crash) | VisuForge scores accuracy per task; infrastructure failures are separate statuses (methodology §7, §11b.1) |
| E9 | "5 distinct, substantively different tasks from a single repository" | Track 2 variation: B16 |
| E10 | Feature development only; no bug-fix tasks; never start from a modified repository | — |
| E11 | Git installed to clone target repositories and generate patches | — |

## Gaps that need code or files outside documentation ownership

None of these blocks submission; each is owned by another workstream.

| Gap | Owner | Fix |
|---|---|---|
| Acceptance rates per level not recorded in `run_stats.json` (audit F7) | core (`dataset.py`) | add per-level attempt/accept counters (timing file only, not the manifest) |
| Harbor task wrapper | n/a | not needed: organizers confirmed on 2026-12-05 that Harbor applies to Track 1 only (`docs/compliance.md` discrepancy 2) |
| Mutation testing beyond the solvers (validators, reconstructor) | core | optional; disclosed |

## Our additions beyond the requirements

Not required by P or G; listed separately so they are not mistaken for mandatory items.

| Addition | Artifact | Evidence |
|---|---|---|
| Independence by different input (SVG reconstruction), enforced by an import test | `reconstruct.py`, `solvers/independent.py`, `tests/unit/test_independence.py` | `evidence/pytest.log` |
| Pixel probes on the PNG | `validate/pixels.py` | fault rows `valve_painted_png_only`, `junction_dot_erased_png` |
| Computed trap taxonomy and within-scene matched groups | `solvers/primary.py`, `tasks.py` | 37 groups, `matched_groups` 37/37 |
| Counterfactual pairs with pixel localisation | `counterfactual.py` | 90 pairs, `counterfactual` 90/90 |
| Shortcut baselines and the Directional Shortcut Challenge (supplementary dataset, 40 tasks) | `src/visuforge/shortcuts/`, `configs/challenge_direction.toml`, `scripts/challenge_gate.py` | `evidence/shortcut_baselines_benchmark.md`, `evidence/challenge_direction/` (gate PASS; model result S1 29/36, `docs/methodology.md` §13.3) |
| Pre-registration with per-model hash freeze | `docs/methodology.md`, `evidence/freeze/` | §12.1, §14.1 |
| Determinism, same machine and cross-platform | `derive_seed`, pixel-hash image ids | `evidence/determinism.txt`, `evidence/docker/cross_platform_hashes.txt` |
| Rust cross-language verifier | `rust/verifier/` | `evidence/rust_verify_summary.json` |
| Adversarial audits by separate read-only AI agents (same model family as the builders; not independent humans) | `docs/audit/` | status per finding in `docs/limitations.md` |
| Offline static explorer and publication figures | `report/`, `scripts/paper_figures.py`, `docs/figures/` | `evidence/demo.log` |
| Blind human audit protocol and packet | `docs/human-audit.md`, `evidence/human_audit_packet_v2/` (v1 superseded) | packet prepared, audit NOT performed; internal enhancement, not a mandatory deliverable (answer key kept private, excluded from the public snapshot; see `docs/limitations.md`) |
| CI workflow | `.github/workflows/ci.yml` | never run (no remote) |

The final submission checklist is `docs/submission-checklist.md`.
