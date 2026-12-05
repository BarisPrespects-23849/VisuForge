# Architecture Decision Records

Each entry: context → decision → consequences. Newest last.

## ADR-001 Python-first; Rust deferred behind a file interface (2026-12-03)
Context: the brief asks for an optional Rust verifier; no Rust toolchain was installed at project start; deadline 2026-12-06.
Decision: build the complete pipeline in Python. The dataset's on-disk format (scene JSON + tasks JSONL) is the stable
interface. A Rust verifier, if built, reads those files directly and re-derives every answer without Python code.
Consequences: Rust adds a third, cross-language solver over the *scene* representation. It does not replace Solver B,
whose value comes from reading the *rendered* artifact. Include Rust only if it builds reproducibly in Docker and agrees on
100% of the accepted tasks.

## ADR-002 Independence through a different input, not just a different implementation (2026-12-03)
Context: two solvers that read the same scene JSON share every renderer bug.
Decision: Solver B runs on a graph rebuilt from the emitted SVG using only geometry (symbol shapes, fills, dots,
arrowheads, line endpoints). It imports nothing from the generator, the Scene model or Solver A (enforced by test).
Consequences: when A and B agree, the reference answer holds for what is actually drawn. The SVG and PNG come from one display
list, so pixel probes on the PNG are a separate check.

## ADR-003 Procedural renderer: one display list, two backends (SVG + Pillow PNG) (2026-12-03)
Context: Graphviz gives no control over crossings or junctions; CairoSVG needs libcairo (fragile on macOS and in Docker).
Decision: custom lattice layout and A* orthogonal router; a primitives display list serialised to SVG and rasterised with
Pillow at 2x supersampling, using a bundled DejaVu font.
Consequences: no system dependencies beyond Python wheels. Drawing conventions (perpendicular crossings only, no T without a
dot, no collinear overlap) hold by construction, and validate/geometry.py re-checks them from the SVG.

## ADR-004 Trap items from misreading operators (2026-12-03)
Decision: tag each question with the misreadings that would flip its answer: crossing-as-junction, ignore-direction,
ignore-state, plus proximity and disconnected tags. These complement counterfactual pairs; they don't replace them. Balancing
keeps trap vs control counts about equal so the trap effect can be estimated against matched controls.

## ADR-005 Interactive dashboard as a self-contained static web app (2026-12-03)
Context: the user wants an interactive explorer; judges run in a standardised Docker environment.
Decision: the reporting layer produces data (JSON) separately from the UI. The primary UI is an interactive single-page
HTML/JS app reading that data (filters, side-by-side counterfactuals, failure explorer, charts). It needs no server and opens
offline. Streamlit stays optional if time allows.

## ADR-006 Fixed canvas and style across difficulty levels (2026-12-03)
Decision: 1280×960 canvas, 18 px bold labels and the same symbol sizes at every level. Difficulty changes only structure
(components, depth, branching, merges, cycles, crossings, distractors, sources), so resolution and formatting don't
confound it.

## ADR-007 Image identity = hash of decoded pixels, not PNG bytes (2026-12-03)
Context: the Docker audit found that PNG bytes differ between macOS and Linux because the Pillow wheels bundle different
zlib builds (zlib-ng vs zlib), while the decoded pixels are identical. Byte hashes made image file names, task records
and manifest hashes platform-dependent.
Decision: `image_sha256` and the image file name prefix come from `render.raster.pixel_sha256` (mode, size, raw pixels).
Validators recompute that hash from the decoded file.
Consequences: benchmark manifests are identical on macOS arm64 and Linux arm64/amd64 (evidence/docker/
cross_platform_hashes.txt). Changing an image's metadata no longer changes its id; metadata leakage is caught by the
PNG-chunk check in validate/pixels.py.

## ADR-008 Audit-driven changes to the trap design (2026-12-03)
- The confirmatory trap test (H3) uses **within-scene matched trap-control groups**, one misreading operator per group.
  The control's tags equal the trap's tags minus that operator exactly. Groups are pooled across operators for the
  confirmatory test (power); per-operator results are exploratory.
