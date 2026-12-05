# Rust verifier (`visuforge-verify`)

An optional, standalone check written in Rust. It re-derives every reference answer in a VisuForge
dataset from the files on disk and reports whether it agrees. See ADR-001 in `docs/decisions.md`.

## Purpose
- Cross-language check of Solver A. Different language, different code, different algorithms, same
  written semantics (`docs/semantics.md`). If Solver A had a semantic bug, for example around blocking-node
  reachability, direction, uniqueness of routes or bottleneck candidates, this verifier would flag it as a
  disagreement.
- Reads only the files. Its inputs are `private/scenes/<scene_id>.json` and `private/tasks.jsonl`. It
  links no Python, calls no Python and never looks at Python output other than the stored `reference`
  field.

## Independence argument
| | Solver A (`solvers/primary.py`) | Rust verifier |
|---|---|---|
| Language / runtime | Python 3.12 + networkx | Rust, `serde` + `serde_json` only |
| Input | `Scene` pydantic model in memory | scene JSON parsed by its own minimal structs (unknown fields ignored) |
| Reachability | `nx.has_path` / `nx.descendants` | iterative DFS, explicit stack, `u64` bitset |
| Blocking | builds a new DiGraph without the out-edges of blocking nodes | keeps the full pipe graph and skips expansion of non-passing nodes during the search |
| Route uniqueness | `nx.all_simple_paths`, first 2 | its own explicit-stack enumeration, capped at 2, pruned by reverse reachability to B |
| Bottleneck | immediate-dominator chain of B, filtered to open valves | brute force: close each open valve in turn and re-run reachability |
| Isolation | `descendants` difference over two graphs | difference of two bitsets with one node forced to block |

It is still not fully independent of Solver A. Both read the same scene representation, and the same
author wrote both from the same semantics document. A misunderstanding in `docs/semantics.md` itself
would be shared.

## Semantics mapping
- Passability (R2): `tank` and `junction` always pass flow. `valve` passes iff `state == "open"`, and
  `pump` passes iff `state == "running"`. Pipes are directed `src -> dst`. Duplicate pipes and self-loops
  are dropped, as networkx `DiGraph` does.
- `flow`: B is in reach(A). A blocking node can be reached, but flow does not continue past it.
- `reach_set`: the tank labels in reach(A) minus A, sorted.
- `route_gates`: enumerates simple flowing paths A→B up to 2. If exactly 1 exists, the answer is the
  valve and pump labels on it in path order. Otherwise the answer is undefined.
- `bottleneck`: requires that A→B flows now. Each open valve V (A included if A were a valve) is closed in
  turn. The answer is V when exactly one V makes B unreachable; otherwise it is undefined. B is never a
  candidate, because closing B does not stop flow reaching B.
- `isolation`: the tanks in reach(A) \ reach(A with `gate` blocked), minus A, sorted.
- `count`: `closed_valves`, `open_valves`, `stopped_pumps`, `running_pumps`, `tanks`, `junctions`.
- Agreement is strict JSON equality between the Rust answer and the stored `reference`. An undefined
  answer agrees only with a `null` reference. Exported tasks never have a `null` reference.

## Build and run
Needs Rust ≥ 1.82 (`brew install rust` on macOS; developed with rustc 1.100.1). Dependencies are pinned
in the committed `Cargo.lock`.

```bash
cd rust/verifier
cargo build --release --locked
cargo test --release --locked            # 11 unit tests + 3 integration tests
./target/release/visuforge-verify ../../outputs/sample --out verdicts.jsonl
./target/release/visuforge-verify ../../outputs/bench --repeat 1000   # timing
```

`visuforge-verify <dataset_dir> [--out verdicts.jsonl] [--repeat N] [--accepted-only]`
- writes one JSONL record per task: `{task_id, family, reference, rust_answer, agree}`, with `rust_answer`
  set to `null` when the answer is undefined;
