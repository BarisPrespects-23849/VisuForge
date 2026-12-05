# Validation

How we establish that every reference answer is correct for the image a model actually sees, and the evidence
that the checks work. Numbers come from files in `evidence/`, each starting with the command that produced it.
State: git `4867388`, 2026-12-03, Apple M1, macOS, Python 3.12.1. The benchmark files were generated on the tree
that became `9bcac2a`, and regenerating at `4867388` reproduces them (`evidence/benchmark_regen_check.txt`).

## Layers of checking

1. **By construction.** The router never produces collinear overlaps, T-contacts without a dot or
   non-perpendicular crossings. It also blocks collinear near-misses: a pipe may not end in line with an unrelated
   pipe within 40 px (`layout.py`, audit F1). This is a design property, not evidence. The checks below re-test it
   on the output.
2. **At generation, per scene** (`dataset.render_and_validate`): geometry, correspondence and pixel checks on the
   rendered SVG and PNG. A scene with any issue is rejected and a new seed is drawn.
3. **At generation, per task** (`dataset.verify_task`): Solver B answers from the SVG reconstruction. A task is
   `accepted` only if Solver B equals Solver A, every label in the question is visible, and the scene had no render
   issues. Otherwise it is written to `private/` as `quarantined` and left out of `public/`. `QuestionSpec` rejects
   malformed specs at construction: per-family required fields, and `src ≠ dst` (audit F5).
4. **After export** (`visuforge validate <dir>`): every check is recomputed from the files on disk, without
   trusting stored flags. Exit code 1 on any issue.
5. **Fault injection** (`visuforge faults <dir>`): corrupt copies of a clean dataset and confirm that the
   validators flag each corruption.
6. **Cross-language**: the Rust verifier re-derives every reference from the scene JSON.

## Validators

| Check (`validate` name) | What it checks | What it cannot catch |
|---|---|---|
| `structure`, `files` | manifest and both task files exist; every scene has its JSON and SVG; every image exists | — |
| `manifest_hashes` | all four manifest hashes: both task files, the set of scene ids, and the sorted **pixel** hashes of every PNG | — |
| `schema` | every private line parses as a `TaskRecord` and every scene as a `Scene` (pydantic, including scene integrity and `QuestionSpec` rules) | semantic errors in well-formed records |
| `unique_ids` | no duplicate `task_id` | — |
| `image_checksum` | the decoded-pixel hash of each PNG equals `image_sha256` (ADR-007) | a wrong image with a matching recomputed hash (caught by the pixel and correspondence checks instead) |
| `geometry` (SVG) | SVG reconstructs; labels and symbols inside the canvas and above the legend; label size ≥ 16 px; labels do not overlap labels, symbols or pipes; pipes do not pass through symbols; parallel pipes ≥ 16 px apart; **no collinear near-miss** (end-to-end gap ≤ 40 px between unrelated collinear segments with no symbol between); **no pipe within 12 px of an unrelated junction dot**; crossings ≥ 18 px from bends and ends, ≥ 30 px from dots and other crossings, ≥ 14 px from symbols | label width is estimated (0.64 × font size per character); label-to-pipe clearance is only < 2 px (observed minimum 19 px, audit F6) |
| `correspondence` | the graph reconstructed from the SVG has exactly the scene's nodes (type and state), directed edges, crossings (±1 px) and instrument labels. A crossing near a dot is exempt only if both pipes end at that dot (audit F2) | a bug shared by the Scene and the reconstructor's reading of our SVG grammar |
| `pixels` (PNG) | PNG format, 1280×960, RGB, no metadata chunks other than `dpi`; junction dots dark; closed valves filled, open valves hollow; running-pump triangle and stopped-pump X visible; label contrast ≥ 4.5:1; crossings have no dot-like blob and are not cluttered | probes sample fixed offsets at SVG-derived locations; they are heuristics, not OCR, and do not read label text |
| `reference_solver_a` | stored reference equals Solver A recomputed on the scene JSON | a semantic error in Solver A that Solver B shares |
| `reference_solver_b` | stored reference equals Solver B on the graph reconstructed from the SVG | — |
| `answerability` | every label named in the question exists in the reconstructed graph; runs independently of Solver A | skipped when the SVG cannot be reconstructed (geometry and `reference_solver_b` report that case) |
| `question_text` | question text equals the template rendered from its `spec` | — |
| `counterfactual` | each pair has exactly 2 members, identical question text and different scenes; sensitivity answers differ; invariance answers equal | pixel localisation is checked at generation only (bounding box, audit F4) and is not re-checked here |
| `matched_groups` | each group has exactly one trap and one control on the same scene, operator and family; labels exist; M flips the trap and not the control (re-solved); the control's tags equal the trap's tags minus M; flow members share the answer | — |
| `leakage` | public lines have exactly the 4 public keys and contain none of `reference`, `scene_id`, `solver`, `traps`, `misread`, `answer":`; every public task is an accepted private task; image filenames equal the pixel-hash prefix | answers encoded in pixels some other way; wording that hints at the answer |

