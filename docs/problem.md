# Problem statement

## Real-world application

Process and piping diagrams (P&IDs and simpler process-flow schematics) describe how material moves through
a plant: tanks, valves, pumps, the pipes between them and the direction of flow. People read them to answer
questions such as:

- **Design review.** Can product from tank A reach tank B in the current line-up? Is there an unintended path?
- **Impact of closing one valve.** Which downstream units lose supply when a given valve is closed? (Choosing the
  full valve set that safely isolates a piece of equipment, with vents, drains and double block-and-bleed, is a
  different and harder engineering task that VisuForge does not test.)
- **Incident analysis.** Given the valve and pump states at the time, where could a released material have gone?
- **Document digitisation.** Converting scanned or exported diagrams into a connectivity model (which pipe
  connects to what, in which direction, through which components). This is the most direct industrial use of
  multimodal models on P&IDs, and the closest to what VisuForge measures.

Multimodal models are being proposed as assistants for these tasks. Each depends on reading small visual cues
correctly. What VisuForge actually tests is narrower: **rule-following on simplified P&ID-style schematics under
stated semantics** (`docs/semantics.md`). The model is told the rules; the questions ask about connectivity,
direction, valve and pump state, the gates on a route, the single valve that cuts a route (`bottleneck`), and which
tanks lose supply if one named valve is closed (`isolation`, an impact question, not isolation planning).

## Why visual errors matter here

A single misread cue changes the conclusion, often without any visible sign that something went wrong:

| Misreading | Consequence in practice |
|---|---|
| Two pipes that cross without a joint are read as connected | A path that does not exist is reported; the units affected by closing a valve are mis-stated |
| A closed valve (or stopped pump) is read as open | Reachability is over-estimated; a section believed isolated is not, or vice versa |
| Arrow direction is ignored | Upstream units are reported as reachable; a bottleneck valve is misidentified (see the note below the table) |
| Labels are read wrongly or invented | The answer names components that do not exist |
| Tanks drawn close together are assumed to be connected | Proximity on the page is mistaken for connectivity |

These are the failure modes the benchmark is built to expose. None is a hand annotation: the first three are
misreading operators whose answers are computed for every question (trap tags, `docs/dataset.md`), proximity and
disconnected systems are computed descriptive tags, and invented labels are measured by the hallucination metric
(`docs/methodology.md` §7).

Note on direction. In the frozen benchmark 97.6% of pipes run west to east (methodology §11b.3), so a reader that
ignores arrowheads and assumes left-to-right flow answers its `ignore_direction` items as well as one that reads
them. The benchmark's direction traps therefore test whether pipes are read as one-way at all ("bidirectional
reading"), not whether arrowheads are read. Arrow reading is tested by the separate Directional Shortcut Challenge
(`docs/challenge-direction.md`), with mirrored, rotated and opposite-direction subsystems.

![The crossing-vs-junction cue](figures/fig3_crossing_junction.png)

*Figure 3 of `docs/technical-report.md`: a dot-less crossing (A) is not a connection; a junction dot (B) is. On
this level-5 benchmark image, reading a crossing as a joint adds TK-419 to the tanks reachable from TK-302.*

## Why existing benchmarks do not answer this question

The question here is narrow: when a multimodal model gets a connectivity question wrong, *which drawn cue did it
misread*, and is the reference it is scored against right for the image it saw? Existing benchmarks were built
for other purposes (verified citations and a comparison table: `docs/related-work.md`):

- **Chart and diagram QA on real images** (AI2D, ChartQA, PlotQA, CharXiv) measures broad competence with answers
  from human annotation or source data. It does not control which cue decides an answer, so an error cannot be
  traced to a crossing, an arrow or a valve state.
- **Aggregate reasoning benchmarks** (MathVista, VisualPuzzles) cover many skills; P&ID connectivity is not one of
  them.
- **Procedural diagnostic sets** (CLEVR, BlindTest, "VLMs have Tunnel Vision") control the image and show that
  models miss low-level geometry such as line intersections and crossing wires. They do not pose engineering
  connectivity questions with blocking components and direction.
- **P&ID work** targets digitisation (Digitize-PID, graph extraction from P&IDs) or answers questions through a
  graph recovered from the image (PIDQA), not direct image reading by a frontier model.

VisuForge combines a formal semantics for this domain, references re-derived from the rendered SVG by a second
solver that cannot import the generator (independent in code and input, not in semantics), questions on which each named misreading gives a specific wrong answer (with matched
controls on the same image), counterfactual pairs localised to one drawn element, and a pre-registered analysis.
It does not claim to be the first in any of these respects individually.

## How the synthetic family represents these challenges

