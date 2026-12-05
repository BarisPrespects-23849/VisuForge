# VisuForge: judge quick-start (one page)

Innodata AI Hackathon 2026, Challenge 02 "Visual Task Factory". VisuForge generates process-flow schematics
(tanks, valves, pumps, junctions, directed pipes), asks connectivity and valve line-up questions about them,
derives every reference answer twice, by two solvers with different inputs (the scene, and a graph rebuilt from the
drawn SVG; independent in code and input, not in semantics), plus a Rust re-check on the scene, and evaluates
multimodal models on the PNG images only. It measures rule-following on simplified P&ID-style schematics under
stated rules, not readiness for real P&ID work (`docs/problem.md`).

**Model results (analysed 2026-12-05): one model, `gemini-3.5-flash-lite`** (Gemini API free tier), under a
pre-registered, hash-frozen protocol (`docs/methodology.md` §12; frozen code tag `frozen-eval-2026-12-03`). All 604
primary rows and 40 challenge rows are terminal `ok`. H1–H4 are all supported under the frozen rule; H3 and H4 sit at
the Holm margin (p_holm 0.0498) and are fragile, and H4 adds no information beyond per-item accuracy. On the
Directional Shortcut Challenge the model scores 29/36 on direction-sensitive tasks, above chance and above every gated
shortcut reader, but not above the two orientation oracles (32/36, 28/36), so arrowhead reading in general is not
established. Numbers: `docs/methodology.md` §13; failure taxonomy (exploratory, post hoc): `docs/failure-analysis.md`;
independent recomputation: `docs/audit/statistical-audit-2026-12-05.md`. `gemini-4-hydrogen` is deferred to the
finalist stage (pilot only, no test-split request). Everything else below about the pipeline and its verification is
not a model result. Mock-provider runs test the infrastructure only.

## 5-minute path (offline, no API keys)

Tested on macOS arm64 (Apple M1, uv, Python 3.12, Docker engine 29.6.1). Timings vary with machine load.

```bash
uv sync --extra report                     # < 1 s with a warm uv cache
uv run visuforge demo                      # ~1-2 min: generate -> validate -> 21 faults -> MOCK eval -> challenge set + gate -> report
open outputs/demo/report/index.html        # static explorer; any browser works (macOS `open`)
uv run pytest -q                           # optional, 2-5 min; expected counts: docs/test-counts.md
```

Or with Docker (no Python needed; the demo needs no network):

```bash
docker build -t visuforge .
docker run --rm --network none -v "$PWD/outputs:/app/outputs" visuforge demo   # writes outputs/demo/
docker run --rm --network none visuforge test                                  # pytest inside the image
```

Test counts differ between a full checkout, a fresh clone and the Docker image, because some tests need files or
tools that are absent there. `docs/test-counts.md` has the measured count for each environment and the reason for
every skip and xfail (the 4 xfails were recorded as known runner defects R1–R4, `docs/audit/reliability-2026-12-04.md`; R1–R4 were fixed and merged after the cutoff, ADR-011, so read `docs/test-counts.md` for current counts).

The demo prints five steps. Expect `73 tasks, 10 pairs, scenes 30`, `ok=True checks=648`,
`detected 21/21 injected faults`, a step labelled **MOCK evaluation (infrastructure test only; NOT model
performance)**, then `challenge: 40 tasks, gate PASS`. The dashboard then includes the Directional Shortcut
Challenge, the shortcut baselines (on the host: the committed benchmark evidence; in Docker, which has no
`evidence/`: computed on the demo dataset and labelled in-sample), and methodology and limitations views. On Linux add `--user "$(id -u):$(id -g)"` to `docker run ... demo` so the output is owned by you.

## What to look at (in this order)