### Benchmark validation result

`evidence/benchmark_validate.log` and `evidence/validation_summary.json` (`uv run visuforge validate
outputs/benchmark`): `ok: true`, 0 issues. Checks run: answerability 498, correspondence 240, counterfactual 90,
files 240, geometry 240, image_checksum 498, leakage 498, manifest_hashes 1, matched_groups 37, pixels 240,
question_text 498, reference_solver_a 498, reference_solver_b 498, schema 498, unique_ids 1.
The dev split also validates cleanly (137 tasks, matched_groups 10; `evidence/dev_validate.log`).

### Solver agreement and quarantine

`evidence/benchmark_validation_report.json`: `solver_agreement` checked 498, agree 498; 0 quarantined tasks.

### Rejections during generation

From `scene_rejections` in `evidence/benchmark_manifest.json`. These attempts were discarded before any task was
written, and a new seed was drawn each time.

| Reason | Count | Meaning |
|---|---|---|
| `GenerationError: layout failed after 25 tries` | 36 | the router could not place and route the graph under the drawing rules |
| `GenerationError: too many components (19–32)` | 19 | graph exceeded the level's `max_components` (sizes 19, 23, 24, 25, 26, 27, 28, 32 occurred 1, 1, 3, 3, 5, 1, 3, 2 times) |
| `render_validation` | 4 | a main scene failed the render validators (all level 5; examples below) |
| `cf_base_generation` | 32 | a counterfactual base scene could not be generated |
| `cf_base_render_validation` | 5 | a counterfactual base scene failed the render validators |
| `cf_orphan_component` | 103 | a candidate `remove_pipe` mutation would have left a component with no pipe |

The four `render_validation` examples in `evidence/benchmark_validation_report.json`: three were rejected by the
new collinear near-miss rule (40 px gaps), one together with `pipe point out of area`, and one by `pipe point out of
area` alone. These are direct evidence that the validators reject renders the pipeline itself produced, not only
injected faults. Dev split rejections (`outputs/dev/manifest.json`): layout failed 14, too many components 4,
`RenderError: no arrow placement` 1, cf_base_generation 7, cf_base_render_validation 2, cf_orphan_component 26.

## Fault-injection matrix

`visuforge faults` copies a clean dataset once per fault, applies one corruption, **re-hashes the task files in the
manifest** (so detection cannot come only from the task-file checksums), runs `validate` and records which checks
fired. A fault counts as detected only if at least one of its *expected* detectors fires.

Result on the benchmark (`evidence/fault_matrix.json`, `evidence/fault_matrix.log`):
**baseline clean: true; 21 faults applied; 21/21 detected.**

