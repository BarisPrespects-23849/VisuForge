# Disclosure

The participant guide asks that "all tools and models are declared in the technical documentation" (guide p. 4,
worded for Track 1; applied here anyway, `docs/compliance.md`). This file is that declaration; a summary is in
`docs/technical-report.md` §10b and §10d. Checked on 2026-12-04 against the git history and the configs.

## AI tools used to build this project

- **Claude Code** (Anthropic's coding agent CLI) with **Claude Opus 5.5** (model id `claude-opus-5-5`) as the
  coordinating agent. It wrote the core pipeline (scene model, generator, layout and router, renderer,
  reconstructor, both solvers, task selection, dataset export, validators, counterfactual pairs, fault matrix,
  shortcut baselines, challenge set, CLI, Docker and CI files).
- **Specialist Claude Code subagents** (same model), each owning a separate part of the repository:
  - evaluation: `src/visuforge/evaluate/**`, `src/visuforge/metrics.py`, `configs/eval*.toml` and their tests;
  - report: `src/visuforge/report/**` (static explorer, figures) and its tests;
  - Rust verifier: `rust/verifier/**`, `scripts/rust_compare.py`, `docs/rust-verifier.md`;
  - documentation: `README.md`, the files in `docs/` other than `semantics.md`, `decisions.md` and
    `rust-verifier.md`, plus `evidence/`, `examples/` and `scripts/make_audit_sheet.py`;
  - audits by separate read-only agents (same model family; not independent humans): `docs/audit/`.
- **Tools used by those agents:** Claude Code's shell, file, web search and web fetch tools (rules research and
  `docs/related-work.md`), headless Chrome (to render the JavaScript event page for `docs/compliance.md`), and
  `mutmut`, `cargo`, `docker` and `uv` as listed below.
- Ownership and working rules for the agents are in `CLAUDE.md`.

