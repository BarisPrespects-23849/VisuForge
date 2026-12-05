# Three-minute demo (finale pitch)

For the finale showcase slot: "Finalist teams will present live on December 20" (participant guide p. 4); format
and length are not stated on the page or in the guide (`docs/compliance.md`). This is not the required walkthrough
video; that is `docs/demo-script.md`.
One screen: the dashboard (`outputs/report/index.html`) on the left, a terminal on the right. Target times in
brackets. Every number spoken is in an evidence file named below. Model results are read **only** from the
cutoff analysis (`outputs/analysis/*.json`, methodology §11b.1). If a unit did not finish, say "not tested" and
give the coverage.

| # | Time | Say (one sentence each) | Show | Evidence |
|---|---|---|---|---|
| 1 | 0:00 | Engineers read process diagrams to trace where material can go; on these simplified schematics, one misread crossing or closed valve flips the answer. | `examples/images/8ef293b727626065.png` | `docs/problem.md` |
| 2 | 0:15 | A model can score well on ordinary accuracy while taking shortcuts: treating a crossing as a joint, ignoring arrows or valve state. | the trap question next to its control on the same image | `examples/README.md` (group `mg_5bf3f9a7dc3b`) |
| 3 | 0:35 | VisuForge generates these diagrams, questions and answers automatically: five levels, six question families, any seed. | terminal: `uv run visuforge demo` (already run; scroll the log) | `evidence/demo.log` |
| 4 | 0:55 | Every reference answer is derived twice, by a Python solver on the scene and a second solver that sees only the drawn SVG and cannot import the generator, then re-checked in Rust. | Overview tiles: 498/498 agreement | `evidence/benchmark_validation_report.json`, `evidence/rust_verify_summary.json` |
| 5 | 1:15 | Counterfactual pairs change one drawn element: if the truth changes, a model that is really looking must change its answer; if only the layout changes, it must not. | Counterfactuals tab, diff overlay on a `toggle_gate` pair | 60 sensitivity + 30 invariance pairs |
| 6 | 1:35 | Matched trap–control questions on the same image isolate one misreading at a time, and we pre-registered the test before asking any model. | Matched traps tab; `docs/methodology.md` §12 freeze record | 37 groups; freeze commit `ae2f078` |
| 7 | 1:55 | It is engineered to be checked: 21 of 21 injected faults caught, 95% mutation score on the solvers (measured before later solver changes), identical pixels on macOS and Linux. | Evidence tab | `evidence/fault_matrix.json`, `evidence/mutation_testing_solvers.md`, `evidence/docker/cross_platform_hashes.txt` |
| 8 | 2:15 | Results on real Gemini models: [read the H3 and H4 rows of the hypotheses card exactly as stated, with coverage]. | Pre-registered hypotheses card; `fig_h3_matched_traps` | `outputs/analysis/*.json` |
| — | 2:45 | Close: the contribution is the factory. A new seed gives a fresh, verified split in minutes, so contamination does not end the benchmark. | README tour | ADR-009b |

If no cutoff analysis exists (any unit not complete, or the analysis not run), row 8 becomes: "Model results are
not in yet. The protocol, prompt, settings and benchmark were hash-frozen before the first test request, so the
numbers cannot be tuned after the fact." Show the §12 freeze record instead of the card. Do not show anything from
`outputs/runs/`.

Before the slot: build the dashboard without a mock run (`uv run visuforge report build --dataset outputs/benchmark
--evidence evidence --out outputs/report`, verified 2026-12-04), then add `--run` and `--hypotheses` only for
real, complete units. Rehearse once against a stopwatch; the table adds up to 3:00 with no slack.

Rules for the speaker:
- Say "not supported" or "not tested" when that is what the JSON says. A null result is a finding: say what it rules
  out, at the stated power (methodology §3 H3, power).
- Never call a 503 or quota stop a model error: those are infrastructure failures (§11b.1).
- No mock number on screen. The mock banner must not be visible in the build used for the demo.