| Fault | Category | Expected detector(s) | Checks that fired |
|---|---|---|---|
| wrong_reference_bool | incorrect reference | solver_a, solver_b | reference_solver_a, reference_solver_b |
| wrong_reference_set | incorrect reference | solver_a, solver_b | reference_solver_a, reference_solver_b |
| reversed_edge_scene_only | reversed graph edge | correspondence | correspondence |
| valve_flipped_scene_only | wrong valve state | correspondence | correspondence, matched_groups, reference_solver_a |
| valve_flipped_svg_only | image–scene mismatch | correspondence | correspondence, pixels, reference_solver_b |
| valve_painted_png_only | image–scene mismatch | pixels | leakage, manifest_hashes, pixels |
| missing_label_svg | missing label | geometry | geometry, reference_solver_b |
| junction_dot_dropped_svg | crossing/junction ambiguity | geometry | geometry, reference_solver_b |
| junction_dot_erased_png | crossing/junction ambiguity | pixels | leakage, manifest_hashes, pixels |
| dot_on_crossing | crossing/junction ambiguity | correspondence, pixels, geometry | correspondence, geometry, leakage, manifest_hashes, pixels |
| clipped_component | clipped component | geometry | geometry, leakage, manifest_hashes, reference_solver_b |
| duplicate_task_id | duplicate id | unique_ids | unique_ids |
| corrupted_metadata | corrupted metadata | schema | leakage, schema |
| bad_image_checksum | corrupted metadata | image_checksum | image_checksum, leakage |
| question_text_mismatch | corrupted metadata | question_text | question_text |
| unanswerable_label | insufficient visual evidence | answerability | answerability, reference_solver_a |
| reference_leaked_public | answer leakage | leakage | leakage |
| answer_in_png_metadata | answer leakage | pixels | pixels |
| answer_derived_filename | answer leakage | leakage | files, leakage |
| sensitivity_pair_unchanged | counterfactual | counterfactual | counterfactual |
| invariance_pair_changed | counterfactual | counterfactual, solver_a | counterfactual, reference_solver_a, reference_solver_b |

How to read the extra detections:
- A fault that changes PNG pixels also trips `leakage` (the filename no longer equals the pixel-hash prefix) and
  `manifest_hashes` (the image set hash changes). The matrix still requires the expected detector (`pixels` etc.),
  and it fired.
- `dot_on_crossing` is now caught by `geometry` and `pixels` as well as `correspondence`. At `cc8b5da` only
  `correspondence` caught it.
- `valve_flipped_scene_only` also trips `matched_groups` because the flipped valve changes a matched group's
  re-solved answers.

The same matrix runs on a smaller fixture in the test suite (`tests/faults/test_fault_matrix.py`) and inside
`visuforge demo` (21/21 on the demo dataset at `4867388`, `evidence/demo.log`).

**Fault coverage gaps (open).** The audit's F2 cases have no fault of their own: a crossing within 12 px of a dot
that both pipes do not share, and a pipe passing through a foreign dot. The new rules cover both, but the fault
matrix does not inject them.

## Raster integrity: PNG vs SVG (audit M3)

Models see the PNG. Every check above verifies references against the scene JSON or the SVG, and the PNG is
rasterised by Pillow from the same display list as the SVG. The pixel probes cover only dots, valve fill, pump
glyphs, label contrast and crossings, so a reversed arrowhead, a missing pipe or swapped labels in the PNG alone
passed every validator (audit M3). `visuforge raster-check DATASET` closes this gap. It is a **separate command**:
it does not change `visuforge validate`, the datasets, their hashes or any frozen file.

**Independence.** The check reads only `private/tasks.jsonl` (image to scene id), `private/svg/<scene>.svg` and
`public/images/*.png`. It re-renders the SVG with **resvg**, a Rust SVG renderer with its own path rasteriser and
text shaper, through the optional `resvg-py` wheel (extra `raster`; MIT). It loads only the bundled DejaVu fonts,
with no system fonts. It never touches the display list, the SVG writer or the Pillow rasteriser:
`tests/unit/test_raster_integrity.py` fails if `validate/raster_integrity.py` imports `visuforge.render`, the scene,
the generator, the solvers or `networkx`. The chain is therefore scene ⇔ SVG (`correspondence`) and SVG ⇔ PNG
(`raster-check`).

