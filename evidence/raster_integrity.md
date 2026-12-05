# Raster integrity evidence (audit M3)

Produced on 2026-12-05 on an Apple M1 (macOS, Python 3.12, resvg-py 0.5.0). The working tree was based on git
`f2bc670` with the raster-check changes uncommitted. Method and limits: `docs/validation.md`, section "Raster
integrity".

Commands (each JSON file is the `--out` of its command; the content is deterministic, with no timing):

```
uv run visuforge raster-check outputs/benchmark           --faults --out evidence/raster_integrity_benchmark.json   # exit 0
uv run visuforge raster-check outputs/challenge_direction --faults --out evidence/raster_integrity_challenge.json   # exit 0
uv run visuforge raster-check outputs/dev                 --faults --out evidence/raster_integrity_dev.json         # exit 1 (one fault missed, below)
```

Input identity was checked before the runs. The four manifest hashes of `outputs/benchmark` equal
`evidence/benchmark_manifest.json` (images `733024a3c390b36c…`, public tasks `58f1ff00062a56a6…`), and those of
`outputs/challenge_direction` equal `evidence/challenge_direction/manifest.json` (images `dc9725566bb9bb49…`).

| Dataset | Clean images flagged | Labels classified | Largest clean component (threshold 4 px) | Largest clean label ratio (threshold 1.0) | PNG-only faults detected |
|---|---|---|---|---|---|
| benchmark | 0 / 240 | 2,904 | 1 px | 0.862 | 3,739 / 3,739 |
| challenge_direction | 0 / 20 | 236 | 1 px | 0.781 | 297 / 297 |
| dev | 0 / 56 | 694 | 1 px | 0.855 | 875 / 876 |

The one dev miss is `sc_403b99433299`, a "40 px pipe stub" drawn on top of an existing collinear pipe at a crossing.
It thickens that pipe by about half a pixel and changes nothing a viewer could read. It still counts as a miss.

Per-fault counts, and whether the mask test or the label test fired, are in each JSON under
`fault_matrix.by_fault`. On the benchmark, one-digit label changes were caught by the mask test in 353 of 480 cases
and by the label test in 480 of 480.

Docker (`docker build -t visuforge:raster-check .`, linux/arm64, resvg-py 0.5.0 from the dev group, Dockerfile
unchanged) gave identical summaries:

- `raster-check` on read-only mounts of `outputs/benchmark` and `outputs/dev`: 0 issues, labels 2,904 and 694,
  ratios 0.8617 and 0.8551.
- `outputs/challenge_direction --faults`: 297/297, ratio 0.7805.
- `test tests/unit/test_raster_integrity.py`: 10 passed, 1 skipped (needs `outputs/benchmark`).

## Independent re-verification (2026-12-05, after commit 8220634)

Counts were recomputed from the three JSON files (sum of `fault_matrix.by_fault[*].applied` / `.detected`):
benchmark 3,739/3,739, challenge_direction 297/297, dev 875/876, total 4,911/4,912. Clean images: 240 + 20 + 56 =
316, `n_issues` 0 each, `clean_rerender_mismatch` empty. All match the figures above.

Re-runs (local, resvg-py 0.5.0, no network), each output compared with `cmp` against the stored JSON:

```
uv run visuforge raster-check outputs/challenge_direction --faults --out <scratch>.json   # exit 0, ~68 s, byte-identical
uv run visuforge raster-check outputs/dev                 --faults --out <scratch>.json   # exit 1 (the one miss), byte-identical
```

So the output is deterministic. The benchmark was not re-run (about 16 min); its stored JSON is the evidence.
`uv run pytest -q -k raster`: 11 passed. `uv run visuforge validate outputs/benchmark` and
`outputs/challenge_direction`: exit 0 each. Manifest hashes equal the freeze record
(`evidence/freeze/gemini_light__gemini-3.5-flash-lite.json` `benchmark_hashes`) and `docs/methodology.md` section 14
(challenge). `git diff 8220634~1 8220634 --stat` touches no file in `src/visuforge/evaluate/` or `metrics.py`.

The missed fault, concretely: `sc_403b99433299`, `pipe_stub_added`, pipe group 2. Its longest segment is vertical at
x = 840, so the stub starts at (840,480), a scene crossing, and runs to (800,480). That is the line of pipe group 8
(horizontal, y = 480, same 3 px width), so the stub is drawn over existing ink. The PNG changes in 205 pixels
(78 by more than 0.05 luminance, maximum 0.41, within x 800-838, y 478-479). Only 1 pixel newly crosses the 0.35 ink
threshold, and the rest lie within the 1 px dilation of reference ink, so no component reaches the 4 px minimum and
the label test is not involved. The generator does not exclude stubs that coincide with an existing pipe, so this
instance is essentially invisible, but it is counted as a miss.

Scope: these are fault-injection detection rates on these three datasets, for ten modelled fault types, one resvg
version and the bundled DejaVu fonts. They are not a universal image-validation accuracy guarantee. Not detectable:
changes under the 4 px component threshold or within 1 px of existing ink; colour or light-grey changes (colour-blind
thresholds); faults shared by SVG and PNG; label changes outside one-digit and same-kind swaps unless the mask test
fires (clean worst ratio 0.86 against 1.0). Results depend on the resvg re-render and fonts: another resvg version
needs re-validation on clean data.

Do not conflate four kinds of evidence: (a) dataset fault injection, validators on scene/SVG faults
(`evidence/fault_matrix.json`); (b) PNG/raster fault injection, this file; (c) software solver mutation testing, mutmut
(`evidence/mutation_testing_solvers.md`); (d) independent reference-answer verification, Solver B on the reconstructed
SVG plus the Rust verifier (`evidence/validation_summary.json`, `evidence/rust_verify_summary.json`).
