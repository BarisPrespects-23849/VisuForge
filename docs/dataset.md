# Dataset format

All numbers below for the benchmark come from `outputs/benchmark/manifest.json` (copied to
`evidence/benchmark_manifest.json`) and from counting `outputs/benchmark/private/tasks.jsonl`, generated with
`uv run visuforge generate --config configs/benchmark.toml --out outputs/benchmark --force` on 2026-12-03.
The manifest's `git_sha` is `7411502` (generation ran on the working tree that became `9bcac2a`). Regenerating at
`4867388` reproduces all four hashes (`evidence/benchmark_regen_check.txt`), and so does Linux in Docker
(`evidence/docker/cross_platform_hashes.txt`).

## On-disk layout

```
<out>/
  public/                       the only directory a model ever sees
    tasks.jsonl                 {task_id, image, question, answer_format} per accepted task
    images/<pixsha[:16]>.png    1280×960 RGB PNG, no metadata chunks, filename = prefix of the decoded-pixel hash
  private/
    tasks.jsonl                 full TaskRecord per task (accepted and quarantined)
    scenes/<scene_id>.json      Scene (logical model)
    svg/<scene_id>.svg          vector render used for reconstruction; never sent to models
  manifest.json                 config, versions, counts, rejections, hashes (deterministic)
  validation_report.json        rejection counters, rejected-scene examples, quarantined tasks, solver agreement
  run_stats.json                timing only (non-deterministic, not hashed)
```

The public record has exactly four keys. Example (benchmark, first line):

```json
{"task_id":"t_01789dd69803","image":"images/d9568af9fc2dc381.png","question":"Can material flow from TK-465 to TK-285? Answer yes or no.","answer_format":"yes or no"}
```

`answer_format` is one of: `yes or no`, `a single integer`, `a single component label, e.g. XV-123`,
`a comma-separated list of labels, or none`, `a comma-separated list of labels in order, or none`.

## TaskRecord fields (`private/tasks.jsonl`)

| Field | Meaning |
|---|---|
| `schema_version` | `"1.0"` |
| `task_id` | `t_` + 12 hex chars of SHA-256(`scene_id|spec JSON|salt`); salt is the `pair_id` for pair members, empty otherwise |
| `scene_id` | scene the image was rendered from |
| `split` | `test`, `dev`, `demo` (from config) |
| `seed` | scene seed |
| `level` | difficulty level 1–5 |
| `family` | question family (below) |
| `answer_type` | `bool`, `int`, `label`, `label_set`, `label_seq` |
| `question` | exact text shown to the model (rendered from `spec`) |
| `spec` | `QuestionSpec`: `family`, `src`, `dst`, `gate`, `target`; a model validator rejects missing per-family fields and `src == dst` |
| `reference` | canonical reference answer (sets sorted, sequences in flow order) |
| `accepted` | alternative accepted answers; currently always empty |
| `traps` | computed trap tags (below); a tag requires that the misreading yields a specific different answer |
| `misread_answers` | answer under each misreading operator (`crossing_as_junction`, `ignore_direction`, `ignore_state`); empty for `count` |
| `image`, `image_sha256` | public image path and the SHA-256 of its decoded pixels (`render.raster.pixel_sha256`: mode, size, raw bytes), not of the PNG bytes (ADR-007) |
| `difficulty` | `level, n_components, n_pipes, n_gates, n_blocking, n_junctions, n_crossings, n_distractors, has_cycle, max_depth` |
| `pair` | `null`, or `{pair_id, role: base|variant, kind: sensitivity|invariance, mutation, mutation_target}` |
| `match` | `null`, or `{group_id, operator, role: trap|control}` for within-scene matched trap–control groups (below) |
| `derivation` | `solver_a: "networkx/scene"`, `solver_b: "warshall/svg-reconstruction"`, `solver_b_answer` |
| `validation` | `render_issues`, `agree` (A == B), `labels_visible`, `status: accepted|quarantined`; pairs add `answer_changed` and, for sensitivity pairs, `pixel_diff_bbox`, `expected_region`, `localised` |
| `generator_version` | `"0.1.0"` |

## Scene fields (`private/scenes/<scene_id>.json`)

`schema_version`, `generator_version`, `scene_id`, `seed`, `layout_seed`,
`nodes[] {id, type: tank|valve|pump|junction, label, state: open|closed|running|stopped|null, pos}`,
`pipes[] {id, src, dst, route[]}` (orthogonal polyline from source port to destination port),
`crossings[] {pipes, at}`, `distractors[] {id, label, pos, signal_to}`,
`render {canvas, legend_height, grid, label_px, style}`, `difficulty`, `mutation {kind, target, parent_scene_id}`
(variants only), `arrows` (frozen arrowhead placement for counterfactual scenes, else `null`).