**What it checks** (per public image):

1. **Ink masks, whole canvas.** A pixel counts as ink below luminance 0.35 and as faint ink below 0.65. *Missing*
   ink is reference ink with no faint PNG ink within 1 px. *Extra* ink is PNG ink with no faint reference ink
   within 1 px. Discrepant pixels are grouped into 8-connected components, and any component of ≥ 4 px is an issue.
   This catches shapes: pipes and pipe segments (missing or extra), arrowhead orientation, valve fill, pump glyphs,
   junction dots, and gross label changes.
2. **Labels, OCR-free.** Every SVG `<text>` containing a digit (symbol and instrument labels) is classified among
   confusable alternatives: each one-digit substitution plus every other same-length label in the scene. resvg
   draws all of them at the label's own position. The PNG patch must be closer to the expected text than to every
   alternative. The comparison uses a 3 px box blur, and each 8 px column strip may shift ±2 px horizontally and
   ±1 px vertically, because the two renderers space glyphs slightly differently. A distance ratio
   (expected / best alternative) ≥ 1 is an issue. This test exists because the 1 px mask tolerance cannot
   separate glyphs such as 6/8 or 4/6.

**Clean data (false positives).** These are deterministic outputs of the command and contain no timing.

| Dataset | Images | Labels | Issues | Largest discrepant component (missing / extra) | Largest label ratio |
|---|---|---|---|---|---|
| benchmark (`evidence/raster_integrity_benchmark.json`) | 240 | 2,904 | 0 | 1 px / 0 px | 0.862 |
| dev (`evidence/raster_integrity_dev.json`) | 56 | 694 | 0 | 1 px / 0 px | 0.855 |
| challenge_direction (`evidence/raster_integrity_challenge.json`) | 20 | 236 | 0 | 1 px / 0 px | 0.781 |

The margins are a 1 px clean component against the 4 px threshold, and a 0.86 clean ratio against the 1.0
threshold. The benchmark's four manifest hashes were checked against `evidence/benchmark_manifest.json` before the
run, and the challenge hashes against `evidence/challenge_direction/manifest.json`. A Docker run (linux/arm64) of
the clean check gave the same summary for benchmark, dev and challenge.

**Detection (PNG-only fault injection, `--faults`).** `validate/raster_faults.py` simulates rasteriser bugs. For
every scene it first checks that re-rasterising the clean display list reproduces the published PNG pixel for
pixel. It then edits the display list *after* the SVG was written and rasterises the edit with the production
rasteriser, so the SVG and scene stay as published. Instances are chosen deterministically, and an edit that
leaves the pixels unchanged is not counted.

| Fault (benchmark, 240 scenes) | Applied | Detected | by mask | by label test |
|---|---|---|---|---|
| arrowhead reversed (mirrored in place) | 480 | 480 | 480 | 0 |
| one pipe segment not drawn | 480 | 480 | 480 | 0 |
| whole pipe + arrowhead not drawn | 240 | 240 | 240 | 0 |
| extra 40 px pipe stub (T without dot) | 480 | 480 | 480 | 8 |
| two same-kind labels swapped | 480 | 480 | 468 | 480 |
| one label digit changed | 480 | 480 | 353 | 480 |
| valve fill flipped | 471 | 471 | 471 | 0 |
| pump state glyph flipped | 198 | 198 | 198 | 0 |
| junction dot removed | 240 | 240 | 240 | 0 |
| dot drawn on a crossing | 190 | 190 | 190 | 0 |
| **total** | **3,739** | **3,739** | | |