- prints a JSON summary:
  `{tasks, scenes, agree, disagree, undefined, errors, repeat, load_ms, elapsed_ms, tasks_per_sec}`.
  `elapsed_ms` covers only the verification loop, run `repeat` times. `load_ms` covers file reading and
  parsing;
- exits with 0 when every task agrees, 1 on any disagreement and 2 on usage or I/O errors.

Comparison with Python (stdlib-only helper; it shells out to `uv run python` to time Solver A):
```bash
python3 scripts/rust_compare.py outputs/sample outputs/bench --repeat 20
```
The benchmark dataset uses `rust/verifier/bench.toml`. It has 100 scenes, 20 at each of levels 1 to 5,
and 6 tasks per scene:
`uv run visuforge generate --config rust/verifier/bench.toml --out outputs/bench --force`.

## Measured results
Date: 2026-12-03. Machine: Apple M1 (8 cores, 8 GB), macOS 27.2.1, rustc 1.100.1 (release, LTO), Python 3.12.1,
networkx 3.7. Single run, not averaged over runs. These are wall-clock numbers and vary by a few
percent between runs.

The repeat count was 20 for both solvers. The solve loop excludes file loading. Python parses scenes with
`Scene.model_validate_json` and then calls `visuforge.solvers.primary.solve` on each task.

| Dataset | Scenes | Tasks | Rust agree | Solver A agree | Rust solve (20 passes) | Python solve (20 passes) | Rust tasks/s | Python tasks/s | Speed-up |
|---|---|---|---|---|---|---|---|---|---|
| outputs/sample | 20 | 80 | 80/80 | 80/80 | 0.34 ms | 40.1 ms | 4.7 M | 39.9 k | ~118× |
| outputs/bench | 100 | 494 | 494/494 | 494/494 | 2.61 ms | 260.3 ms | 3.8 M | 38.0 k | ~100× |

Agreement by family on outputs/bench was 100% in every family: count 100/100, flow 100/100,
reach_set 100/100, isolation 100/100, route_gates 64/64 and bottleneck 30/30. All 494 tasks were
`accepted`.

End-to-end context for the same bench dataset:
| Step | Wall time |
|---|---|
| `visuforge generate` (100 scenes: generate, layout, render SVG+PNG, reconstruct, Solver B, checks) | 36.5 s |
| `visuforge validate outputs/bench` (re-validation from files) | 3.1 s |
| Solver A, one pass over the 494 tasks | ~13 ms |
| Rust verifier, one cold process run (load + verify + write summary) | 16 ms |

**Graph solving does not limit the pipeline.** Rendering, SVG reconstruction and the geometry and pixel
checks take most of generation and validation time. Solver A in Python already solves one pass in about
13 ms. The ~100× Rust speed-up is real, but it saves milliseconds in a pipeline that runs for seconds to
minutes. Speed is therefore not a reason to include the verifier. Its value is the cross-language
agreement check.

## Limitations
- It verifies answers against the scene representation (`scene.json`), not against the rendered image.
  It cannot catch a renderer bug, such as a valve drawn open when the scene marks it closed. Catching
  that is Solver B's job: B reads the emitted SVG, and the pixel probes check the PNG.
- It shares the semantics document with Solver A, so a mistake in the rules would affect both equally.
- It checks only tasks that were exported. Candidates that the generator dropped as ill-posed, where the
  answer was undefined, are not in the files. The verifier therefore cannot confirm that those were
  correctly dropped. It does confirm that every exported route or bottleneck task is well-posed.
- Misreading-operator answers (`misread_answers`, trap tags) are not re-derived.
- No Docker build was performed: the Docker daemon was not running on the development machine. The
  build was checked locally with `cargo build --release --locked`. The declared MSRV of 1.82 comes from
  the language features used and from the dependencies' declared `rust-version` (all ≤ 1.71). It was not
  tested on a 1.82 toolchain.