| # | Look at | What it shows |
|---|---|---|
| 1 | `examples/README.md`, `examples/images/8ef293b727626065.png` | one diagram; a trap question and its matched control on the same image; the specific wrong answer a crossing-as-junction misreading gives |
| 2 | the explorer from the demo: Task explorer, Counterfactuals, Matched traps, Validation evidence tabs | stored references, Solver B agreement, trap tags, pixel-diff overlays on counterfactual pairs |
| 3 | `docs/technical-report.md` | the argument on one page, with pointers to the detailed docs; §10 answers the guide's technical-explanation topics (design decisions, assumptions, reused components, model choices, task variation, manual interventions) |
| 4 | `docs/methodology.md` §3, §11a–b, §12 | hypotheses H1–H4 and the freeze record, committed before the first test request |
| 5 | `evidence/README.md` | the command behind every evidence file |
| 6 | `docs/technical-report.md` §4a, `docs/challenge-direction.md` | the shortcut audit of the benchmark itself and the supplementary Directional Shortcut Challenge |
| 7 | `docs/limitations.md` | what the benchmark does not show, with every confirmed 2026-12-04 audit finding and its status |

## Claimed, with evidence you can check

| Claim | Evidence | Re-check it yourself |
|---|---|---|
| 498 tasks on 240 scenes, 90 counterfactual pairs, 37 matched trap–control groups, 0 quarantined | `evidence/benchmark_manifest.json` | `uv run visuforge generate --config configs/benchmark.toml --out outputs/benchmark --force` (~100 s) |
| Benchmark is deterministic: same four hashes on regeneration and on macOS vs Linux | `evidence/benchmark_regen_check.txt`, `evidence/docker/cross_platform_hashes.txt` | the clean-clone run on 2026-12-04 reproduced all four hashes (public_tasks `58f1ff00062a56a6…`) |
| Solver A (scene) and Solver B (drawn SVG only) agree on 498/498 | `evidence/benchmark_validation_report.json` | `uv run visuforge validate outputs/benchmark` (exit 0, 0 issues) |
| Solver B cannot import the generator, scene model or Solver A | `tests/unit/test_independence.py` | part of `uv run pytest -q` |
| Rust verifier agrees on 498/498 | `evidence/rust_verify_summary.json` | `docker build --target with-rust -t visuforge:rust .`, then `docker run --rm --network none -v "$PWD/outputs:/app/outputs" visuforge:rust visuforge-verify /app/outputs/benchmark` (498 agree on 2026-12-04) |
| 21/21 injected dataset faults are detected | `evidence/fault_matrix.json` | printed by `visuforge demo` (demo data); `uv run visuforge faults outputs/benchmark --out outputs/benchmark/fault_matrix.json` (~5 min) |
| Solver mutation score 95.0% (19 survivors classified equivalent); measured at `cc8b5da`, before the audit-driven solver changes, and covers the two solver modules only | `evidence/mutation_testing_solvers.md` | command and per-run counts are in that file (slow; not re-run since) |
| Tests pass (host, fresh clone, Docker) | `docs/test-counts.md` (measured counts, every skip explained); historic host log `evidence/pytest.log` | `uv run pytest -q` (4 xfailed = known defects R1–R4) |
| An arrow-blind "layout prior" reader passes all 22 members of the 11 `ignore_direction` matched groups and 421/439 graph tasks (a dataset property, found by audit; not a model result) | `evidence/shortcut_baselines_benchmark.md`, methodology §11b.3 | needs `outputs/benchmark` (row 1) and `outputs/dev`, on which `majority`/`question_only` are fitted: `uv run visuforge generate --config configs/dev.toml --out outputs/dev --force` (~20 s), then `uv run visuforge shortcuts run outputs/benchmark --out outputs/_shortcuts` (< 1 s). Without `outputs/dev` the tool fits those two in-sample and prints a NOTE, and their columns differ from the evidence. With it, `outputs/_shortcuts/baselines.json` equals the evidence JSON exactly (0 differing fields; checked from a fresh clone at `26e92c4` on 2026-12-04) |
| The Directional Shortcut Challenge (40 tasks) is designed so that the gated shortcut readers score near chance: every gated reader scores 0.47–0.58 on its 36 direction-sensitive tasks (in-sample, for this one realisation). A reader that reads one arrowhead per subsystem and assumes the rest is not gated and still scores 32/36. `validate` 0 issues; Solver A/B and Rust 40/40 | `evidence/challenge_direction/` | `uv run visuforge generate --config configs/challenge_direction.toml --out outputs/challenge_direction --force` (~6 s), then `uv run python scripts/challenge_gate.py outputs/challenge_direction` (prints PASS) and `uv run visuforge validate outputs/challenge_direction` |