Challenge: 297/297 (no crossings, so no `dot drawn on a crossing`). Dev: 875/876. Combined: 4,911/4,912 injected
PNG-only faults detected (3,739 + 297 + 875 detected of 3,739 + 297 + 876 applied), and 0 of 316 clean images
flagged. The one miss is `sc_403b99433299`, `pipe_stub_added`, "40 px pipe stub added on pipe group 2". Group 2
runs (780,560) -> (840,560) -> (840,240) -> (902,240). Its longest segment is the vertical x = 840, so the stub
starts a quarter of the way along, at (840,480), which is a listed crossing of the scene, and runs to (800,480). That
is exactly the line of another pipe (group 8, horizontal at y = 480 from x = 720 to 902) and has the same width (3
px). The stub is therefore drawn on top of ink that is already there. The faulty PNG differs from the clean one in
205 pixels (78 by more than 0.05 luminance, maximum 0.41, bounding box x 800-838, y 478-479). Only 1 pixel crosses
the ink threshold (0.35) where it did not before, and every changed pixel lies within the 1 px tolerance of
reference ink (`missing`/`extra` masks use the faint threshold 0.65 dilated by 1 px). No component reaches the 4 px
minimum, and the label test is not involved. No connectivity a viewer could read changes. It is counted as a miss
anyway, and the dev `--faults` run exits 1 because of it. The three faults of the audit's
`a5_png_faults.py`, with its exact arrowhead edit (point reflection through the centroid), are a regression test.
The suite also runs the fault matrix on the small fixture dataset (6 scenes, every fault type, ≥ 3 instances
each).

Run it: `uv sync --extra raster` (already in the dev group and in the Docker image), then
`uv run visuforge raster-check outputs/benchmark [--faults] [--out FILE]`. Exit 0 means clean (and every injected
fault detected), 1 means any issue, and 3 means skipped because `resvg-py` is not installed. The skip prints a
`SKIPPED:` message with the install command. A clean check takes about 0.1 s per image. `--faults` takes about
16 min on the benchmark (Apple M1).

**Limits.**
- It compares the PNG with the SVG. A fault shared by both, i.e. in the display list or the scene, is out of scope
  here and is the job of `correspondence` and the solvers.
- The label test only knows the alternatives it enumerates: one-digit changes and the scene's other labels. Letter
  changes and multi-character changes are left to the mask test, which catches them when they move ≥ 4 px of ink
  beyond 1 px. A change confined to sub-pixel anti-aliasing is invisible to both tests, and to a model too.
- Ink thresholds make the check colour-blind. A wrong but still dark colour, or a light-grey element, is not
  compared. All semantic elements are drawn in the dark ink of every style.
- Thresholds were calibrated on these three datasets. Evidence of zero false positives is limited to them and to
  resvg-py 0.5.0. A different resvg version could shift anti-aliasing and must be re-checked on clean data.
- The fault types are our model of rasteriser bugs. They are not an exhaustive list of what a renderer can get wrong.

### Raster integrity: independent re-verification (2026-12-05)

Re-checked from the stored JSON and by re-running the code.
- **Counts recomputed from `evidence/raster_integrity_*.json`** (`fault_matrix.by_fault`, sums of `applied` and
  `detected`): benchmark 3,739/3,739, challenge_direction 297/297, dev 875/876, total 4,911/4,912. Clean images
  inspected: 240 + 20 + 56 = 316, `n_issues` 0 in each. `clean_rerender_mismatch` is empty in all three.
- **Re-run**: `uv run visuforge raster-check outputs/challenge_direction --faults --out <file>` (exit 0, about 68 s)
  gave a JSON byte-identical (`cmp`) to `evidence/raster_integrity_challenge.json`, so the output is deterministic.
  The dev set was re-run the same way (see `evidence/raster_integrity.md`).
- **Frozen artifacts untouched**: `visuforge validate outputs/benchmark` and `outputs/challenge_direction` both exit
  0, and their manifest hashes equal the freeze record (benchmark) and methodology section 14 (challenge). Commit
  `8220634` changes no file under `src/visuforge/evaluate/` or `metrics.py` (it adds `validate/raster_*.py`, a CLI
  command, a test, docs, evidence, a `raster` extra in `pyproject.toml` and `uv.lock`).
- **Tests**: `uv run pytest -q -k raster`: 11 passed.