Images are generated procedurally from a logical scene, so every element that matters is controlled and the
reference answer is known exactly. The table maps each real challenge to the generator mechanism that
produces it. Parameter names refer to `LevelSpec` in `src/visuforge/generate.py`.

| Real challenge | What the generator varies | Where |
|---|---|---|
| Pipe crossings that are not connections | `shuffle` (placement noise) produces perpendicular crossings with no dot; crossings are drawn ≥18 px from bends and ≥30 px from dots so they are unambiguous | `generate.py` `LevelSpec.shuffle`, `layout.py` router |
| Real joints (tees, headers) | junction nodes from branching (`branch_depth`, `p_three_way`) and merges (`p_merge`), drawn as filled dots | `generate.py` `_Builder.grow` |
| Valve and pump line-up | each gate is a valve or pump (`p_pump`); a `blocking_fraction` of gates is closed/stopped; state is shown by shape and fill (solid bow-tie, X in circle) | `generate.py` `generate_scene` |
| Flow direction | one arrowhead per pipe; reversal is one of the counterfactual mutations. Main benchmark layouts run left to right; the challenge set mirrors and rotates them | `render/primitives.py`, `counterfactual.py`, `configs/challenge_direction.toml` |
| Recycle loops | `n_cycles` adds a recycle valve that closes a loop (levels 4 and 5) | `_Builder.add_cycle` |
| Separate systems on one sheet | `n_disconnected` adds an unconnected source-gate-tank chain (level 5); `n_sources` adds a second source tree | `build_graph` |
| Instrument clutter | `n_distractors` instrument bubbles (PI/FI/LI/TI) with dashed signal lines that are not pipes | `_distractors` |
| Arbitrary tag numbers | labels are random three-digit tags (`TK-###`, `XV-###`, `P-###`), so numbering carries no topology | `_labels` |
| Diagram size | `max_components`, `branch_depth`, `gates_per_segment`, `p_buffer_tank` | `LEVELS` |
| Same plant drawn differently | invariance pairs: a different layout attempt (`relayout`) or a different palette (`restyle`) | `counterfactual.py` |

Example images at each level: `docs/figures/fig2_levels.png`; a counterfactual pair with its pixel difference:
`docs/figures/fig4_counterfactual.png`.

Every image carries a legend restating the symbol rules (`render/primitives.py`, `legend`). The canvas
(1280×960), label size (18 px bold) and symbol sizes are the same at every level (ADR-006), so difficulty
comes from structure, not resolution.

## Scope limits

- **Logical connectivity only.** The semantics (`docs/semantics.md`) are a reachability model over a directed
  graph with blocking components. There is no pressure, capacity, gravity, backflow, check-valve behaviour or
  timing (rule R8). This is not a hydraulic simulation.
- **Not a safety tool.** Nothing here certifies a model, a diagram or an isolation plan for real use. The tasks
  measure rule-following on P&ID-style schematics under the stated semantics. Some rules are simplifications that a
  real isolation plan would not rely on, for example a stopped pump counts as blocking flow (rule R2), and there
  are no check valves (judge audit m5).
- **Simplified symbols.** The symbols are inspired by ISA-5.1 conventions (bow-tie valve, circle pump,
  instrument bubble) but simplified, and the legend defines them. Real P&IDs use many more symbol types, line
  types, off-page connectors, line numbers and notes, none of which appear here.
- **One clean drawing style.** Images are crisp vector renders. There are no scans, skew, noise, handwriting
  or multi-sheet drawings. See `docs/limitations.md`.

### What real P&ID reading needs that VisuForge does not test

| Real need | Status in VisuForge |
|---|---|
| Choosing the valve set that isolates equipment (double block-and-bleed, vents, drains) | not tested; the `isolation` family asks which tanks lose supply if **one named valve** closes |
| Check valves, reducers, spec breaks, line numbers, off-page connectors, multi-sheet drawings | not drawn |
| ISA tag logic (`XV` = actuated on/off valve, instrument loops, control valves) | not used; every valve is labelled `XV-###` and instruments are distractors only |
| Real operating semantics (a stopped pump does not reliably isolate; backflow, pressure) | replaced by stated rules: a stopped pump blocks flow (rule R2), no backflow (R8) |
| Scanned, noisy or dense real drawings | not covered; one clean vector style |

**Path to industrial relevance (future work, not done).** Add an "isolation valve set for equipment X" family
(solvable with the existing graph code), check valves and off-page connectors, real-style symbol sets and
degraded renders, and a digitisation task (image → connectivity graph) scored against the scene. Until then,
results on VisuForge say how well a model follows stated connectivity rules on clean schematics, not whether it is
ready to assist with real P&ID work.