## IDs and hashes

- `scene_id` = `sc_` + 12 hex of SHA-256 of the scene JSON excluding `scene_id`.
- `pair_id` = `pr_` + 12 hex of SHA-256(`base scene_id|variant scene_id|spec JSON`).
- `group_id` = `mg_` + 12 hex of SHA-256(`scene_id|operator|trap spec JSON|control spec JSON`).
- Image filename = first 16 hex chars of the decoded-pixel hash. PNG bytes differ between macOS and Linux (the
  Pillow wheels bundle different zlib builds) while pixels are identical, so pixel hashes keep ids
  platform-independent (ADR-007). The validator recomputes the pixel hash, so a filename can never encode an answer.
- `manifest.json` `hashes`: `public_tasks` and `private_tasks` (SHA-256 of the JSONL files), `images`
  (SHA-256 over the sorted pixel hashes), `scenes` (SHA-256 over the sorted scene ids). `validate` re-checks all four.

Benchmark hashes (`evidence/benchmark_manifest.json`):

| Hash | Value |
|---|---|
| public_tasks | `58f1ff00062a56a6ba12e5eb79ba36c5ddd96155320b72e8e012a051328a11d5` |
| private_tasks | `e6ceb5c4a63c1f91b16b903265a3663ffc10e31f02336645ce27923701981ec7` |
| images | `733024a3c390b36cb49a73d3cce3ddfb0b65492a8ac3ec0c5381302496c55422` |
| scenes | `a0a987cb4d9d669a07fff944c833eee24a4edc8d17cefd04c7c00b7059a629ed` |

Dev split hashes (`outputs/dev/manifest.json`, `evidence/dev_generate.log`): public_tasks
`a8ad77c094346fc1f88787abe75d70921eed0e716913975014dea1b4a331a062`, private_tasks
`7ace27714742e299810868cadb9d19881c9f784270991e62844de0ae440a3595`.

## Splits and configs

| Config | Split | master_seed | Scenes per level | Pairs (sens. / inv.) | Use |
|---|---|---|---|---|---|
| `configs/benchmark.toml` | `test` | 20261206 | 12 × L1–L5 + matched slot | 60 / 30 on L2–L5 | final evaluation; frozen (`docs/methodology.md` §1) |
| `configs/dev.toml` | `dev` | 1001 | 4 × L1–L5 + matched slot | 12 / 6 on L2–L5 | prompt and parser pilots only; never reported as results |
| `configs/demo.toml` | `demo` | 42 | 2 × L1–L5 + matched slot | 6 / 4 on L2–L4 | offline smoke test (`visuforge demo`) |
| `configs/sample.toml` | `dev` | 101 | 4 × L1–L5 | none | development fixture |
| `configs/slice.toml` | `dev` | 0 | 1 × L1 | none | vertical-slice test |

Because seeds are derived from `(master_seed, split, level, attempt)`, dev and test scenes come from
different seed streams. No check compares dev and test scenes for structural near-duplicates.

Generated sizes (2026-12-03; benchmark `evidence/benchmark_manifest.json`, dev `evidence/dev_generate.log` at
`4867388`, demo `evidence/demo.log`):

| Split | Scenes (incl. pair scenes) | Tasks | Accepted | Quarantined | Pairs | Matched groups |
|---|---|---|---|---|---|---|
| test (benchmark) | 240 | 498 | 498 | 0 | 90 | 37 |
| dev | 56 | 137 | 137 | 0 | 18 | 10 |
| demo | 30 | 73 | 73 | 0 | 10 | 5 |

Benchmark by family: count 59, flow 124, reach_set 134, isolation 131, route_gates 43, bottleneck 7.
By level: L1 56, L2 122, L3 120, L4 105, L5 95 (pair scenes are drawn from L2–L5 only).
The 60 main scenes carry 318 tasks (4–8 each): 244 single tasks and 74 matched-group members. The other 180
tasks are the 90 pairs, one task per pair scene.

Family × level (tasks):

| Family | L1 | L2 | L3 | L4 | L5 |
|---|---|---|---|---|---|
| count | 11 | 12 | 12 | 12 | 12 |
| flow | 11 | 40 | 28 | 27 | 18 |
| reach_set | 12 | 39 | 24 | 30 | 29 |
| isolation | 15 | 19 | 49 | 29 | 19 |
| route_gates | 7 | 11 | 7 | 6 | 12 |
| bottleneck | 0 | 1 | 0 | 1 | 5 |