**Consistency with the git history (checked 2026-12-04, 47 commits, `705758e`..`28fe62e`).** Every commit is
authored under the participant's own git identity (two display names on one address) and every commit carries the
trailer `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. No other AI model or tool appears in any commit
trailer. **Participant to confirm:** that no other AI assistant (for example a chat assistant used outside Claude
Code, or a different Claude model chosen for some subagents) contributed code, text or images. If one did, add it
here before submitting.

## Human role

The human participant set the goals, scope and constraints (track choice, no paid API calls without approval,
no fabricated results), approved the plan and reviews the output. Human review of the generated images and
references (the blind audit in `docs/human-audit.md`) has **not yet been done**. Any AI-assisted review is
labelled as such and is not called a human audit.

## Ground truth

No language model is involved in producing questions or reference answers. Questions come from fixed templates
(`questions.py`). Reference answers are computed by Solver A (networkx on the scene) and accepted only when
Solver B (independent code on the graph reconstructed from the SVG) gives the same answer. The Rust verifier
re-derives all answers again from the scene files. AI tools wrote this code; they do not label data.

## Third-party components

Versions are those installed from `uv.lock` / `Cargo.lock` on 2026-12-03; licences are read from the installed
package metadata (`License-Expression` or `License` field) and crate `Cargo.toml` files.

### Python runtime dependencies

| Package | Version | Licence | Use |
|---|---|---|---|
| pydantic (+ pydantic-core) | 2.14.4 (2.50.5) | MIT | schemas, JSON |
| networkx | 3.7 | BSD-3-Clause | generator graph, Solver A |
| Pillow | 11.3.0 | MIT-CMU | rasteriser, PNG checks |
| numpy | 2.5.5 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | RNG, pixel arrays, bootstrap |
| typer (click, rich) | 0.29.3 (8.5.1, 15.0.0) | MIT (BSD-3-Clause, MIT) | CLI |
| httpx | 0.29.0 | BSD-3-Clause | provider HTTP |
| matplotlib (optional `report` extra) | 3.11.2 | Matplotlib licence (PSF-based) | figures: imported lazily by `src/visuforge/report/figures.py` and by `scripts/paper_figures.py` |
| streamlit (optional `dashboard` extra) | not installed | Apache-2.0 per upstream (not verified locally) | not used |

### Python development dependencies

| Package | Version | Licence |
|---|---|---|
| pytest | 9.2.0 | MIT |
| hypothesis | 6.170.27 | MPL-2.0 |
| ruff | 0.17.6 | MIT |
| mutmut | 3.10.0 | BSD-3-Clause |

Transitive dependencies are pinned in `uv.lock`.

### Rust (optional verifier)

| Crate | Version | Licence |
|---|---|---|
| serde, serde_core, serde_derive | 1.0.229 | MIT OR Apache-2.0 |
| serde_json | 1.0.154 | MIT OR Apache-2.0 |
| itoa, proc-macro2, quote, syn | (Cargo.lock) | MIT OR Apache-2.0 |
| memchr | (Cargo.lock) | Unlicense OR MIT |
| unicode-ident | (Cargo.lock) | (MIT OR Apache-2.0) AND Unicode-3.0 |
| zmij | (Cargo.lock) | MIT |

### Fonts and tools

- DejaVu Sans and DejaVu Sans Bold (`assets/fonts/`): Bitstream Vera licence with DejaVu changes in the public
  domain, and Arev glyph notices; full text in `assets/fonts/LICENSE_DEJAVU`.
- Docker base images `python:3.12.8-slim-bookworm` and `rust:1.82-slim-bookworm`; `uv` 0.5.26 binary copied
  from `ghcr.io/astral-sh/uv`.

The project is released under the MIT licence (`LICENSE`; also declared in `pyproject.toml`).

## Models evaluated

Names and settings only; results are in `docs/methodology.md` §13 (analysed 2026-12-05 at the pre-registered
cutoff). Source: `configs/eval.gemini.toml`, freeze records in `docs/methodology.md` §12 and
§14.1 and `evidence/freeze/`.

| Provider | Model id | Used for | Status 2026-12-05 |
|---|---|---|---|
| Google Gemini API, free tier | `gemini-3.5-flash-lite` | dev pilots 1–3; frozen test-split evaluation (tier A+B); Directional Shortcut Challenge | frozen `ae2f078` (§12.1), challenge freeze `d7f3911` (§14.1); complete (604 + 40 rows, all `ok`); results in methodology §13 |
| Google Gemini API, free tier | `gemini-4-hydrogen` | dev pilot; then tier A on the test split | dev pilot 9/10 only; never frozen; no test-split request; deferred to the finalist stage (`docs/future-evaluation.md`) |

**Discovery probes (not an evaluation).** On 2026-12-03 `visuforge eval discover-gemini` listed the models available
to the key and sent one synthetic 96×96 image (no benchmark data) to each candidate. Models probed:
`gemini-4-hydrogen`, `gemini-4-neon`, `gemini-4-argon`, `gemini-4-carbon`, `gemini-3.1-pro-preview`,
`gemini-pro-latest`, `gemini-2.5-pro`, `gemini-3.8-flash`, `gemini-3.7-flash`, `gemini-3.6-flash`,
`gemini-3.5-flash`, `gemini-flash-latest`, `gemini-3.5-flash-lite`, `gemini-flash-lite-latest`,
`gemini-3.1-flash-lite`, `gemini-2.5-flash-lite`, `gemma-4-31b-it`. Only four answered (`gemini-4-hydrogen`,
`gemini-3.5-flash-lite`, `gemini-flash-lite-latest`, `gemma-4-31b-it`); the others returned quota "limit: 0", 404
or 503 (`evidence/gemini_models.json`).

**Supported by the harness but not run:** Anthropic and OpenAI providers (`configs/eval.example.toml`, example ids
`claude-opus-5-5`, `claude-sonnet-5-5`; no paid API calls were approved) and two OpenRouter `:free` open-weight
vision models (`configs/eval.openrouter.toml`: `google/gemma-4-31b-it:free`, `nvidia/nemotron-3.5-super-vl:free`;
no key, never run). The mock provider (`mock-random`, `mock-constant`) is an offline test double and is not a
model; mock output is always labelled `mock`.

No model, of any kind, produces images, questions or reference answers.

### Data use by free-tier providers (training contamination)

`configs/eval.gemini.toml` is a template for the Gemini API free tier. Under Google's free-tier terms, prompts and
responses may be used to improve Google's products, so benchmark images and questions sent on the free tier could
enter future training data. This does not affect a run made before such training, but it may contaminate later
evaluations of the same benchmark. Use a paid tier with no data use for runs meant to be repeated, and record the
tier used in the freeze record of `docs/methodology.md` (section 12). 

Status (2026-12-03): requests have now been sent on the Gemini free tier: model discovery and image probes (one
96×96 synthetic square each, `evidence/gemini_models.json`), then the dev-split pilot, then the frozen test split.
Only public fields are sent, and the dataset contains no personal or confidential data. The assessment and decision
are in ADR-009 (`docs/decisions.md`): this evaluation is unaffected; later evaluations of Google models on this split
may be contaminated and should also use a freshly generated, sealed split.