- A trap tag requires that the misreading yields a *specific wrong answer*. A misreading that only makes a question
  ill-posed (e.g. two routes) no longer counts, so route_gates and bottleneck items are no longer trap-tagged.
- Bottleneck questions require a decoy open valve reachable from the source, so "the only open valve on the route" no
  longer answers them. The family drops from 19 to 7 tasks; it is exploratory.
- The router forbids collinear near-misses (an unrelated pipe ending in line with another within 40 px), and the geometry
  validator rejects any that remain (audit F1).

## ADR-009a Pre-registration v2 replaces v1 before any real run (2026-12-03)

(Renumbered 2026-12-04: two records were both numbered ADR-009. References to "ADR-009" in frozen records, e.g. the
freeze record's `data_use` text, mean ADR-009b.)
Context: the methodology audit (finding 1, critical) found that `docs/methodology.md` described the 447-task benchmark
and an unmatched H3, while the code and benchmark had moved to 498 tasks and matched groups. No real model had been run.
Decision: rewrite the pre-registration for the current benchmark (hashes pinned in its §1) and record its changes from
v1 (§11). H1 becomes a validity check. H2 uses a family-standardised difference with a minimum of 100 scored tasks per
level band. H3 is one pooled McNemar test over the 37 matched groups. H4 compares identical-answer rates on sensitivity
vs invariance pairs (Fisher exact). Holm runs over the eligible tests per model. Free-tier tiers (A, A + B, full) are
fixed in advance with their subset id hashes, and the dataset regenerated at `4867388` reproduces the pinned hashes.
Consequences: hypotheses and statistics may not change after the first test-split request. A per-model freeze record
(settings_sha256, code hashes, tier) is appended before that model's first request. The H2 and H4 computations must be
committed before the test run.

## ADR-009b Free-tier Gemini evaluation and benchmark contamination (2026-12-03)
Context: the API budget is ₹0, so the only usable frontier models are on the Gemini API free tier. Under Google's
free-tier terms, prompts and responses may be used to improve Google's products. The user accepted this for the dev
pilot and asked for the implications to be assessed before the frozen benchmark is sent.

What a request contains: the system rules (`evaluate/prompt.py`), one public question, its answer format and the
1280×960 PNG. Never references, scene JSON, SVG, trap tags or misreading answers (enforced by
`test_requests_contain_only_public_data`). All content is procedurally generated: no personal, customer or
confidential data. The API key travels only in a request header and is never logged.

Assessment:
- **This evaluation is not affected.** A run measures the model as it is on the day of the run; training on the
  requests can only influence later model versions.
- **Later evaluations of Google models on this exact split may be.** Model responses are logged too, so a future
  model could have seen each question with an answer (right or wrong). This mostly threatens re-runs on newer
  Gemini versions; other providers see the data only if Google publishes it, which it does not.
- **The bigger exposure is publication.** The benchmark, its references and the generator are released publicly
  for the hackathon (MIT). Once it is on the web, crawl-based contamination of all vendors is possible regardless of
  API terms. Free-tier logging adds little to that.
- **The contribution is the factory, not one split.** `visuforge generate` with a new `master_seed` makes a fresh
  split from the same distribution in minutes, and `validate` checks it from files alone. A contaminated split
  can be replaced; this is the main mitigation.

Decision:
1. Proceed with free-tier evaluation of the frozen `test` split (Tier A first), as the user approved.
2. Every freeze record states `data_use` (here: "gemini free tier: prompts/responses may be used by Google").
3. Results from a model released after 2026-12-03 on this split are flagged as potentially contaminated. For such
   models, and for any paid or no-data-use evaluation meant to be repeated, generate a sealed split from an
   unpublished seed and report both.
4. Disclosed in `docs/disclosure.md` and `docs/limitations.md`.

## ADR-010 Directional Shortcut Challenge: opt-in orientations, scoped count wording, shortcut gate (2026-12-04)
Context: audit C1 (`docs/audit/judge-audit-2026-12-04.md`) showed that 97.6% of benchmark pipes run west to east, so a
reader that ignores every arrowhead passes all `ignore_direction` matched groups. Audit M2 showed that the count
wording does not say whether the legend counts. Methodology §11b.3 item 5 calls for a small, separately versioned
supplementary set in which arrow-blind reading cannot succeed systematically. The frozen benchmark and dev splits
must stay byte-identical.

Decision (all opt-in; reached only when a config has a `[challenge]` section; details in `docs/challenge-direction.md`):
1. **Generator** (`generate.generate_challenge_scene`, `layout.place(footprint=...)`, `layout.route_all(orient=...)`).
   A scene has one or two independent subsystems ("bands"). Each band has an orientation, E, W (mirrored), S or N
   (rotated), plus a fan (`out`, or `in` = every pipe reversed) and a shape (`tree2`, `tree3`, `chain`). Placement
   is the frozen layered placement on the band's own lattice, transposed for S/N with a vertical footprint
   (`FOOTPRINT_V`), followed by a lattice transform (mirror / transpose) **before routing**. So the A* router
   enforces the same drawing conventions in every orientation. Each component's outlet port is on the side of its
   orientation. Layout attempts with more than `max_crossings` (default 0) crossings are discarded.
2. **Schema (additive).** `Node.orient`, `Scene.layout_plan` and `QuestionSpec.template` default to `None` and are
   omitted from JSON when `None` (pydantic `exclude_if`). Frozen scenes, specs, task ids and hashes are therefore
   unchanged. This was verified by regenerating `configs/benchmark.toml` (identical to `evidence/benchmark_manifest.json`)
   and `configs/dev.toml` (identical to `outputs/dev/manifest.json`).
3. **Rendering of new orientations.** W: frozen symbols, outlet on the west side. S/N: the valve bow-tie is drawn
   vertically, and labels stay upright, drawn to the right of the symbol. In every non-E orientation the
   running-pump triangle points along the pump's own flow direction. Frozen (orient `None`/`E`) rendering takes
   the unchanged code path.
4. **Reconstruction and probes (additive).** `reconstruct._attach` also accepts pipe ends on the top or bottom side of a
   symbol, and `RNode.label_at` records the label position. `validate/pixels.py` probes a vertical bow-tie above and
   below its apex, and probes a side label where it is drawn. Labels below the symbol and horizontal valves keep the
   old probes; `visuforge validate outputs/benchmark` still passes.
5. **Question template `c1`** (only when `template="c1"`). Count questions ask "How many … in the diagram above the
   legend? Do not count the symbols in the legend box at the bottom." All other families keep the v1 wording.
6. **Counterfactuals.** The existing `reverse_pipe` mutation is used with frozen arrowheads (only one arrowhead
   changes; the localisation check is required). A new invariance mutation, `reorient`, draws the identical graph,
   labels and states with every band mirrored or rotated. The graph and attributes depend only on (seed, fan, shape),
   never on orientation.
7. **New computed tag `reverse_direction`** (challenge tasks only): the answer changes if every arrow is reversed.
   Under `ignore_direction`, flow answers can only gain connectivity, so `ignore_direction`-tagged flow items are
   always "no". `reverse_direction` also tags their "yes" twins, so the direction-sensitive subset can be balanced.
8. **Shortcut gate** (`scripts/challenge_gate.py`). The build is rejected if any arrow-ignoring or constant-answer
   reader scores above 0.60 on the direction-sensitive subset, or if the yes/no, set-size or count answers are
   unbalanced. It uses `visuforge.shortcuts.shortcut_report` plus challenge-specific readers.

Semantics: **no rule in `docs/semantics.md` v1.0 changes.** R1 to R8 hold as written: the arrowhead alone gives
direction, and pumps add no rule beyond R2. Only presentation varies: mirrored and rotated placement, vertical
bow-ties, side labels and rotated pump triangles. In the existing "Drawn as" column of the semantics table these
remain a bow-tie, a circle with a triangle, and a labelled tank, so the document is not edited.
Consequences: a second, separately hashed dataset (`outputs/challenge_direction`, split `challenge`). Its results are
"audit-driven supplementary" and are never pooled with the benchmark (methodology §11b.3 item 5). The subsystems are
small (5-layer trees and chains), so the set measures direction reading, not tracing depth.

## ADR-011 Reliability fixes R1–R4 to frozen `runner.py` / `scoring.py` (APPROVED CONDITIONALLY 2026-12-04)

**Context.** The reliability audit found four defects in frozen files (R1 no run-dir lock, R2 non-atomic
cache/manifest writes, R3 a torn final response line crashes, R4 runner "done" set disagrees with scoring). Fixes are
on branch `fix/reliability-r1-r4` (commits `bc0d06e`, `64d7620`, `740ea99`, `fe32fe0`, `b6b9674`); evidence in
`docs/audit/reliability-fixes-2026-12-04.md`.
**Impact evidence.**
- Scoring 10 mock run dirs gives byte-identical `scored.jsonl` and H1–H4 output under the frozen code
  (`git archive 28fe62e`) and under the fixed code.
- The live run logs (`outputs/runs/test/**`, `supp/**`, `pilot3/**`) were checked for structure only, on 2026-12-04:
  every file ends in a newline, and no task has a non-terminal row after a terminal one. These are the only
  conditions under which the fixed code scores differently, so no collected run would change.
- Frozen hashes change for `runner.py` (`6d23daac…` → `f22e916f…`) and `scoring.py` (`a35077a0…` → `0d97753f…`).
**Proposed decision.** Run the 2026-12-05 cutoff analysis with the frozen code first. Then merge R1–R4 as a recorded
deviation (methodology note, with the evidence above), or re-freeze for any later run. Not merged until the
participant approves.
**Merged now (no frozen file touched):** R6/R7/R8 script fixes (`07e116c`), Docker includes the baselines evidence
(`b49d020`), the determinism-test fix (seed-dependent `RenderError`, not load; `973173a`), and the report (`3a9dc2a`).
**Decision (participant, 2026-12-04): approved conditionally.**
1. The 2026-12-05 cutoff analysis runs on the frozen implementation (`scripts/cutoff_analysis.sh` on `main`).
   Raw responses, frozen code, configuration, dataset hashes and analysis outputs are preserved unchanged.
2. After the analysis, `scripts/compare_r1r4.sh` scores copies of the collected runs with the frozen commit and
   with the fix branch. It compares per-task scores, the H1–H4 outputs and the challenge scoring. A mock rehearsal
   gave IDENTICAL on all three.
3. If everything is identical (exit 0), merge R1–R4 as a documented post-evaluation reliability correction: a
   methodology deviation note plus the compare log. If anything differs (exit 1), stop and escalate. Do not merge.


**Outcome (2026-12-05).** The cutoff analysis ran on the frozen code at 06:32:29Z. `scripts/compare_r1r4.sh`
then reported IDENTICAL for per-task scores, H1–H4 and challenge scoring (`evidence/analysis/r1r4_compare/`). The
normalised predictions are the same by construction too: `parse.py`, `hypotheses.py` and `metrics.py` do not differ.
The only `scoring.py` change acts on a torn final line, and no collected file has one. The frozen commit is tagged
`frozen-eval-2026-12-03` (local). R1–R4 were merged into `main` as a post-evaluation reliability correction
(methodology §13.4). Any later model run needs a new freeze record against the merged hashes.

## ADR-012 Pin Pillow's BASIC text layout in the rasteriser (2026-12-05)

On Linux hosts with `libfribidi` installed (GitHub's Ubuntu runner), Pillow selects its `raqm` layout engine and
draws different glyph pixels, so image hashes (and task files, which name images by pixel hash) differed from the
freeze record; scene hashes matched. macOS and the project Docker image have no `raqm`, which is why earlier
cross-platform checks passed. `render/raster.py` now passes `layout_engine=ImageFont.Layout.BASIC`. Where `raqm` is
absent this was already the engine, so the frozen dataset hashes are unchanged (checked on macOS and in Linux
Docker with and without `libfribidi`). No frozen evaluation file changed. Earlier statements of macOS/Linux pixel
identity were measured without `raqm`.
