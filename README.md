# VisuForge

VisuForge generates simplified P&ID-style industrial flow diagrams containing tanks, valves, pumps, junctions and directed pipes. It tests AI understanding through questions about component counts, flow paths, connectivity, reachable tanks, and valve operations.

**▶ [Watch the VisuForge Demo Video](https://youtu.be/G3HqC3L-XWc)**

To ensure reliability, every question is independently checked by two solvers: one using the logical scene and another using a graph reconstructed from the rendered SVG. AI models receive only the diagram as a PNG, the question and the required answer format.

The project evaluates AI's ability to understand clean schematics and follow defined rules, rather than claiming readiness for real-world industrial P&ID applications.

Innodata AI Hackathon 2026 – Challenge 02, Track 2.

**Judges, 5-minute path** (offline,  no API keys; one-page guide: [`docs/JUDGES.md`](docs/JUDGES.md)):

```bash
uv sync --extra report
uv run visuforge demo                  # generate -> validate -> 21 faults -> MOCK eval -> challenge set + gate -> dashboard
open outputs/demo/report/index.html    # macOS `open`; any browser works
uv run pytest -q                       # optional; expected counts per environment: docs/test-counts.md
```

Docker: `docker build -t visuforge .`, then `docker run --rm --network none -v "$PWD/outputs:/app/outputs" visuforge demo`.

**What is verified** (pipeline properties, not model results):

| Claim | Evidence |
|---|---|
| 498 tasks on 240 scenes; same four hashes on regeneration and on macOS vs Linux | [`evidence/benchmark_manifest.json`](evidence/benchmark_manifest.json), [`evidence/docker/cross_platform_hashes.txt`](evidence/docker/cross_platform_hashes.txt) |
| Solver A (scene) and Solver B (drawn SVG only, cannot import the generator) agree 498/498; Rust re-check on the scene 498/498 | [`evidence/benchmark_validation_report.json`](evidence/benchmark_validation_report.json), [`evidence/rust_verify_summary.json`](evidence/rust_verify_summary.json) |
| `validate` re-derives everything from files: 0 issues; 21/21 injected faults detected | [`evidence/validation_summary.json`](evidence/validation_summary.json), [`evidence/fault_matrix.json`](evidence/fault_matrix.json) |
| Shortcut audit: an arrow-blind reader scores 421/439; a gated challenge set holds those readers to 0.47–0.58 | [`evidence/shortcut_baselines_benchmark.md`](evidence/shortcut_baselines_benchmark.md), [`evidence/challenge_direction/gate.json`](evidence/challenge_direction/gate.json) |
| Test suite passes on the host, in a fresh clone and in Docker | [`docs/test-counts.md`](docs/test-counts.md) |

Limits: the solvers share the semantics and question spec, and none reads the PNG (pixel probes only); the human
audit has not been done; the audits are by AI agents of the same model family that built the project; the
pre-registration timeline rests on local git timestamps (the published history is a snapshot), so it is self-attested.

**Model results** (one fully evaluated model, `gemini-3.5-flash-lite`, Gemini free tier; analysed 2026-12-05 with
frozen code after the pre-analysis attestation was submitted to OpenTimestamps (its Bitcoin proof is dated a few
minutes after the run began; `docs/attestation.md`); independently recomputed with 0 discrepancies).
All 604 pre-registered rows and 40 challenge rows are terminal (`ok`). Confirmatory, Holm over four tests:

| | Result | Verdict |
|---|---|---|
| H1 image needed | 0.78 with image vs 0.45 text-only (= the always-"no" baseline); p_holm 3e-6 | supported (validity check) |
| H2 harder levels | accuracy L1 0.98 → L5 0.57; family-standardised drop 0.29 (0.21–0.37) | supported |
| H3 traps vs matched controls | 0.65 vs 0.86 on 37 groups (10/2 discordant); p_holm 0.0498 | supported **at the margin**; from crossing and state traps, not direction groups |
| H4 counterfactual pairs | same answer 0.67 (invariance) vs 0.40 (sensitivity); p_holm 0.0498 | supported **at the margin**; not informative beyond per-item accuracy |

Supplementary (Directional Shortcut Challenge): 29/36 direction-sensitive tasks correct, above chance and above
every arrow-ignoring reader (best 21/36), but not above a one-arrow-per-subsystem oracle (32/36); 1/4
single-arrowhead pairs fully correct. `gemini-4-hydrogen` is deferred to the finalist stage (pilot only, no
results). Details: [`docs/methodology.md`](docs/methodology.md) §13, [`docs/technical-report.md`](docs/technical-report.md) §6–7,
[`docs/audit/statistical-audit-2026-12-05.md`](docs/audit/statistical-audit-2026-12-05.md). Every finding is
behavioural and comes from one model.

**Audit trail.** Separate read-only AI-agent audits (`docs/audit/`) found, among others, that the frozen benchmark's
layout runs left to right (97.6% of pipes), so an arrow-blind reader passes all 11 `ignore_direction` matched groups.
The frozen data was kept, how those groups are read was narrowed before any result was examined (methodology
§11b.3), and a separate gated challenge set was built ([shortcut audit](#auditing-the-benchmark-for-shortcuts)).
Every confirmed finding and its status: [`docs/limitations.md`](docs/limitations.md).

## Design in brief

- **Two solvers with different inputs.** Solver A computes answers on the logical scene with networkx.
  Solver B rebuilds the graph from the emitted SVG using only drawn geometry (shapes, fills, dots, arrowheads,
  line endpoints) and solves it with separate algorithms. A task is accepted only if both agree. Solver B and the
  SVG reconstructor cannot import the generator, the scene model or Solver A (enforced by a test). They are
  independent in code and input, not in semantics: both follow `docs/semantics.md` and share the question-spec types,
  and Solver B binds labels to symbols by SVG grouping.
- **Trap taxonomy.** Each question is re-solved under three misreading operators (crossing read as a joint,
  arrows ignored, valve/pump states ignored). If the answer changes, the task is tagged as a trap for that
  misreading. A tag requires a specific wrong answer, not just an ill-posed question. The confirmatory trap test uses
  **within-scene matched trap–control groups** (37 in the benchmark). Both questions are on the same image and
  family, and their tag sets differ by exactly one operator. The test is one exact McNemar test pooled over all
  operators. Because the benchmark's layout runs left to right, the "arrows ignored" groups test whether pipes are
  read as one-way, not whether arrowheads are read (methodology §11b.3).
- **Counterfactual pairs.** Sensitivity pairs change one element (toggle a valve or pump, reverse a pipe, remove
  a pipe) so the answer must change, and require the pixel difference to lie inside that element's region.
  Invariance pairs re-lay out or re-colour the same plant so the answer must not change.
- **Validation from files, a fault-injection matrix and code mutation testing.** `visuforge validate` re-derives every check from the
  files on disk. `visuforge faults` corrupts copies of a clean dataset in 21 ways and confirms each corruption
  is caught (21/21 on the benchmark). The solver modules were mutation-tested with mutmut (95.0%, measured at
  `cc8b5da`, before the audit-driven solver changes; not re-run since).
- **Optional Rust verifier.** A Rust re-implementation re-derives every reference answer from the same scene files
  Solver A reads (498/498 agree on the benchmark). It guards against implementation bugs, not input errors, and does
  not re-derive misread answers or trap tags.
- **Platform-independent ids.** Image ids are hashes of decoded pixels, so the benchmark hashes are identical on
  macOS and Linux (ADR-007, `evidence/docker/cross_platform_hashes.txt`).

## Quickstart

Local (Python 3.12, [uv](https://docs.astral.sh/uv/)):

```bash
uv sync --extra report
uv run pytest -q                                   # full test suite (counts per environment: docs/test-counts.md)
uv run visuforge demo                              # offline end to end, no API keys needed
open outputs/demo/report/index.html                # static explorer (macOS `open`; any browser works)
```

Docker:

```bash
docker build -t visuforge .
docker run --rm --network none -v "$PWD/outputs:/app/outputs" visuforge demo     # writes outputs/demo/
docker run --rm --network none visuforge test                                   # pytest inside the image (docs/test-counts.md)
docker build --target with-rust -t visuforge:rust .                             # optional: image with the Rust verifier
docker run --rm --network none -v "$PWD/outputs:/app/outputs" visuforge:rust \
    visuforge-verify /app/outputs/demo/dataset                                 # Rust verifier on the demo dataset
```

Test counts differ by environment (the image has no `evidence/`, `outputs/`, `git` or `node`, so some tests skip);
the measured counts and the reason for every skip and xfail are in `docs/test-counts.md`.

On Linux hosts add `--user "$(id -u):$(id -g)"` to the `demo` command so that files written to the bind-mounted
`outputs/` are owned by you, not by root. The demo needs no network (`--network none` works).

Run logs for these commands: `docs/submission-checklist.md` §4 and `docs/test-counts.md`; Docker audit, including
a non-root bind mount and a `linux/amd64` build: `evidence/docker/`, `docs/audit/docker-reproducibility.md`. The CI
workflow (`.github/workflows/ci.yml`) runs on the GitHub repository; the logs cited here are local runs.

## Build the benchmark

```bash
uv run visuforge generate --config configs/benchmark.toml --out outputs/benchmark --force   # ~80 s on an M1
uv run visuforge validate outputs/benchmark
uv run visuforge faults outputs/benchmark --out outputs/benchmark/fault_matrix.json   # committed copy: evidence/fault_matrix.json
uv run visuforge report build --dataset outputs/benchmark --evidence evidence --out outputs/report
```

Expected hashes and counts are in `docs/dataset.md` and `docs/methodology.md` §1 (public_tasks
`58f1ff00062a56a6…`, private_tasks `e6ceb5c4a63c1f91…`).

## CLI reference

| Command | What it does |
|---|---|
| `visuforge generate --config <toml> --out <dir> [--force]` | generate, render, validate and export a dataset |
| `visuforge validate <dir>` | re-validate a dataset from its files; exit 1 on any issue |
| `visuforge faults <dir> [--out <json>] [--work <dir>]` | fault-injection matrix (default out `evidence/fault_matrix.json`) |
| `visuforge demo [--out <dir>] [--config <toml>]` | generate → validate → faults → **mock** evaluation → Directional Shortcut Challenge build and gate → report with shortcut baselines, methodology and limitations views; offline |
| `visuforge eval run --dataset <dir> --config <toml> --out <run> [--provider <key>] [--condition image\|text_only] [--subset all\|tierA\|textB\|levels\|pilot] [--subset-seed N] [--limit N] [--dry-run]` | query a provider for each selected public task; cached and resumable; subsets never split matched groups or pairs |
| `visuforge eval score --run <run> --dataset <dir>` | score responses against private references → `scored.jsonl` |
| `visuforge eval metrics --run <run> --dataset <dir> [--compare-run <run>]` | write `metrics.json`; paired comparison with a second run |
| `visuforge eval estimate --dataset <dir> --config <toml> [--provider <key>] [--condition ...] [--limit N]` | call/token/cost estimate; makes no calls |
| `visuforge eval discover-gemini` | list Gemini models usable with `GEMINI_API_KEY`; optionally probes image input with a synthetic image |
| `visuforge eval freeze --dataset <dir> --config <toml> --provider <key> --tier <tier> --plan <cond:subset> ... --data-use <text>` | write the per-model freeze record; refuses while hashed analysis code is uncommitted; no calls |
| `visuforge eval hypotheses --dataset <dir> --run <run> [--run <run> ...] [--text-run <run>] --out <json>` | pre-registered H1–H4 with minimum-sample checks and Holm (confirmatory) |
| `visuforge report build --dataset <dir> [--run <run> ...] [--evidence <dir>] [--hypotheses <json> ...] --out <dir>` | build the static explorer (with the pre-registered hypotheses card) |
| `visuforge report figures --dataset <dir> --hypotheses <json> --label <name> [...] [--out <dir>]` | publication figures (SVG + PNG); mock input is watermarked |
| `scripts/run_plan.sh <provider> <out_root> [last_step]` | the pre-registered test-split steps in order; resumable; stops on quota |
| `scripts/hydrogen_resume.sh` | daily: `gemini-4-hydrogen` pilot → gate → freeze → tier A steps (after the freeze is committed) |
| `scripts/supplementary_analysis.py` | supplementary CIs and sensitivity analyses (not confirmatory, methodology §11b) |
| `visuforge shortcuts run <dataset> --out <dir> [--majority-from <dir>] [--name <stem>]` | deterministic shortcut baselines (idealised readers on scene files; exploratory, not model results) |
| `scripts/challenge_gate.py <dataset> [--out <json>]` | shortcut gate for the Directional Shortcut Challenge; exit 1 = rejected |
| `scripts/challenge_analysis.py <run_dir>` | methodology §14 S1/S2 analysis of a challenge run (supplementary) |

## Auditing the benchmark for shortcuts

Verified references show what the right answer is, not whether a reader that skips the intended cue can still get
it. Two offline commands check that (details: `docs/technical-report.md` §4a, `docs/challenge-direction.md`):

```bash
# shortcut baselines on the frozen benchmark (layout prior, undirected, spatial proximity, majority, ...)
# needs outputs/benchmark (see "Build the benchmark"); majority/question_only are fitted on outputs/dev,
# so generate it first, or the tool falls back to in-sample fitting and prints a NOTE
uv run visuforge generate --config configs/dev.toml --out outputs/dev --force
uv run visuforge shortcuts run outputs/benchmark --out outputs/shortcuts
# the Directional Shortcut Challenge: build, then gate (exit 1 if any arrow-ignoring reader scores > 0.60)
uv run visuforge generate --config configs/challenge_direction.toml --out outputs/challenge_direction --force
uv run python scripts/challenge_gate.py outputs/challenge_direction
uv run visuforge validate outputs/challenge_direction
```

Expected: with `outputs/dev` present, `outputs/shortcuts/baselines.json` equals
`evidence/shortcut_baselines_benchmark.json` (re-checked from a fresh clone at `26e92c4` on 2026-12-04: 0 differing
fields); the challenge regenerates with the four manifest hashes in
`evidence/challenge_direction/manifest.json`, the gate prints PASS (gated readers 0.47–0.58 on 36
direction-sensitive tasks; a one-arrow-per-subsystem reader, not gated, still scores 32/36), and `validate` exits 0.
These are dataset properties, not model results.

Results are reported in three tiers that are never mixed:

| Tier | Contents |
|---|---|
| Confirmatory | H1–H4 on the frozen benchmark (`docs/methodology.md` §3, §12); the 11 `ignore_direction` groups are read as bidirectional reading, not arrow reading (§11b.3) |
| Supplementary | terminal-rows-only estimates (§11b.2), H3 on the other 26 groups (§11b.3 item 2), and S1/S2 on the Directional Shortcut Challenge (§14); pre-specified, no Holm adjustment with H1–H4 |
| Exploratory | shortcut baselines and behavioural agreement, misreading attribution, legend-scope and plant-cluster analyses |

Model results in every tier are pending (see the status at the top).

## Running a real evaluation

These commands call paid or quota-limited APIs and need keys; they were not part of the 2026-12-04 offline
check. The offline equivalent with the mock provider (`--config configs/eval.mock.toml --provider mock_random`)
was run and is listed in `docs/submission-checklist.md` §4.

Used for the Gemini free tier only (`configs/eval.gemini.toml`, `scripts/run_plan.sh`): `gemini-3.5-flash-lite`
tier A+B (collection complete); `gemini-4-hydrogen` partial at best (see the status at the top). No Anthropic or OpenAI model has been run
(no paid API approved). The generic protocol
(`docs/methodology.md` §5–6), shown for another provider:

```bash
cp configs/eval.example.toml configs/eval.local.toml     # or configs/eval.gemini.toml for the Gemini free tier
export ANTHROPIC_API_KEY=...                             # keys only via environment (see .env.example)
uv run visuforge eval estimate --dataset outputs/benchmark --config configs/eval.local.toml --provider anthropic_opus
# 1. dev pilot (27 tasks); it must show zero `truncated` rows before freezing
uv run visuforge generate --config configs/dev.toml --out outputs/dev --force
uv run visuforge eval run --dataset outputs/dev --config configs/eval.local.toml --provider anthropic_opus \
    --subset pilot --out outputs/runs/dev_opus_image
# 2. uv run visuforge eval freeze ... ; append the record to docs/methodology.md §12 and commit
# 3. test run: full benchmark, or tierA / textB / levels on a free tier
for c in image text_only; do
  uv run visuforge eval run --dataset outputs/benchmark --config configs/eval.local.toml \
      --provider anthropic_opus --condition $c --subset all --out outputs/runs/opus_$c
done
uv run visuforge eval metrics --run outputs/runs/opus_image --dataset outputs/benchmark \
    --compare-run outputs/runs/opus_text_only
uv run visuforge report build --dataset outputs/benchmark --run outputs/runs/opus_image \
    --run outputs/runs/opus_text_only --evidence evidence --out outputs/report
```

Only `public/` (PNG, question, answer format) is sent to a model. Confirmatory hypotheses (H1 image > text-only
as a validity check, H2 family-standardised level effect, H3 pooled matched traps, H4 sensitivity vs invariance)
and the free-tier sampling tiers are in `docs/methodology.md`.

## Results

Model results: see the table at the top, `docs/methodology.md` §13 and `evidence/analysis/` (frozen outputs with
SHA256SUMS). Failure taxonomy and examples: `docs/failure-analysis.md`.

Validation results that do exist (`docs/validation.md`, `evidence/`):

| Check | Result | Evidence |
|---|---|---|
| Test suite | at `26e92c4`: host checkout 261 passed, 4 xfailed; fresh clone 257 passed, 4 skipped, 4 xfailed; Docker 252 passed, 9 skipped, 4 xfailed (xfails = known defects R1–R4; skips explained) | `docs/test-counts.md` |
| Benchmark | 498 tasks, 240 scenes, 90 pairs (60 sensitivity / 30 invariance), 37 matched groups, 0 quarantined | `evidence/benchmark_manifest.json` |
| Solver A / Solver B agreement | 498/498 | `evidence/benchmark_validation_report.json` |
| `validate` from files | ok, 0 issues | `evidence/validation_summary.json` |
| Fault injection | 21/21 detected | `evidence/fault_matrix.json` |
| Rust verifier | 498/498 agree | `evidence/rust_verify.log` |
| Shortcut baselines (exploratory) | arrow-blind layout-prior reader: 421/439 graph tasks, 22/22 `ignore_direction` matched-group members | `evidence/shortcut_baselines_benchmark.md` |
| Directional Shortcut Challenge (supplementary) | 40 tasks; gate PASS (gated readers 0.47–0.58); `validate` 0 issues; Solver A/B and Rust 40/40 | `evidence/challenge_direction/` |
| Determinism | same hashes on regeneration and on macOS vs Linux | `evidence/determinism.txt`, `evidence/benchmark_regen_check.txt`, `evidence/docker/cross_platform_hashes.txt` |
| Solver mutation testing (mutmut) | 95.0%, 19 survivors judged equivalent; measured at `cc8b5da`, before the audit-driven solver changes, not re-run | `evidence/mutation_testing_solvers.md` |

Flow answers are 68 `no` / 56 `yes`. Every flow trap is `no` by construction (`docs/methodology.md` §9), which is
why the trap test uses matched groups.

## Dashboard and demo

**Offline demonstration (works in a fresh clone; model results are MOCK, a pipeline test only):**

```bash
uv sync --extra report
uv run visuforge demo
open outputs/demo/report/index.html
```

**Reproduce the real `gemini-3.5-flash-lite` results and dashboard (fresh clone, no API key):**

```bash
git clone https://github.com/BarisPrespects-23849/VisuForge.git && cd VisuForge
scripts/reproduce_results.sh        # needs uv; runs on macOS or Linux
python3 -m http.server 8765 --bind 127.0.0.1 --directory outputs/dashboard   # http://127.0.0.1:8765
```

The script checks the checksums of the collected responses (`reproduction/runs/`), regenerates both datasets and
checks their hashes against the freeze record, validates them, reruns the cutoff analysis offline, requires the
statistics to equal `evidence/analysis/` (floats to 1e-12 relative, everything else exactly; otherwise it exits 1), and builds the dashboard in
`outputs/dashboard/`. It does not call any model. The analysis runs on the current code, which includes the
post-evaluation fixes R1–R4 (ADR-011); the frozen originals of the two changed files are in
`reproduction/frozen_code/`. Not reproducible from the public files: new model responses, and the failure-case
selection script (it reads the private human-audit key; its committed output is shown).

Samples: `examples/` (benchmark) and `examples/challenge_direction/` (supplementary challenge). Compliance,
including the organizers' Track 2 clarification: `docs/compliance.md`.

## Repository map

```
src/visuforge/
  scene.py generate.py layout.py          logical model, generator, placement + routing
  render/ (primitives, svg, raster)        display list → SVG and PNG
  reconstruct.py solvers/ (primary, independent)
  questions.py tasks.py dataset.py counterfactual.py
  validate/ (geometry, pixels, correspondence, dataset, faults)
  evaluate/ (prompt, providers, runner, parse, scoring) metrics.py
  shortcuts/ (deterministic shortcut baselines, exploratory)
  report/ (builder, static explorer) cli.py
configs/        generation configs (benchmark, dev, demo, sample, slice, challenge_direction) and eval configs
tests/          unit, property, integration, faults
rust/verifier/  optional Rust cross-language verifier
scripts/        rust_compare.py, make_audit_sheet.py, make_audit_packet.py, score_audit.py,
                challenge_gate.py, challenge_analysis.py, supplementary_analysis.py, run_plan.sh, ...
LICENSE         MIT
docs/           design and methodology documents (below)
evidence/       logs and JSON produced by real runs of the commands above (see evidence/README.md)
examples/       16 curated tasks on 6 images: matched trap–control groups, a sensitivity and an invariance pair
assets/fonts/   bundled DejaVu fonts and licence
Dockerfile, docker/entrypoint.sh, .github/workflows/ci.yml
```

## Submission and documentation

Deadline 6 December 2026, 11:55 PM IST (participant dashboard; the public page says 11:59 PM). The participant
guide requires five components, including a **walkthrough demo video** (linked at the top of this README; script
`docs/demo-script.md`). Requirement → artifact → status: `docs/submission-checklist.md`,
`docs/requirements-traceability.md`; official rules: `docs/compliance.md`.

| Document | Contents |
|---|---|
| `docs/problem.md` | real-world application, failure modes, how the generator represents them, scope |
| `docs/semantics.md` | the formal diagram semantics every answer follows |
| `docs/architecture.md` | pipeline, modules, independence contract, determinism, technology choices |
| `docs/dataset.md` | file formats, fields, IDs and hashes, splits, difficulty levels, families, traps, pairs |
| `docs/validation.md` | every validator, rejection statistics, fault matrix, tests, determinism, Rust agreement |
| `docs/methodology.md` | pre-registration v2: frozen artefacts, confirmatory hypotheses H1–H4, protocol, free-tier tiers, metrics |
| `docs/audit/` | audits by separate read-only AI agents (same model family as the builders; not independent humans): methodology and scoring, solvers and rendering, Docker, an adversarial judge audit, a reliability audit and a final judge review (2026-12-04) |
| `docs/test-counts.md` | measured test counts per environment (host, fresh clone, Docker), with every skip and xfail explained |
| `docs/related-work.md` | positioning against existing VQA, chart, diagram and P&ID benchmarks (primary sources) |
| `docs/results-template.md` | pre-registered result table layouts (filled values: methodology §13) |
| `docs/figures/` | publication figures, regenerated by `scripts/paper_figures.py` |
| `docs/challenge-direction.md` | the Directional Shortcut Challenge (supplementary, audit-driven): design, gate, validation |
| `docs/limitations.md` | known weaknesses, including every confirmed 2026-12-04 audit finding with its status |
| `docs/human-audit.md` | blind human audit protocol (packet ready; audit not performed) |
| `docs/failure-analysis.md` | evidence-backed taxonomy of real model errors, with selected examples |
| `docs/future-evaluation.md` | finalist-stage cross-model evaluation roadmap |
| `docs/audit/statistical-audit-2026-12-05.md` | independent recomputation of every reported number |
| `docs/decisions.md` | architecture decision records |
| `docs/rust-verifier.md` | the Rust verifier |
| `docs/disclosure.md` | AI tools used, human role, third-party licences |
| `docs/JUDGES.md` | one-page judge quick-start |
| `docs/submission-checklist.md` | every official requirement → artifact → status, verified 2026-12-04 |
| `docs/compliance.md` | official rules (public page, participant guide, dashboard), judging weights, discrepancies |
| `docs/requirements-traceability.md` | every requirement (public page, participant guide, dashboard) → artifact → status |
| `docs/tracker.md` | implementation status, test results, defects, blockers |
| `docs/demo-3min.md` | three-minute finale pitch |
| `docs/demo-script.md` | walkthrough video script (the video is required; 5 minutes) |