## Difficulty levels

`LevelSpec` values from `src/visuforge/generate.py` (ranges are inclusive `(low, high)`):

| Param | L1 | L2 | L3 | L4 | L5 |
|---|---|---|---|---|---|
| branch_depth | (1,1) | (1,2) | (2,2) | (2,2) | (1,2) |
| gates_per_segment | (1,1) | (1,1) | (1,1) | (1,1) | (1,1) |
| p_pump | 0.0 | 0.3 | 0.3 | 0.3 | 0.35 |
| p_buffer_tank | 0.0 | 0.0 | 0.15 | 0.1 | 0.1 |
| p_merge | 0.0 | 0.3 | 0.4 | 0.5 | 0.6 |
| p_three_way | 0.0 | 0.0 | 0.1 | 0.1 | 0.1 |
| n_sources | (1,1) | (1,1) | (1,1) | (1,1) | (2,2) |
| n_cycles | 0 | 0 | 0 | 1 | 1 |
| n_disconnected | 0 | 0 | 0 | 0 | 1 |
| n_distractors | (0,0) | (0,0) | (1,1) | (1,2) | (2,2) |
| blocking_fraction | (0.0,0.5) | (0.2,0.5) | (0.2,0.5) | (0.25,0.5) | (0.3,0.5) |
| shuffle (placement noise) | 2.0 | 3.0 | 4.0 | 5.0 | 6.0 |
| max_components | 7 | 13 | 17 | 18 | 22 |

Observed structure in the benchmark (all 240 scenes, from the `difficulty` field; min–max, mean):

| Level | Scenes | Components | Pipes | Gates | Blocking | Junctions | Crossings | Distractors | With cycle |
|---|---|---|---|---|---|---|---|---|---|
| L1 | 12 | 6–6 (6.0) | 6–6 (6.0) | 3–3 (3.0) | 0–1 (0.8) | 1–1 (1.0) | 0–1 (0.6) | 0 | 0 |
| L2 | 76 | 5–12 (8.0) | 6–15 (9.1) | 3–7 (4.5) | 1–3 (1.6) | 1–4 (1.9) | 0–4 (0.9) | 0 | 0 |
| L3 | 68 | 10–16 (12.3) | 14–19 (15.9) | 7–9 (7.6) | 2–4 (2.7) | 3–5 (3.6) | 0–5 (1.9) | 1 | 0 |
| L4 | 52 | 10–15 (12.1) | 15–21 (18.4) | 7–9 (8.0) | 2–4 (2.9) | 4–6 (5.4) | 0–8 (2.7) | 1–2 (1.5) | 42 |
| L5 | 32 | 13–22 (17.0) | 15–28 (21.6) | 7–12 (9.5) | 2–6 (3.8) | 3–8 (5.2) | 1–9 (4.2) | 2 | 23 |

Not every level-4/5 scene has a cycle: `add_cycle` adds one only when a suitable pair of edges exists.

## Question families

| Family | Answer type | Template (abridged; full text in `questions.py`) | Asked when |
|---|---|---|---|
| `count` | int | How many {closed valves / open valves / stopped pumps / running pumps / tanks / junction dots} … | pump targets only if the scene has pumps |
| `flow` | bool | Can material flow from A to B? | A has an outgoing pipe, B an incoming one |
| `reach_set` | label_set | Material is released from A. Which other tanks can it reach? | A has an outgoing pipe |
| `route_gates` | label_seq | There is exactly one route … List, in flow order, the valves and pumps on it | exactly one simple flowing path exists (endpoint tanks in an answer are ignored by the parser) |
| `bottleneck` | label | Exactly one open valve, if closed, would stop all flow from A to B. Which? | A→B flows, exactly one such valve exists, and another open valve (a decoy) is reachable on or from the route (ADR-008) |
| `isolation` | label_set | Suppose valve V were closed … which tanks would no longer receive any? | V is currently open |

Answer definitions are in `docs/semantics.md`.

## Selection and balancing (`tasks.py`)

Per main scene, `per_scene` (4) families are chosen, least-represented first. Within a family, `Balancer.pick`
filters the candidates in this order, each step falling back to the previous pool if it would empty it:
(1) for `flow`, yes/no balance; (2) for non-count families, trap vs control, whichever is behind;
(3) for `reach_set`/`isolation`, empty vs non-empty answers (target ≈ 1 empty per 2 non-empty); (4) the
least-represented trap type.