## Three result tiers

| Tier | What | Status |
|---|---|---|
| Confirmatory | H1–H4 on the frozen benchmark (`docs/methodology.md` §3, §12). The 11 `ignore_direction` groups count as "bidirectional reading", not arrow reading (§11b.3) | H1–H4 supported (H3, H4 at the Holm margin); `docs/methodology.md` §13.1 |
| Supplementary | terminal-rows-only estimates (§11b.2); H3 on the 26 other groups (§11b.3 item 2); S1/S2 on the Directional Shortcut Challenge (§14), never pooled with H1–H4 | done; §13.2–13.3 |
| Exploratory | shortcut baselines, behavioural agreement, misreading attribution, legend-scope and plant-cluster analyses | baselines done (dataset properties); model parts and failure taxonomy done, post hoc: §13.2, `docs/failure-analysis.md` |

## Not claimed (yet)

- **One model only.** Results cover `gemini-3.5-flash-lite`; no cross-model comparison. `gemini-4-hydrogen` is
  deferred (`docs/future-evaluation.md`). H3 and H4 are supported only at the Holm margin and are fragile; H4 adds
  nothing beyond per-item accuracy (`docs/methodology.md` §13.1–13.2).
- **No human audit.** The blind packet v2 exists (`evidence/human_audit_packet_v2/`, 40 items from the test split,
  excluding the 23 scenes shown with answers in examples, figures or docs). The audit has not been performed, and its answer key is withheld from the public snapshot, though answers are recoverable by regenerating the benchmark (`docs/limitations.md`).
- **No claim about arrow reading from the frozen benchmark.** Its layout runs left to right, so arrow reading is
  tested only by the supplementary challenge set. There the model scores 29/36, above gated readers but not above a
  one-arrow-per-subsystem reader (32/36), so the result is consistent with that reading (`docs/methodology.md` §13.3).
- **CI.** `.github/workflows/ci.yml` runs on the private GitHub repository, including
  `scripts/reproduce_results.sh`.
- **Self-attested timeline.** The pre-registration and freeze times come from local git timestamps (the published
  history is a snapshot), so a judge cannot verify them independently. The pre-analysis attestation (23 files) was
  submitted to OpenTimestamps at 2026-12-05T06:31:47Z. Its earliest Bitcoin block is 06:40:48Z, after the analysis
  began (06:32:29Z), so the proof does not independently show that it preceded the analysis, and it says nothing
  about the earlier pre-registration (`docs/attestation.md`).
- **No independent human review.** The audits in `docs/audit/` were done by separate read-only AI agents of the
  same model family that built the project, not by independent people.
- **No cross-model comparison at submission.** Realistically one free-tier "lite" model (`gemini-3.5-flash-lite`);
  `gemini-4-hydrogen` is deferred to the finalist stage.
- **Not isolation planning.** The `isolation` family asks which tanks lose supply if one named valve closes; a
  stopped pump blocks flow by stated rule; no check valves, line numbers or multi-sheet drawings
  (`docs/problem.md`).
- **Synthetic, clean style.** The diagrams are simplified P&ID-style schematics, not scanned drawings.

## Where everything lives

| Need | Path |
|---|---|
| Setup and CLI reference | `README.md` |
| Requirement -> artifact -> status | `docs/requirements-traceability.md` (full matrix), `docs/submission-checklist.md` (final checklist) |
| Official rules (public page, participant guide, dashboard) and discrepancies | `docs/compliance.md` |
| Problem and real-world use | `docs/problem.md` |
| Diagram semantics (the rules every answer follows) | `docs/semantics.md` |
| Architecture and decisions | `docs/architecture.md`, `docs/decisions.md` |
| Dataset format, levels, families, traps, pairs | `docs/dataset.md` |
| Validators and their results | `docs/validation.md`, `evidence/` |
| Test counts per environment, every skip and xfail explained | `docs/test-counts.md` |
| AI tools and models used, human role, licences | `docs/disclosure.md` |
| Manual interventions (none to outputs) | `docs/technical-report.md` §10c |
| Walkthrough video script | `docs/demo-script.md` |