**Scope of the claim.** These figures are fault-injection detection rates on these three datasets, for the ten
fault types in `raster_faults.py`, with resvg-py 0.5.0 and the bundled DejaVu fonts. They are **not** a universal
image-validation accuracy guarantee and do not predict the detection rate on other datasets, other renderers or
faults we did not model. The 0 false positives are likewise measured only on the 316 clean images.

**Limitations (what it cannot detect).**
- Faults confined to what the thresholds ignore: changes under 4 px of connected ink, within 1 px of existing ink
  (the missed stub is of this kind), or in colour or light-grey elements (the check is colour-blind).
- Faults shared by the SVG and PNG (scene or display-list errors), and anything about how a model reads the image.
- Label errors outside the enumerated alternatives (one-digit changes and swaps of same-length labels), unless the
  mask test fires. The label test needs the resvg and DejaVu glyph shapes to resemble the Pillow ones; its clean
  maximum ratio is 0.86 against a threshold of 1.0, so the margin is finite and depends on the renderer version and fonts.
- Dependence on the resvg re-render: a different resvg version or a font change can shift anti-aliasing and
  must be re-validated on clean data. Without `resvg-py` the command skips (exit 3).

**Four different kinds of evidence (do not conflate).**
| Kind | What it tests | Evidence |
|---|---|---|
| (a) Dataset fault injection | validators (`visuforge validate`) on scene / SVG faults | `evidence/fault_matrix.json` |
| (b) PNG/raster fault injection | PNG-vs-SVG integrity (`raster-check`), this section | `evidence/raster_integrity_*.json` |
| (c) Software solver mutation testing | whether the tests catch mutations of solver source (mutmut) | `evidence/mutation_testing_solvers.md` |
| (d) Independent reference-answer verification | Solver B on the reconstructed SVG and the Rust verifier agree with the reference answers | `evidence/validation_summary.json`, `evidence/rust_verify_summary.json` |

## Evaluation-side safeguards

These protect scoring rather than references, and are part of the pre-registered protocol (`docs/methodology.md`).

- **Parser hardening** (`evaluate/parse.py`, 19 regression cases in `tests/unit/test_eval_parse_hardening.py`):
  last `FINAL:` marker wins, markdown, inline and full-width-colon variants included; echoed `<answer>` placeholders
  are ignored; Unicode dashes are normalised; leading `yes`/`no` with trailing text is accepted; `none`-prefixed
  phrasings give an empty set; integers with unit words are accepted; endpoint tanks in a route answer are dropped;
  malformed and instrument labels are kept, so they make an answer wrong instead of being silently dropped. Known
  remaining gaps are listed in `docs/limitations.md`.
- **`truncated` status.** An unparseable response whose finish reason is an output-budget stop (`MAX_TOKENS`,
  `length`, `max_tokens`) is labelled `truncated`, separate from `invalid`. Both count as wrong under strict
  accuracy.
- **Settings in run identity and cache key.** `settings_sha256` (model, max_tokens, temperature, thinking budget,
  extra_body …) is part of both, so a resumed run cannot mix settings regimes.
- **Bootstrap clustering.** Both members of a counterfactual pair form one resampling cluster (`metrics.cluster_id`).

## Code mutation testing of the solvers (mutmut)

`evidence/mutation_testing_solvers.md` (run by the coordinator at commit `cc8b5da`, before the audit-driven
changes; mutmut 3.10.0, `uv run mutmut run --max-children 4`). Targets: `solvers/primary.py` (Solver A) and
`solvers/independent.py` (Solver B).

| Run | Mutants | Killed | Timeout | Survived | Score |
|---|---|---|---|---|---|
| 1 | 383 | 346 | 1 | 36 | 90.6 % |
| 2 (after closing two gaps) | 383 | 363 | 1 | 19 | 95.0 % |