**Matched slot** (`matched_slot = true`, `find_matched_pair`). After the regular picks, one within-scene matched
trap–control group is added when a valid one exists. The operator M and the family (flow, reach_set, isolation,
route_gates) that are least represented so far are tried first. The trap's answer flips under M. The control is on
the same scene and in the same family, M does not flip it, and its trap tags equal the trap's tags minus M
**exactly**. Flow controls must also have the trap's answer. Among valid controls the selector prefers similar
answer size, then similar source-to-valve distance (isolation), then the same source tank. When a flow group is
added (both members `no`), up to 3 untagged `yes` flow questions on the same image restore the global yes/no
balance. Benchmark result: 37 groups (ignore_state 17, ignore_direction 11, crossing_as_junction 9; isolation 19,
flow 9, reach_set 9; none in route_gates, whose questions carry no trap tags). `validate` re-checks every group
(`matched_groups`).

**Flow traps are always `no`.** Every misreading operator only adds connections (an extra edge at a crossing,
reverse edges, or passage through blocked components). It can turn a true `no` into `yes` but never the reverse.
In the benchmark all 68 flow traps are `no` and all 56 untagged flow questions are `yes`. Flow references overall
are 68 `no` / 56 `yes`: singles 23/29, pair members 27/27, matched members 18/0. An unmatched flow trap-vs-control
contrast is therefore a no-vs-yes contrast. The matched groups avoid this (`docs/methodology.md` §9).

## Trap tags

Computed for every non-count task by re-solving under each misreading operator (`solvers/primary.py`). A tag is
added only when the misread answer exists and differs from the reference. A misreading that makes the question
ill-posed (no unique route or bottleneck) adds no tag, so `route_gates` and `bottleneck` carry none.

| Tag | Meaning | Benchmark count (all 498) | Single tasks only (244) |
|---|---|---|---|
| `ignore_state` | answer changes if closed valves / stopped pumps pass flow | 228 | 83 |
| `ignore_direction` | answer changes if pipes run both ways | 62 | 15 |
| `crossing_as_junction` | answer changes if crossings connect (u→y and x→v added) | 28 | 7 |
| `disconnected` | flow question across separate drawn subsystems | 3 | 0 |
| `proximity` | flow = no but the two tanks are within 260 px | 0 | 0 |

Non-count tasks with ≥ 1 tag: 256 trap vs 183 untagged overall; 86 vs 99 among single tasks. Per family (all
tasks, trap / untagged): flow 68/56, reach_set 111/23, isolation 77/54, route_gates 0/43, bottleneck 0/7. A task
can carry several tags.

## Counterfactual pairs (`counterfactual.py`)

| Kind | Mutation | What changes | Benchmark pairs |
|---|---|---|---|
| sensitivity | `toggle_gate` | one valve/pump state; only that symbol's pixels | 25 |
| sensitivity | `reverse_pipe` | one pipe's direction; only its arrowhead (pipes touching a pump are excluded) | 18 |
| sensitivity | `remove_pipe` | one pipe and its arrowhead disappear | 17 |
| invariance | `relayout` | a different layout attempt of the same graph and states | 15 |
| invariance | `restyle` | a different palette (`blueprint` or `warm`), same geometry | 15 |

Sensitivity pairs freeze layout and arrowhead positions, require the answer to change, and require the bounding
box of the PNG difference to lie inside the mutated element's expected region. This is a bounding-box test, not a
pixel-mask test (audit F4, `docs/limitations.md`). Invariance pairs require the same answer and a different PNG.
Questions are worded identically within a pair. Pair families: sensitivity flow 23, reach_set 20, isolation 17;
invariance isolation 15, reach_set 11, flow 4. There are no count, route_gates or bottleneck pairs, and no pair
member is in a matched group.

## Regenerate and verify

```bash
uv run visuforge generate --config configs/benchmark.toml --out outputs/benchmark --force   # ~1 min on an Apple M1
uv run visuforge validate outputs/benchmark            # exit 0 = every check passed
python3 -c "import json;print(json.load(open('outputs/benchmark/manifest.json'))['hashes'])"
```

Compare the printed hashes with the table above or with `evidence/benchmark_manifest.json`. On one platform
all output files are byte-identical across runs (`evidence/determinism.txt`). Across macOS and Linux the four
manifest hashes match (`evidence/docker/cross_platform_hashes.txt`). The PNG *bytes* differ there, because the
zlib builds differ, but the decoded pixels and therefore the hashes do not. The manifest also records the git SHA
and Python version, which differ between environments without affecting the hashes.
