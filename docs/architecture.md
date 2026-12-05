# Architecture

## Pipeline

```
 configs/*.toml
      │
      ▼
 generate.py ── logical graph (networkx DiGraph, seeded numpy RNG)
      │          LevelSpec per difficulty level, labels, gate states
      ▼
 layout.py ──── lattice placement + A* orthogonal routing
      │          crossings only perpendicular, no T-contacts, no collinear overlap
      ▼
 scene.py ───── Scene (pydantic): nodes, pipes, crossings, distractors, difficulty   ◄── logical truth
      │
      ├──────────────────────────────────────────────┐
      ▼                                              ▼
 render/primitives.py  display list               solvers/primary.py  (Solver A)
 (geometry + paint only, no ids/types/states)     networkx on the Scene; also the
      │                                           three misreading operators
      ├──► render/svg.py    → SVG                         │
      └──► render/raster.py → PNG (Pillow, 2x SS)         │
             │                                            │
             ▼                                            │
 validate/geometry.py   (SVG: clipping, overlaps,         │
 validate/correspondence.py  scene ⇔ drawn graph)         │
 validate/pixels.py     (PNG probes)                      │
             │                                            │
 reconstruct.py  SVG → ReconGraph (geometry only)         │
             ▼                                            │
 solvers/independent.py  (Solver B on ReconGraph)         │
             │                                            ▼
             └──────────► tasks.py: enumerate questions, tag traps, balance, select
                                  │
                                  ▼
                          dataset.py: TaskRecord, accept only if A == B and labels visible
                                  │        and the render passed every check
                          counterfactual.py: sensitivity / invariance pairs
                                  │
                                  ▼
              <out>/public/   (PNG + question + answer_format)   ──► evaluate/ (models)
              <out>/private/  (records, scenes, SVG)             ──► scoring, metrics, report
              <out>/manifest.json, validation_report.json, run_stats.json
                                  │
                                  ▼
              validate/dataset.py  (`visuforge validate`: everything re-derived from files)
              validate/faults.py   (`visuforge faults`: fault-injection matrix)
              rust/verifier        (optional: Rust re-check of Solver A on the scene files)
```

Data flows one way. Nothing downstream writes back into the scene.

## Module responsibilities

| Module | Responsibility |
|---|---|
| `scene.py` | Scene schema and the formal passability rule (`passes_flow`). Schema integrity checks (unique ids and labels, valid endpoints, valid states). |
| `generate.py` | `LevelSpec` table, graph growth (branches, merges, buffer tanks, cycles, disconnected parts), state and label assignment, distractors, `Difficulty` metrics, `derive_seed`, `scene_hash`. |
| `layout.py` | Layer assignment, lattice placement with level-dependent noise, A* routing over (vertex, direction) states with the drawing conventions enforced by construction. |
| `render/primitives.py` | Builds the display list (polylines, circles, polygons, rects, text, grouped per symbol) and the legend. Styles `default`, `blueprint`, `warm`. Arrowhead placement. |
| `render/svg.py`, `render/raster.py` | Serialise the same display list to SVG and to PNG (Pillow, 2x supersampling, bundled DejaVu font, no metadata chunks). |
| `reconstruct.py` | Parses the SVG and rebuilds nodes (by shape and fill), pipe endpoints, arrow directions and crossings. Imports nothing from the generator, Scene or solvers. |
| `solvers/primary.py` | Solver A: networkx reachability, simple-path enumeration, immediate dominators, set differences on the Scene. Also answers under misreading operators. |
| `solvers/independent.py` | Solver B: bitset Warshall closure, explicit-stack path enumeration, brute-force single-valve cuts, all on the `ReconGraph`. |
| `questions.py` | Question families, answer types, canonical forms, question templates. |
| `tasks.py` | Enumerates every well-posed question for a scene, tags traps, and selects a balanced subset (`Balancer`), plus one within-scene matched trap–control group per main scene when one exists (`find_matched_pair`, `matched_slot`). |
| `dataset.py` | Build loop (seeded attempts per level), `render_and_validate`, `verify_task` (Solver B), `TaskRecord`, export of public/private files, manifest and validation report. |
| `counterfactual.py` | Sensitivity pairs (`toggle_gate`, `reverse_pipe`, `remove_pipe`) with pixel-localisation check; invariance pairs (`relayout`, `restyle`). |
| `validate/*.py` | Geometry, correspondence, pixel probes, dataset re-validation from files, fault injection. See `docs/validation.md`. |
| `evaluate/*` | Prompt templates (`p1.0`), providers over raw httpx (Anthropic, OpenAI, Gemini, offline mock), cached and resumable runner, FINAL-line parser, scoring against private references. |
| `metrics.py` | Accuracy blocks, Wilson intervals, scene-cluster bootstrap, exact McNemar, trap vs control, pair metrics, hallucination. |
| `report/*` | Static offline explorer (`index.html` + `data.js` + images). Tabs: Overview, Task explorer, Counterfactuals, Results, Failure explorer, Validation evidence. |
| `cli.py` | `generate`, `validate`, `faults`, `demo`, and the `eval` and `report` sub-apps. |
| `rust/verifier` | Optional cross-language re-derivation of every reference from the scene JSON (`docs/rust-verifier.md`). |

