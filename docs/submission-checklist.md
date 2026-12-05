# Submission checklist (updated 2026-12-05; the submission is NOT complete: video not yet recorded)

**Deadline: 6 December 2026, 11:55 PM IST** (per participant dashboard, reported by the participant on
2026-12-04; the public page says 11:59 PM; use the earlier time, `docs/compliance.md` discrepancy 1). Submit "via
your Participant Dashboard".

Sources: the public page (https://hack2skill.com/event/innodata), the organizer's participant guide (PDF, cited
by page in `docs/compliance.md`, not copied here) and the dashboard as reported by the participant. The full
requirement → artifact → status matrix is `docs/requirements-traceability.md` (52 rows: 31 met, 0 partial,
0 pending-results, 9 participant-only, 12 not applicable to Track 2).

**Model results are present** (analysed 2026-12-05 at the pre-registered cutoff, `docs/methodology.md` §11b and §13; `evidence/analysis/`; `docs/failure-analysis.md`): one model, `gemini-3.5-flash-lite`; H1–H4 supported, H3 and H4 at the Holm margin. **The submission is NOT complete**: the walkthrough video is not recorded and the human audit is not performed.

**Deliverable status (2026-12-05):** source code present; sample outputs present; validation evidence present;
technical documentation finalised 2026-12-05; walkthrough video NOT yet recorded (planned 2026-12-06). Primary
model evidence: the frozen `gemini-3.5-flash-lite` evaluation (604 terminal test rows, all ok) and the frozen
Directional Shortcut Challenge (40 rows, all ok); the confirmatory findings rest on one fully evaluated model
(limitation). `gemini-4-hydrogen` is deferred to the finalist stage (`docs/future-evaluation.md`).

## 1. Participant-only blockers (agents cannot do these)

| # | Item | Why it blocks | How |
|---|---|---|---|
| 1 | **Record and upload the walkthrough video (NOT yet recorded; planned 2026-12-06)** | the guide (p. 3) lists "Walkthrough Demo: A video demonstration showing the pipeline operating end-to-end" among the components "Both tracks must submit" | follow `docs/demo-script.md` (5 min, exact commands); state on screen that model results are pending if they are |
| 2 | **Make the code reachable by judges** (public repository or archive) | "Clean repository containing complete setup and execution instructions" (guide p. 3); done 2026-12-05 on the participant's authorization | sanitized snapshot at github.com/BarisPrespects-23849/VisuForge; audit key excluded (§6) |
| 3 | **Fill the official submission form** on the Hack2skill dashboard (distinct from the VisuForge product dashboard; the four-page PDF is a technical guide, not a template) | the form is not available to agents; its fields are unknown | fill from this file and `docs/requirements-traceability.md`; note any field without an artifact |
| 4 | **Submit on the Participant Dashboard before 11:55 PM IST, 6 Dec 2026** | the only accepted channel | leave margin for uploads |
| 5 | Confirm the AI-tool declaration is complete | the guide asks that "all tools and models are declared" | `docs/disclosure.md` "Participant to confirm" |
| 6 | Confirm team size and eligibility as registered | guide p. 4; page eligibility | — |
| 7 | ~~Ask organizers about the Harbor / starter-repository section~~ **RESOLVED 2026-12-05** | written organizer confirmation: starter repositories and Harbor v0.25.x apply to Track 1 only; Track 2 may use its own pipeline | recorded in `docs/compliance.md` discrepancy 2; nothing further to do |

## 2. Package contents (final checklist)