The solvers-and-rendering audit (a separate read-only AI agent, same model family) re-ran mutmut and reproduced run 2 exactly. It confirmed all 19 survivors as equivalent for
generated inputs. For two of them (#14, #15) the stated mechanism was wrong (`has_path` with a `None` endpoint
returns True rather than raising), and one (#13) exposed the malformed-spec defect F5, since fixed by `QuestionSpec`
validation (`docs/audit/solvers-and-rendering.md` §1). Only the two solver modules were mutated.

## Test suite

Current counts are measured per environment in `docs/test-counts.md` (host checkout with `outputs/`, fresh clone,
Docker image), with the reason for every skip and xfail. The 4 strict xfails pinned known runner defects R1–R4
(`docs/limitations.md`); those defects were fixed after the cutoff (ADR-011), so use `docs/test-counts.md` for current counts. Skips are environment-only: tests that need gitignored `outputs/` data, `evidence/`,
`git`, `node` or the optional `report` extra skip where those are absent.

Historic logs: `evidence/pytest.log` (`uv run pytest -rA --durations=10`, git `a158370`, clean tree: 254 passed,
4 xfailed, 129.1 s). Earlier: 202 passed at `f2d1407` and 171 at `9bcac2a`. Docker runs of the suite from the
Docker audit are in `evidence/docker/` (`02_test.log`, `08_final_head_snapshot.log`: 138 passed, 1 skipped;
`07_amd64.log`: 170 passed, 1 skipped), taken at earlier trees (`docs/audit/docker-reproducibility.md`).

## Determinism

- Same machine: `evidence/determinism.txt` records `determinism identical: True` and the four manifest hashes. A
  further regeneration at `4867388` matches all four (`evidence/benchmark_regen_check.txt`).
- Across platforms: macOS arm64, Linux arm64 and Linux amd64 (Docker) give the same four hashes
  (`evidence/docker/cross_platform_hashes.txt`, `evidence/docker/04b_host_vs_container.log`). PNG bytes differ
  between macOS and Linux because of the bundled zlib builds, while the decoded pixels are identical. Image identity
  therefore uses pixel hashes (ADR-007).

## Rust cross-language verifier

`evidence/rust_verify_summary.json`, `evidence/rust_verify.log` (`visuforge-verify outputs/benchmark`): 498 tasks
over 240 scenes, **agree 498, disagree 0, undefined 0, errors 0**. By family (from `--out` verdicts): bottleneck
7/7, count 59/59, flow 124/124, isolation 131/131, reach_set 134/134, route_gates 43/43.
`evidence/rust_cargo_test.log`: 11 unit + 3 integration tests passed. The Rust verifier checks Solver A against the scene JSON,
not the image (`docs/rust-verifier.md`).

## Blind spots that remain open

- **Shared structural input (audit F3).** Solver A and Rust read the scene JSON. Solver B binds labels to symbols by
  SVG group, not by position. Within `validate`, no engine reads the PNG beyond pixel probes. The separate
  `raster-check` (above) confirms that the PNG shows what the SVG shows, but it does not interpret the drawing. A
  visually misleading but structurally correct drawing is accepted unless a geometry rule targets it.
- **Counterfactual localisation is bbox-based (F4)** and is not re-checked by `validate`.
- **Clearance thresholds below observed minima (F6):** label-to-pipe < 2 px; label-to-foreign-instrument distance
  unchecked (observed minimum 5 px in the audit's sample).
- **No fault injections for the F2 motifs** (see above).
- **Generation selection at L4–L5 (F7)** is a validity issue, not a correctness issue: accepted scenes are correct
  but filtered.

## Manual checks

- `examples/README.md` contains an AI-assisted trace of one matched group image (level 2) against its stored
  answers. That is a spot check by the documentation agent, not a human audit.
- The blind human audit has not been performed (`docs/human-audit.md`). Its packet was regenerated from the current
  benchmark in `09d614e` (40 of 40 task ids current).
- No reference answer has been edited by hand.

## What validation does not establish

- That the semantics match real plant behaviour (they are a simplified logical model by design).
- That a human reads every image the same way (pending human audit).
- That a model's errors come from perception rather than reasoning (misreading attribution is a heuristic;
  `docs/methodology.md` §8).
