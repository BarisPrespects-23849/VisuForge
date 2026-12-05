# VisuForge — project instructions for coding agents

Track 2 (Visual Task Factory) entry, Innodata Frontier AI Hackathon 2026. Submission deadline 2026-12-06; finale 2026-12-20.
Synthetic process-flow schematics → questions → independently verified answers → frontier-model evaluation.

## Commands
- `uv sync` — install (Python 3.12, pinned via uv.lock)
- `uv run pytest -q` — all tests (unit, property, integration, faults)
- `uv run ruff check src tests && uv run ruff format src tests`
- `uv run visuforge generate --config configs/slice.toml --out outputs/slice --force`
- `uv run visuforge validate outputs/slice` — re-validates from files alone; exit 1 on any issue

## Architecture (data flows one way)
`generate.py` (graph) → `layout.py` (placement + A* orthogonal routing) → `scene.py` (Scene, the logical truth)
→ `render/primitives.py` (display list, no semantic ids) → `render/svg.py` + `render/raster.py` (PNG)
→ `reconstruct.py` (SVG → ReconGraph, geometry only) → `solvers/independent.py` (Solver B)
`solvers/primary.py` (Solver A, networkx on Scene; also misreading operators) → `tasks.py` (candidates, trap tags, balancing)
→ `dataset.py` (export public/private + manifest) → `validate/*` (geometry, pixels, correspondence, dataset)

## Non-negotiable rules
- Semantics live in `docs/semantics.md` + `scene.py`. Never change them silently; record changes in `docs/decisions.md`.
- `solvers/independent.py` and `reconstruct.py` must NOT import networkx, scene, generate, layout, tasks, render or primary
  (enforced by `tests/unit/test_independence.py`).
- Determinism: all randomness from `numpy.random.default_rng(derive_seed(...))`. No `hash()`, no unsorted set/dict iteration
  feeding output. Timing/non-deterministic data never goes into `manifest.json` (use `run_stats.json`).
- Models only ever see `public/` (PNG + question + answer_format). Never send scene JSON, SVG or references to a model.
- Never fabricate results, logs or metrics. Mock-provider output must be labelled `mock` and never reported as model performance.
- No paid API calls without explicit user approval. Keys only via environment variables; never commit `.env`.
- Don't weaken a test to make it pass. Report failures honestly in `docs/tracker.md`.
- Don't push, publish or create remote repos.

## File ownership (parallel workstreams)
- core (coordinator): scene, generate, layout, render, reconstruct, solvers, tasks, dataset, validate, counterfactual, cli.py
- evaluation: `src/visuforge/evaluate/**`, `src/visuforge/metrics.py`, `configs/eval*.toml`, `tests/**/test_eval*`
- report/dashboard: `src/visuforge/report/**`, `tests/**/test_report*`
- rust verifier: `rust/verifier/**`, `scripts/rust_*`
Sub-apps expose a typer `app` in their own `cli.py`; the coordinator wires them into `src/visuforge/cli.py`.
