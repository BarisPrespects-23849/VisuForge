# VisuForge Directional Shortcut Challenge v1

Supplementary, audit-driven dataset (methodology §11b.3 item 5; ADR-010). It exists because of audit C1: in the
frozen benchmark 97.6% of pipes run west to east, so a reader that ignores arrowheads and assumes left-to-right flow
passes every `ignore_direction` matched group. Each item in this set is built so that ignoring arrowheads cannot
produce correct answers systematically. Results on it are reported as "audit-driven supplementary" and are never
pooled with the benchmark. Its evaluation protocol (methodology §14) must be written and committed before any model
request. That was done (§14, 2026-12-04). Model result (2026-12-05, `gemini-3.5-flash-lite` only): S1 29/36 on the direction-sensitive tasks, above chance and above every gated reader, not above the orientation oracles (32/36, 28/36), so arrowhead reading in general is not established; see `docs/methodology.md` §13.3 and `evidence/analysis/gemini_light.challenge.json`.

| | |
|---|---|
| Config | `configs/challenge_direction.toml` (`visuforge-challenge-direction-v1`, split `challenge`, master seed 20261204) |
| Output | `outputs/challenge_direction/` (public/private layout as the benchmark) |
| Build | `uv run visuforge generate --config configs/challenge_direction.toml --out outputs/challenge_direction --force` |
| Gate | `uv run python scripts/challenge_gate.py outputs/challenge_direction` (exit 1 = rejected) |
| Tests | `tests/unit/test_challenge_direction.py` |

Manifest hashes (v1):

| hash | value |
|---|---|
| public_tasks | `dfd035ba4468ad63d12f448640667987a5bc23563801782036ff1b1eeaa7fcb9` |
| private_tasks | `c75dfd54e1b57076c0af79fe723ba6ccf89ecfcb051056f1c4b98e4454d93d39` |
| images | `dc9725566bb9bb49cba03c48cb47ec791263025743d5d180d48526862a8cc6bd` |
| scenes | `b3fecd4cab28c08b3847007d6e530641cd9a79285f42013dc61467138c2c61aa` |

## Design

**Bands.** Each image holds two independent subsystems side by side (left and right half). Each band is
`orientation/fan/shape`:
- orientation: `E` (left to right), `W` (right to left, a mirrored layout), `S` (top to bottom), `N` (bottom to
  top). S and N are rotated layouts: valve bow-ties are drawn vertically, and labels stay upright to the right of the
  symbol.
- fan: `out` (one source branches to several destinations) or `in` (the same graph with every pipe reversed:
  several sources merge into one destination). "The lone tank is the source" is then right half the time.
- shape: `tree2` (tank, gate, junction, two gate-tank branches), `tree3` (three branches; horizontal bands only) or
  `chain` (tank, gate, tank, gate, tank).

In every image the two bands flow in **opposite** directions (E with W, S with N). One image therefore has no single
"flow direction", and the sources sit on different sides. Across the 4 main scenes each of the 8 band types
(E/W/S/N × out/in) appears once.

**Generator.** The frozen layered placement runs on the band's own lattice (transposed, with a vertical footprint,
for S/N). A lattice transform (mirror, transpose) follows, *before* routing. The frozen A* router then enforces
every drawing convention (no T-contacts, no collinear overlap, perpendicular crossings only) in every orientation.
Each component's outlet port is on the side its band flows towards. Layouts with any crossing are discarded
(`max_crossings = 0`) so the set isolates direction reading. Arrowheads are the frozen 16×16 px triangles, one per
pipe, on its longest segment.

**Tasks (40).**

| block | items | content |
|---|---|---|
| Reverse pairs | 16 flow (4 scenes × 2 bands × 2) | per band one flowing tank pair (A, B): "flow A→B?" = yes and "flow B→A?" = no, same image; every gate on the route passes, so only the arrows decide |
| reach_set | 4 | one per main scene; answer sizes balanced (0, 0, 1, 2) |
| count (template `c1`) | 4 | "How many … in the diagram above the legend? Do not count the symbols in the legend box at the bottom." Targets rotate (tanks, closed valves, open valves, junctions); answers 6, 0, 4, 2 |
| `reverse_pipe` sensitivity pairs | 8 (4 pairs) | one arrowhead on the asked route is reversed (one pair per band orientation). Only that arrowhead's pixels change (localisation check). Answer yes → no. Any arrow-blind reader answers both members identically |
| `reorient` invariance pairs | 8 (4 pairs) | identical graph, labels and states. Every band is mirrored (E↔W, S↔N) or rotated (E→S, W→N). Two pairs ask a "yes" item and two a "no" item. A layout-prior reader changes its answer; a correct reader does not |

Flow: 16 yes / 16 no. Every graph-family task (36/36) is direction-sensitive: it is tagged `reverse_direction` (its
answer changes if every arrow is reversed), `ignore_direction`, or both.

**Why a new tag.** Under `ignore_direction` flow answers can only gain connectivity, so every
`ignore_direction`-tagged flow item has the answer "no". On that subset alone a constant "no" scores 18/19. The
challenge pairs each such "no" with a "yes" twin on the same image. Its direction-sensitive subset is therefore
`reverse_direction` ∪ `ignore_direction`, which is balanced. Analyses of this set must use that definition (or simply
all graph tasks), not the `ignore_direction`-only subset that `shortcut_report` uses for the benchmark.

## Shortcut gate results (v1)

