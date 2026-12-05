# Docker / reproducibility audit

Date: 2026-12-03 · HEAD `1015809` · Docker Desktop 4.80.0, engine 29.6.1, host macOS arm64 → linux/arm64 VM.
All logs (exact commands + real output) are in `evidence/docker/`. No API keys were passed to any container, and no paid
API was called. Most containers ran with `--network none`.

## Summary

| Check | Result | Evidence |
|---|---|---|
| Clean build `docker build --no-cache -t visuforge:audit .` | OK, 15.9 s wall, image 599 MB (599,120,689 B) | `01_build_default.log`, `01c_image_inspect.log` |
| No secrets in image | `/app/.env` absent; no `.env*` file anywhere on the image filesystem | `01c`, `08` |
| `docker run --rm visuforge:audit test` | **138 passed, 1 skipped**, 73.9 s; the skip is `test_report_build.py:214: node not installed` (a clean skip) | `02_test.log` |
| Offline demo with a host volume | exit 0, 36.5 s, `--network none`; 451 files / 7.7 MB land in host `outputs/docker-demo/demo/{dataset,evidence,report,runs}`; validate ok=True (671 checks); faults 21/21 detected | `03_demo.log` |
| Linux arm64 vs linux/amd64 (benchmark.toml) | **all 724 files byte-identical** | `07b_parity.log` |
| macOS host vs Linux container (benchmark.toml) | scenes + SVG identical; **all 240 PNGs differ in bytes but are pixel-identical** (details below) | `04a`, `04b`, `04c` |
| `--target with-rust` + `visuforge-verify` on a dev dataset | 141/141 agree, 0 disagree, 0 errors, 56 scenes | `05_rust.log`, `08` |
| `eval estimate` (example config) / mock run / keyless real run | estimate exit 0; mock 141 responses, labelled `mock: true`; real run exits 1 with `ANTHROPIC_API_KEY is not set (environment or .env)`, preceded by a full traceback (see R2) | `06_eval.log` |
| `docker build --platform linux/amd64` + `test` | build 22.4 s, 575 MB; 170 passed, 1 skipped, 112 s under emulation (tree had drifted; see note) | `07_amd64.log` |
| Final check: `git archive HEAD` snapshot + final Docker files | build OK; **138 passed, 1 skipped**; non-root demo (`--user uid:gid`) OK; the exact new CI Rust step passes | `08_final_head_snapshot.log` |

Note on tree drift: other workstreams edited `src/` and `tests/` while this audit ran. Steps 1–4 used an image built
when `git status` showed only Docker-file changes, so those results describe HEAD. The amd64 test count (170) and one
mid-audit arm64 rebuild (`07b`: 1 failure in `test_render_rejection_rate_is_low`, 168 passed) reflect in-flight WIP,
not Docker. The final run (`08`) builds from `git archive HEAD` to remove that effect.

## Cross-platform determinism (step 4)

Benchmark manifest `hashes`:

| | scenes | images | public_tasks | private_tasks |
|---|---|---|---|---|
| host `outputs/benchmark/manifest.json` | 6ae5e496… | e2de8186… | b4288b01… | 77c3bf56… |
| host fresh gen (same code, scratch dir) | 6ae5e496… | e2de8186… | b4288b01… | 77c3bf56… |
| container linux/arm64 | 6ae5e496… | **fc48f1b9…** | **5b796d84…** | **40e8cb68…** |
| container linux/amd64 | 6ae5e496… | fc48f1b9… | 5b796d84… | 40e8cb68… |

Per-file sha256 (724 files, excluding run_stats.json), macOS vs Linux:
- 240 scene JSON + 240 SVG: **0 differ**.
- 240 PNG: **240 differ in bytes**. When the PNGs are paired by scene_id and decoded to RGBA, **240/240 are pixel-identical**
  (all 1280×960).
