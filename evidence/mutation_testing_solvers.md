# Code mutation testing of the answer engines (mutmut)

Command: `uv run mutmut run --max-children 4` (config: `[tool.mutmut]` in pyproject.toml)
Targets: `src/visuforge/solvers/primary.py` (Solver A) and `src/visuforge/solvers/independent.py` (Solver B)
Tests used: `tests/unit/test_semantics.py`, `tests/unit/test_solver_mutation_guard.py`
Date: 2026-12-03, mutmut 3.10.0, Apple M1.

This is *software* mutation testing of our code. It is separate from the benchmark's semantic counterfactual mutations and
from the data fault-injection matrix (`fault_matrix.json`).

## Results

| Run | Mutants | Killed | Timeout (= detected) | Survived | Score |
|---|---|---|---|---|---|
| 1 (cross-solver guard + semantics tests) | 383 | 346 | 1 | 36 | 90.6 % |
| 2 (+ independent misreading-operator cross-check, + two-route test) | 383 | 363 | 1 | 19 | 95.0 % |

Run 1 found two real test gaps, both closed before run 2:
1. **Misreading operators** (`flow_graph(..., misreading=...)`, bottleneck/isolation under misreading) were untested, and trap
   tags depend on them. New test: each operator is re-implemented in the test as an independent transformation of the
   reconstructed graph, answered by Solver B, and must equal Solver A's misreading mode on every question in 10 scenes.
2. **Solver B route enumeration** could stop after the first path (`continue` → `break`). New test: two parallel routes
   must give "undefined".

## Classification of the 19 run-2 survivors (manual review; all equivalent mutants)

| Count | Mutation | Why no answer can change |
|---|---|---|
| 6 | `""` → `"XXXX"` in the unused middle field of `_count` tuples (Solver B) | field is never read |
| 2 | `q.target or ""` → `or "XXXX"` (A and B) | count questions always set `target` |
| 2 | `ValueError(f)` → `ValueError(None)` | error message only |
| 4 | path limit `< limit` → `<= limit`, default limit, `islice(..., 2)` → `3` / `None` | only "exactly one path" is tested; 2 or more paths give the same verdict |
| 2 | `valve and open` → `valve or open` (A and B bottleneck) | only valves can be in state `open` |
| 2 | `has_path(g, s, t)` pre-check → `has_path(g, None, t)` / `(g, s, None)` (Solver A route) | redundant: no path also yields zero simple paths, so the result is `None` either way |
| 1 | `... if q.src else None` → `if q.src or True` | the branch is reached only by families that always set `src` |

Every non-equivalent mutant was detected (killed or timeout).
