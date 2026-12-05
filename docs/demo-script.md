# Walkthrough video script (required; target 5:00)

**The video is required.** The organizer's participant guide (p. 3) lists "Walkthrough Demo: A video demonstration
showing the pipeline operating end-to-end" among the five components that "Both tracks must submit"
(`docs/compliance.md` discrepancy 3). The guide gives no length; this script targets **5 minutes** and fits in
4:30–5:30. Only the participant can record and upload it.

What the video must show: the pipeline running **end to end on camera**: generate → validate from files → fault
injection → evaluation (mock, labelled) → report, plus how a reference answer is trusted. Everything below runs
offline with no API keys.

## Rules while recording

- Never show a mock number as model performance. Say "mock: random answers, an infrastructure test" whenever the
  mock step or a mock series is on screen.
- Model results: show them only if the cutoff analysis exists (`outputs/analysis/*.json`, methodology §11b) and
  read them exactly as the JSON states, including "not tested". Otherwise say the sentence in 4:15.
- Do not open anything under `outputs/runs/` on camera.

## Before recording (about 3 minutes, off camera)

```bash
cd VisuForge
uv sync --extra report
uv run visuforge generate --config configs/benchmark.toml --out outputs/benchmark --force   # ~80-100 s, used at 3:30
rm -rf outputs/demo                                                                         # so the demo runs fresh on camera
```

Layout: a terminal (large font) on the left, a browser on the right. Have `examples/images/8ef293b727626065.png`
open in a tab.

## 0:00–0:25 Problem

- Show `examples/images/8ef293b727626065.png`.
- Say: "Engineers read diagrams like this to trace where material can go. A model that reads a crossing as
  a joint, a closed valve as open, or ignores an arrow gives a confident wrong answer. VisuForge generates
  simplified diagrams like this with answers checked by two solvers that read different inputs, and measures which
  cue a model misreads. It tests rule-following on clean schematics, not real P&ID engineering."

## 0:25–1:40 The whole pipeline, one command, live

```bash
uv run visuforge demo
```

(Docker alternative with the same output: `docker build -t visuforge .` beforehand, then
`docker run --rm --network none -v "$PWD/outputs:/app/outputs" visuforge demo`.)

Narrate the five steps as they print (about 1–2 minutes; expected lines are in `evidence/demo.log`, plus the challenge line in step 5):

1. `[1/5] generate`: "73 tasks, 10 pairs, scenes 30": graphs, layout, rendering to SVG and PNG, questions from
   templates, and both solvers. A task is kept only if Solver A and Solver B agree.
2. `[2/5] validate (re-derived from files)`: "ok=True checks=648": everything re-checked from the files on disk.
3. `[3/5] fault-injection matrix`: "detected 21/21 injected faults": corrupted copies of the dataset, each caught.
4. `[4/5] MOCK evaluation`: say "random mock answers; this tests the evaluation plumbing, it is not a model".
5. `[5/5] report`: builds the Directional Shortcut Challenge and runs its gate (`challenge: 40 tasks, gate PASS`),
   then the static explorer with shortcut baselines, methodology and limitations views.

While step 3 runs, show what a model receives (only `public/`):

```bash
head -n 1 outputs/demo/dataset/public/tasks.jsonl     # task_id, image, question, answer_format: nothing else
ls outputs/demo/dataset/private | head                # references, scenes and SVG stay private
```

## 1:40–2:40 Why a reference answer can be trusted

```bash
open outputs/demo/report/index.html                   # macOS; any browser works
```

- **Task explorer**: pick a flow or reach_set task with a `crossing_as_junction` tag. Show the reference, Solver B's
  answer, `agree`, the trap tags and the misreading answers.
- Say: "Solver A uses the logical scene. Solver B rebuilds the graph from the drawn SVG geometry only, and a test
  forbids it from importing the generator. A Rust verifier re-derives all 498 benchmark answers a third time."
- Point to the example: in `examples/README.md` (group `mg_5bf3f9a7dc3b`) the crossing misreading adds TK-419 to the
  reach set from TK-302: the specific wrong answer a shortcut produces.

## 2:40–3:15 Variation and counterfactual pairs

- **Counterfactuals** tab: a `toggle_gate` sensitivity pair with the difference overlay: one valve changed, the
  answer flips. Then a `relayout` or `restyle` invariance pair: a different picture, the same answer.
- Say: "Five structural levels, six question families, three misreading operators, 37 matched trap–control groups
  and 90 counterfactual pairs; any seed gives a fresh split."

## 3:15–4:10 Validation evidence on the full benchmark

```bash
uv run visuforge validate outputs/benchmark            # ok, 0 issues (498 tasks, 15 checks from files)
uv run visuforge shortcuts run outputs/benchmark --out outputs/shortcuts   # < 1 s
cat evidence/fault_matrix.log | tail -n 1              # detected 21/21 applied faults on the benchmark
cat evidence/docker/cross_platform_hashes.txt | head   # identical hashes on macOS and Linux
```

- Say: "The benchmark also audits itself for shortcuts. An arrow-blind reader that assumes left-to-right flow gets
  every member of the 11 arrow-related matched groups right, so those groups are read as 'are pipes one-way', not
  as arrow reading. Arrow reading is tested on a separate 40-task challenge set where every shortcut reader scores
  near chance."
- Say honestly: "Four main scenes were rejected by the render validators while building the benchmark; zero tasks
  quarantined; no output was edited by hand; the human audit has not been done yet."

## 4:10–4:40 Evaluation protocol and results

- Show `docs/methodology.md` §3 (H1–H4) and §12 (the freeze record committed before the first test request).
- If no cutoff analysis exists, say: "Model results were not available at recording time. The protocol, prompt,
  settings and benchmark were hash-frozen before the first test request on `gemini-3.5-flash-lite`, and the runs
  continue under it."
- Only if a complete cutoff analysis exists (methodology §11b):

```bash
uv run visuforge report build --dataset outputs/benchmark --run <step dirs> \
    --hypotheses outputs/analysis/<model>.json --evidence evidence --out outputs/report
```

  Show the **Pre-registered hypotheses** card and read the verdicts as stated, with coverage.

## 4:40–5:00 Close

- Limitations in one breath: synthetic, clean drawings; rules given in the prompt; the solvers share one semantics;
  free-tier models, single run each; human audit pending.
- Say: "Everything you saw runs offline in Docker. Start with `docs/JUDGES.md`."

## After recording

- Check the video shows no API key, no `.env`, nothing from `outputs/runs/`, and no mock figure without its label.
- Upload as the dashboard asks (format not stated in the guide or on the page); add the link to the submission
  template.