## Independence contract

Reference answers are accepted only when two solvers agree, and the second solver reads a different input:

- **Solver A** reads the `Scene` (the generator's logical model).
- **Solver B** reads a graph rebuilt from the emitted SVG using only drawn geometry: symbol shapes and fills,
  junction dots, line endpoints touching symbol sides, arrowhead orientation.
- `solvers/independent.py` and `reconstruct.py` must not import `networkx`, `visuforge.scene`,
  `visuforge.generate`, `visuforge.layout`, `visuforge.tasks`, `visuforge.render` or `visuforge.solvers.primary`.
  `tests/unit/test_independence.py` enforces this by parsing their import statements.
- The display list carries no node ids, types or states (`render/primitives.py`), so the SVG has nothing for
  the reconstructor to read except geometry.

What this buys: if the renderer drew something other than the scene (wrong fill, missing dot, reversed arrow),
Solver B answers from what was drawn and disagrees with Solver A, and the task is quarantined. What it does not
buy: both solvers implement the same semantics document, so a mistake in `docs/semantics.md` would be shared
(see `docs/limitations.md`). The PNG is produced from the same display list as the SVG, so the pixel probes on
the PNG (`validate/pixels.py`) are the check that the raster matches the vector.

The Rust verifier is a third implementation (different language and algorithms) over the same scene JSON that
Solver A reads. It checks Solver A against implementation bugs, not the renderer or the input, and it does not
re-derive misread answers or trap tags.

## Determinism strategy

- All randomness comes from `numpy.random.default_rng(seed)`. Seeds are derived with
  `derive_seed(*parts)` = first 8 bytes of SHA-256 over the `|`-joined parts, masked to 63 bits. Scene seeds are
  `derive_seed(master_seed, split, level, attempt)`; pair seeds are `derive_seed(master, split, "cf", level, attempt)`;
  layout seeds `derive_seed(seed, "layout", attempt)`; task selection `derive_seed(scene.seed, "tasks", scene_id)`.
- No use of Python `hash()`. Collections that feed output are sorted before iteration.
- IDs are content hashes (`scene_id`, `task_id`, `pair_id`, `group_id`, image filenames), so identical content gives
  identical names. Image names and `image_sha256` hash the decoded pixels, not the PNG bytes (ADR-007).
- Timing goes to `run_stats.json`, never to `manifest.json`.
- `manifest.json` records `hashes.public_tasks`, `hashes.private_tasks`, `hashes.images` and `hashes.scenes`,
  plus the full config and its SHA-256, the git SHA and the Python version.

Evidence: repeated generations of the benchmark give identical hashes on one machine (`evidence/determinism.txt`,
`evidence/benchmark_regen_check.txt`). CI repeats a two-build hash comparison on the dev config
(`.github/workflows/ci.yml`). Across platforms, macOS arm64 and Linux (arm64, amd64) give identical manifest
hashes. PNG *bytes* differ because the Pillow wheels bundle different zlib builds, but the decoded pixels are
identical, and image identity is defined on pixels (`evidence/docker/cross_platform_hashes.txt`,
`docs/audit/docker-reproducibility.md`, ADR-007).

## Technology choices and rejected alternatives

| Choice | Alternatives rejected | Reason |
|---|---|---|
| Own lattice layout and A* orthogonal router | Graphviz | Graphviz gives no control over crossing geometry, T-contacts or junction placement, which the semantics depend on (ADR-003). |
| One display list, serialised to SVG and rasterised with Pillow | CairoSVG / librsvg | Needs native libcairo; fragile on macOS and in slim Docker images (ADR-003). Pillow wheels need no system libraries. |
| Static HTML/JS explorer | Streamlit | Must open offline with no server in a judge's environment (ADR-005). Streamlit remains an optional extra in `pyproject.toml`. |
| Procedural vector rendering | Image-generation models | Generated images cannot guarantee that a drawn crossing is not a junction or that a valve fill matches its state; the reference answer would no longer be exact. |
| Template questions from `QuestionSpec` | LLM-generated questions or answers | Templates make every question checkable against its spec (`question_text` validator) and keep reference answers independent of any model. No LLM is involved in generating questions or references. |
| Raw `httpx` provider clients | Vendor SDKs | Fewer dependencies, one retry/caching path, request bodies fully visible in tests. |
| networkx for Solver A only | networkx for both | Solver B is deliberately written without it so the two do not share library behaviour. |

## Third-party components reused

Python (versions pinned in `uv.lock`): pydantic (schemas), networkx (Solver A, generator graph), Pillow (raster,
PNG checks), numpy (RNG, pixel arrays, bootstrap), typer (CLI), httpx (provider HTTP). Optional: matplotlib
(`report` extra; imported lazily by `src/visuforge/report/figures.py` for static figures), streamlit
(`dashboard` extra; no dashboard code uses it yet). Development: pytest, hypothesis, ruff, mutmut.
Rust: serde, serde_json. Fonts: DejaVu Sans (bundled). Licences are listed in `docs/disclosure.md`.