`scripts/challenge_gate.py` runs idealised readers on the scene files. These are dataset properties, not model
results. Rejection rule: any gated reader scoring above 0.60 on the 36 direction-sensitive tasks, flow "yes" share
outside [0.45, 0.55], or more than half of the set answers (or of the count answers) taking one value.
**Result: PASS.**

| reader (arrow-ignoring or constant) | direction-sensitive (n = 36) | both members of a pair right (16 pairs) |
|---|---|---|
| layout prior W→E (the audit's reader) | 19/36 = 0.53 | 3 |
| layout prior E→W | 19/36 = 0.53 | 4 |
| layout prior N→S | 17/36 = 0.47 | 2 |
| layout prior S→N | 17/36 = 0.47 | 3 |
| W→E traversal ignoring closed valves | 18/36 = 0.50 | 3 |
| undirected connectivity | 17/36 = 0.47 | 2 |
| spatial proximity (flow iff dst east of src, no closed gate in box) | 21/36 = 0.58 | 7 |
| dominant arrow direction applied to every pipe ("glance" reader) | 20/36 = 0.56 | 6 |
| lone tank is the source (fan-out prior) | 19/36 = 0.53 | 4 |
| majority answer, fitted on `outputs/dev` | 18/36 = 0.50 | 2 |
| majority answer, fitted in-sample | 18/36 = 0.50 | 2 |
| question only | 18/36 = 0.50 | 2 |
| always yes / non-empty | 16/32 = 0.50 | 2 |
| always no / none | 18/36 = 0.50 | 2 |

Reported, not gated:
- **per-band orientation oracle** 32/36 = 0.89. It knows each subsystem's true direction, i.e. it reads at least
  one arrowhead per band. It fails only on the reversed-arrow variants. This is the ceiling for a reader that reads
  one arrow per subsystem and then assumes the rest.
- **per-scene best orientation (hindsight)** 28/36 = 0.78. It picks the best of the 4 orientations *using the
  references*. On the 16 one-task pair scenes this is right by construction, so it is not a reader.
- On the `ignore_direction`-only subset (19 tasks, 18 "no") the shared `shortcut_report` gives majority 0.95,
  layout prior 0.79, undirected 0.00. This shows why that subset is the wrong yardstick here (see above).

By band orientation, the W→E layout prior gets 8/10 on E bands, 2/10 on W bands, 5/9 on N and 4/7 on S. It is right
exactly where the layout agrees with its convention.

## Validation results (v1)

| check | command | result |
|---|---|---|
| geometry, pixels, correspondence, Solver A and Solver B references, answerability, counterfactual semantics, leakage, manifest hashes | `uv run visuforge validate outputs/challenge_direction` | ok, 0 issues (20 scenes, 40 tasks, 8 pairs) |
| Solver A vs Solver B at build | `validation_report.json` | 40/40 agree, 0 quarantined |
| Rust verifier (third solver, scene JSON) | `rust/verifier/target/release/visuforge-verify outputs/challenge_direction` | 40/40 agree, 0 undefined, 0 errors |
| counterfactual localisation | build-time check, stored per record | 4/4 `reverse_pipe` pairs localised to the arrowhead region |
| determinism | build twice, compare `manifest.json` hashes | identical (also `test_challenge_build_is_deterministic`) |
| shortcut gate | `uv run python scripts/challenge_gate.py outputs/challenge_direction` | PASS (table above) |
| frozen benchmark unchanged | `uv run visuforge generate --config configs/benchmark.toml --out outputs/_challenge_regen --force` | all four hashes identical to `evidence/benchmark_manifest.json`; same for `configs/dev.toml` vs `outputs/dev/manifest.json` |
| visual readability | all 20 PNGs inspected by eye at full size (pairs side by side) | arrowheads clear, valve fill and pump glyphs distinct, labels upright and unambiguous, no crossings, no near-misses |

## Limitations

- **Small and simple.** There are 40 tasks on 20 images from 12 generation seeds; invariance-pair members share a
  seed. Each subsystem is a 5-layer tree or chain, so the set measures arrow reading, not long tracing. Accuracy
  intervals at n = 36 are wide (±0.16 at 95%).
- **The gate is in-sample.** The plans in the config were designed for balance, and the gate checks this one
  realisation. A new seed must pass the gate again.
- **One-arrow-per-band readers are not defeated.** A reader that reads one arrowhead per subsystem and assumes the
  rest scores 0.89. Only the four reversed-arrow variants (and per-pipe reading) separate it from full arrow reading.
  No within-subsystem mixed directions (recycle or return lines) are included: they do not fit the half-canvas
  bands without crossings.
- **Pump triangles point along flow** in W/S/N bands, as in real diagrams. A reader that uses pump triangles but
  not arrowheads gets direction for pipes next to running pumps. `reverse_pipe` never targets pump-adjacent pipes,
  so the two cues never conflict.
- **Port side.** Pipes leave a component on the side its band flows towards. Without a convention that is not a
  cue, but a reader who assumes "outlets are on the right" reproduces the W→E layout prior (scored above).
- **Rotated and mirrored drawings are less conventional** than west-to-east P&IDs. A model's drop in accuracy on
  them may reflect unfamiliar layout, not only arrow neglect. The `reorient` invariance pairs measure that directly.
- Some routes take detours (for example a junction arm that wraps around a branch). They are unambiguous, but less
  tidy than a hand drawing.
- The legend is unchanged (it still shows one exemplar of each symbol). Only the count wording is scoped.