- `public/tasks.jsonl` differs only in `image`. `private/tasks.jsonl` differs only in `image` and `image_sha256`. Task ids
  match (509), and so do answers and references. `manifest.json` differs as a result.

Root cause: `render/raster.py:107` writes the PNG with `compress_level=9`, and the PNG file name and `image_sha256` come
from the PNG bytes. Both platforms use Pillow 11.3.0 and FreeType 2.13.3, but the macOS wheel bundles **zlib-ng 1.3.1**
while the Linux wheel uses **zlib 1.2.13**. The same pixels therefore compress to different bytes. Rasterisation itself
is deterministic across platforms.

## Defects fixed (Docker-owned files only)

1. **Default build target was `with-rust`** (the last stage). A plain `docker build` was pulling and compiling the Rust
   toolchain, so the "Python-only" image actually contained the verifier. Fix: an empty `runtime` stage now comes last,
   with a comment saying it must stay last.
2. **`.dockerignore` hardening**: excludes `.env`, `.env.*`, `**/.env*`, `*.pem`, `*.key`, `.github`, `.claude` and `evidence`.
   The build context is now about 48 kB.
3. **`MPLCONFIGDIR=/tmp/matplotlib`** is set so that `--user "$(id -u):$(id -g)"` (non-root, which avoids root-owned
   files on Linux bind mounts) works without matplotlib cache warnings or failures. A usage comment was added.
4. **Entrypoint passthrough**: `sh`, `bash`, `python`, `pytest`, `visuforge` and `visuforge-verify` now run directly,
   so `docker run visuforge:rust visuforge-verify <dir>` works. Previously it became `visuforge visuforge-verify` and
   failed. `test` and the CLI passthrough are unchanged.
5. **CI docker job** now also checks that the image has no `/app/.env`, runs `docker run visuforge test`, runs the demo
   offline as non-root with a host bind mount and checks that `outputs/demo/report/index.html` exists, and runs
   `visuforge-verify` in the Rust image. `visuforge-verify` exits 1 on any disagreement. The YAML parses.

Diff summary: `Dockerfile` (+runtime stage, +MPLCONFIGDIR, +comments), `docker/entrypoint.sh` (case passthrough),
`.dockerignore` (secrets/tooling/evidence), `.github/workflows/ci.yml` (docker job +4 steps).

## Remaining issues for the coordinator (outside Docker ownership)

- **R1 (core / dataset): image hashes depend on the platform.** The manifest `images` hash and task `image_sha256`
  values depend on the zlib build, so a dataset generated on macOS cannot be byte-reproduced on Linux (and the reverse).
  Options: (a) derive the image id and hash from decoded pixel bytes (for example sha256 of
  `mode|size|tobytes()`) and keep the PNG-byte hash only as file integrity; or (b) declare the canonical platform to be
  the Docker image and regenerate the published `outputs/benchmark` inside it. Record this in `docs/decisions.md`
  either way. The CI determinism check runs twice on one OS, so it cannot catch this.
- **R2 (evaluation): a missing key prints a full rich traceback.** The `ConfigError` message is correct and the exit code
  is 1, and no run directory is created. `evaluate/cli.py` should catch `ConfigError` and print the one-line message
  (the same applies to the `<fill-in>` model placeholder error).
- **R3 (README):** the README Docker section still says the Docker commands "have not been verified locally" and cites
  `evidence/docker_info.txt`. They have now been verified; point to `evidence/docker/`. The README's volume path
  `-v "$PWD/outputs:/app/outputs"` → `outputs/demo/` is **correct**. Add the `--user "$(id -u):$(id -g)"` hint for
  Linux hosts.
- **R4 (minor):** the host venv runs Python 3.12.1 and the image runs 3.12.8. This has no observed effect on
  scenes or SVGs.
- `.env` lookup reads `./.env` from the current working directory. A user who bind-mounts the whole repo at `/app`
  would expose their host `.env` to the container. The documented usage mounts only `outputs/`, which is safe.