| # | Item | Artifact | Status |
|---|---|---|---|
| 1 | Runnable source code | `src/visuforge/`, `rust/verifier/`, `scripts/`, `configs/`, `tests/`, `pyproject.toml`, `uv.lock`, `LICENSE` (MIT) | done; fresh clone runs (§4) |
| 2 | Clean Docker execution | `Dockerfile`, `docker/entrypoint.sh`, `.dockerignore`; `evidence/docker/` | done: `demo` and `test` with `--network none` (§4; re-run 2026-12-04 at `28fe62e`, exit 0) |
| 3 | Generated benchmark samples | `examples/` (16 tasks, 6 images, `examples/README.md`); full benchmark regenerates in ~80–100 s with the hashes in `evidence/benchmark_manifest.json` | done |
| 4 | Supplementary challenge dataset | `configs/challenge_direction.toml`, `docs/challenge-direction.md`, `evidence/challenge_direction/` (manifest hashes, gate, validate log, Rust 40/40); regenerates in ~6 s | dataset done; model results present (S1 29/36, `docs/methodology.md` §13.3) |
| 5 | Validation and mutation-testing evidence | `evidence/` (index `evidence/README.md`), `docs/validation.md`, `evidence/fault_matrix.json` (21/21), `evidence/mutation_testing_solvers.md` (95.0%) | done for the pipeline |
| 6 | Documented manual fixes | `docs/technical-report.md` §10c, `docs/tracker.md` "Manual fixes log" | done (no output hand-edited) |
| 7 | Technical report | `docs/technical-report.md` (§10 answers the guide's five technical-explanation topics) | done; Abstract, §6 Results and §7 Failure analysis finalised 2026-12-05 |
| 8 | Architecture diagrams | `docs/figures/fig1_pipeline.png` (+ `.svg`), `docs/architecture.md` (pipeline diagram), figures 2–6 in `docs/figures/` | done |
| 9 | Judge quick-start | `docs/JUDGES.md` | done |
| 10 | Methodology | `docs/methodology.md` (pre-registration v2, addenda, freeze records, §14 challenge protocol) | done; §13 Results filled 2026-12-05 |
| 11 | Tool and model disclosures | `docs/disclosure.md`, `docs/technical-report.md` §10b, §10d | done; participant to confirm completeness (§1 item 5) |
| 12 | Known limitations | `docs/limitations.md` (every confirmed audit finding with status) | done |
| 13 | Walkthrough video script | `docs/demo-script.md` (5 min); finale pitch `docs/demo-3min.md` | script done; **video not recorded (participant-only, required)** |
| 14 | Final checklist | this file | done |
| 15 | Model evaluation findings | `docs/technical-report.md` §6–7, `docs/results-template.md`, `README.md` Results, `docs/methodology.md` §13, `evidence/analysis/`, `docs/failure-analysis.md` | **present** (2026-12-05; one model) |

## 3. Official items, verbatim

| Official item | Source | Artifact | Status |
|---|---|---|---|
| "a working AI solution for your chosen challenge" | page | `src/visuforge/`, `rust/verifier/`, `Dockerfile` | done |
| "source code", "setup instructions" | page | repository; `README.md`, `docs/JUDGES.md` | done locally; access is §1 item 2 |
| "sample outputs" / "generated tasks and model evaluation findings for Track 2" | page; guide p. 3 | `examples/`; `docs/technical-report.md` §6–7, `evidence/analysis/`, `docs/failure-analysis.md` | tasks present; findings present |
| "validation evidence" / "Test logs, execution metrics, failure cases, and documented manual fixes" | page; guide p. 3 | `evidence/`, `docs/validation.md`, `docs/technical-report.md` §10c | done |
| "Mutation testing … is strongly recommended" | guide p. 3 | `evidence/mutation_testing_solvers.md`, `evidence/fault_matrix.json` | done |
| "a brief technical explanation" / "design decisions, core assumptions, reused components, model choices, and task variation strategies" | page; guide p. 3 | `docs/technical-report.md` §10a–10e | done |
| "A video demonstration showing the pipeline operating end-to-end" | guide p. 3 | `docs/demo-script.md` | **participant-only** |
| "Judges will execute submissions in a standardized Docker environment" | guide p. 3 | `Dockerfile` | done |
| "A pipeline that generates synthetic images and visual questions." | page | `generate.py`, `questions.py`, `tasks.py` | done |
| "Verified answers to evaluate model responses." | page | Solver A + Solver B + Rust; `visuforge validate` | done |
| "A testing framework that reveals where multimodal AI succeeds or struggles." | page | `evaluate/`, `metrics.py`, explorer | framework done; findings present (`docs/methodology.md` §13, `docs/failure-analysis.md`) |

## 4. Judge path, run literally from a fresh clone (2026-12-04)

Rows without a note were run on 2026-12-04 at git `4c85949`, from a fresh `git clone` on macOS arm64 (Apple M1,
uv, Python 3.12, Docker Desktop engine 29.6.1); outputs went to a scratch clone, not to `evidence/`. Rows marked
*(added at …)* were run later that day in the working repository, as stated in the row. The `docker run … test`
failure in the table was fixed in `f548378` (see the rows below it).

| Command | Result |
|---|---|
| `uv sync --extra report` | pass |
| `uv run pytest -q` | pass: 202 passed in 115 s (at `4c85949`; superseded, current counts in `docs/test-counts.md`) |
| `uv run visuforge demo` | pass, ~66 s; writes `outputs/demo/report/index.html` |
| `uv run visuforge generate --config configs/slice.toml --out outputs/_ws3_check/slice --force` then `validate` | pass, exit 0 |
| `uv run visuforge generate --config configs/sample.toml --out outputs/_ws3_check/sample --force` then `validate` | pass, exit 0 (80 tasks) |
| `uv run visuforge eval run --dataset outputs/_ws3_check/sample --config configs/eval.mock.toml --provider mock_random --out outputs/_ws3_check/runs/mock_image`, then `eval score`, `eval metrics` | pass; output labelled `mock: true` (not model performance) |
| `uv run visuforge report build --dataset outputs/_ws3_check/sample --run outputs/_ws3_check/runs/mock_image --evidence evidence --out outputs/_ws3_check/report` | pass |
| `uv run visuforge generate --config configs/benchmark.toml --out outputs/benchmark --force` | pass, 82–100 s; four hashes equal the committed manifest |
| `uv run visuforge validate outputs/benchmark` | pass, exit 0 |
| `uv run visuforge faults outputs/benchmark --out outputs/benchmark/fault_matrix.json` | pass: 21/21 detected, 5 min 19 s |
| `uv run visuforge report build --dataset outputs/benchmark --evidence evidence --out outputs/report` | pass: 498 tasks, 90 pairs, 0 model series |
| `docker build -t visuforge .` | pass |
| `docker run --rm --network none -v "$PWD/outputs:/app/outputs" visuforge demo` | pass |
| `docker run --rm --network none visuforge test` | **FAIL: 2 failed, 199 passed, 1 skipped.** `tests/unit/test_score_audit.py` reads files under `evidence/`, which `.dockerignore` excludes from the image. The tests were added (`8010bc9`) after the Docker audit (`1015809`), so `evidence/docker/` predates this. Local `uv run pytest -q` is unaffected. An uncommitted fix by another workstream is in the working tree (module-level `skipif` when the files are absent); applied to the clone, the image gave **199 passed, 3 skipped**. A first run with the fix, under heavy concurrent CPU load, failed `test_generation_is_deterministic` once; it passed when re-run alone and in a second full run, so it is recorded as a possible load-sensitive flake |
| `docker build --target with-rust -t visuforge:rust .` | pass |
| `docker run --rm --network none -v "$PWD/outputs:/app/outputs" visuforge:rust visuforge-verify /app/outputs/demo/dataset` | pass: 73 agree, 0 disagree |
| same, on `/app/outputs/benchmark` | pass: 498 agree, 0 disagree |
| `uv run pytest -q` (at `a158370`) | pass: 254 passed, 4 xfailed (strict xfail = deferred defects R1–R4), 129 s (superseded; current counts in `docs/test-counts.md`) |
| *(added at `efeab16`)* `uv run visuforge shortcuts run outputs/benchmark --out outputs/_docs_check/shortcuts` | pass, < 1 s; `baselines.md` equals `evidence/shortcut_baselines_benchmark.md` except the dataset-path line. This holds only when `outputs/dev` exists (the working repository had it); in a fresh clone generate `configs/dev.toml` first, see `docs/JUDGES.md` |
| *(added at `efeab16`)* `uv run visuforge generate --config configs/challenge_direction.toml --out outputs/_docs_check/challenge_direction --force` | pass, ~6 s; four manifest hashes equal `evidence/challenge_direction/manifest.json` |
| *(added at `efeab16`)* `uv run python scripts/challenge_gate.py outputs/_docs_check/challenge_direction` | pass: `GATE PASS`; reader scores and pair counts equal `evidence/challenge_direction/gate.json` |
| *(added at `efeab16`)* `uv run visuforge validate outputs/_docs_check/challenge_direction` | pass, exit 0, 0 issues |
| *(added at `efeab16`)* mock `eval run` on the challenge (`--provider mock_random`), then `uv run python scripts/challenge_analysis.py <run> --dataset outputs/_docs_check/challenge_direction` | pass; output labelled mock (not model performance) |
| *(added 2026-12-04, documentation audit)* `docker build -t <tag> .` then `docker run --rm --network none <tag> test`, on the working tree at `28fe62e` (which also held uncommitted edits by the report workstream under `src/visuforge/report/`) | pass, exit 0: **245 passed, 9 skipped, 4 xfailed** in 171 s. Skips are environment-only: no `node`, no `evidence/`, no `git`, no `outputs/benchmark`, no mock rehearsal run inside the image. The build was fully cached; the temporary tag was removed afterwards |


## 5. Open items (non-blocking)

| Item | Severity | Owner | Note |
|---|---|---|---|
| Technical report Abstract, §6, §7; `README.md` Results; methodology §13 | done | core | filled 2026-12-05 from the cutoff analysis |
| `gemini-4-hydrogen` pilot and freeze | medium | coordinator | **DEFERRED to the finalist stage** (organizer credits). 10-task dev pilot: 9/10 ok, 1 `api_error` (HTTP 503) after retries; no freeze record; no test-split request ever made; the queued retry was a session-only waiter that no longer exists. Pilot is an infrastructure check, not a result. Plan: `docs/future-evaluation.md` |
| Directional Shortcut Challenge model runs (§14) | medium | coordinator | done: 40/40 ok, S1 29/36 (`docs/methodology.md` §13.3) |
| Reliability defects R1–R4 | done | core | fixed and merged after IDENTICAL comparison (ADR-011, `evidence/analysis/r1r4_compare/`); frozen code at tag `frozen-eval-2026-12-03` |
| Audit findings M3, m3, m7 | medium/low | core | M3 mitigated by `visuforge raster-check`; m3, m7 open; status in `docs/limitations.md` |
| `test_generation_is_deterministic` failed once in Docker under heavy load | low | core | not reproduced in later runs |
| Human audit (internal enhancement, not a mandatory deliverable) | medium | participant + auditor | packet prepared (40/40 ids); **NOT performed** |
| CI run observed | low | participant | needs a remote |
| `visuforge faults` on a missing directory prints a raw traceback | low | core | UX only |

## 6. Do not include in a public upload

`.env` (git-ignored), `outputs/` (git-ignored; regenerable), `mutants/` (git-ignored). `evidence/AUDITOR_DO_NOT_OPEN/`
holds the human-audit answer keys (v1 and v2). They are committed in the private repository only;
`scripts/make_submission_snapshot.sh` removes them from the public snapshot, and its commit history does not include
them. Run the audit with packet v2 before publishing where possible (`docs/human-audit.md`).
