# Reliability fixes R1–R4 (+ R6–R8, Docker skips, determinism flake), 2026-12-04

Branch `fix/reliability-r1-r4` (local only, not pushed, not merged). Base: `28fe62e` on `main`.
Source audit: `docs/audit/reliability-2026-12-04.md`.

How this was checked. Mock provider only; no API call. The live Gemini run on `main` was not touched: all work
happened in an isolated worktree, and the mock run directories `outputs/runs/mockrehearsal/**` and
`outputs/runs/mockplan/**` were **copied** into a scratch directory before use. `outputs/runs/test/**`,
`outputs/runs/pilot3/**`, `outputs/analysis/**`, `evidence/AUDITOR_DO_NOT_OPEN` and `.env` were not opened.
"Old code" means the frozen files exactly as committed at `28fe62e` (`git archive`; `runner.py` and
`scoring.py` hash to the §12.1 values `6d23daac…` and `a35077a0…`). "New code" means this branch.

## Summary

| ID | Severity | Fix | Frozen file changed | Changes the scored output of a completed run? |
|---|---|---|---|---|
| R1 | Medium | `flock` on `<run_dir>/.lock` per `evaluate()` session; CLI exits 4 with `STOP:` | `runner.py` | **No** (runner only; scoring untouched) |
| R2 | Medium | Atomic cache/manifest writes (`os.replace`); torn cache file = cache miss | `runner.py` | **No** (runner only) |
| R3 | Low | Runner moves a torn final line aside before appending; scoring skips a torn final line | `runner.py`, `scoring.py` | **No** for any file without a torn final line (old code crashed on such a file) |
| R4 | Low | Runner "done" = last row per task is terminal (as scoring) | `runner.py` | **No** (scoring untouched; runner's to-do list identical for single-writer files) |
| R6 | Low/Med | `run_plan.sh`: `PIPESTATUS`, STOP on eval exit ≠ 0, `cd` to repo root | — (script) | No |
| R7 | Low | `hydrogen_resume.sh`: freeze file must be tracked, clean, and its settings hash in methodology | — (script) | No |
| R8 | Low | `run_plan.sh`: count statuses with `latest_responses`, write no `scored.jsonl` | — (script) | No (same counts, verified) |
| Docker | Low | Ship `evidence/shortcut_baselines_benchmark.json` in the image; keep key-dependent tests skipped | — | No |
| Flake | Low (test) | Seed-dependent `RenderError` not handled by `test_generation_is_deterministic` (not load); test requires identical rejection and pins the seed | — | No |

**Frozen-file hashes change.** On this branch:

| File | §12.1 (frozen) | This branch |
|---|---|---|
| `evaluate/runner.py` | `6d23daac1c93a5eb30dda56200e7ed9e97c0d157a03d6390a8d34ad47e925035` | `f22e916fee046fb790dd9c9e6cf1563e3533d71acb208f11995b22f554b814da` |
| `evaluate/scoring.py` | `a35077a0cc72cef73e9faf5d2158d7337662b2cddfd44bc5fd0c20db08fa3908` | `0d97753ff15b7019616d7c9fc124122580f5630e03e6d9e01cf1610ecc4bddb4` |
| `evaluate/{hypotheses,parse,prompt,subsets}.py`, `metrics.py` | — | unchanged |

`prompt_sha256`, `settings_sha256`, `PROMPT_VERSION`, the cache key, and the subset id hashes are unchanged, so
`scripts/cutoff_analysis.sh` (which checks settings, model and prompt hashes, **not** code hashes) would accept
runs scored with the new code without complaint. Merging therefore needs an explicit, recorded decision by the
project lead; the script will not catch it.

## Experimental-impact evidence

Harness: scratch `impact.py` (not committed), run once with `PYTHONPATH=<28fe62e src>` and once with this
branch's `src`, same interpreter, same inputs. It (1) copies each of the 10 mock run dirs (without their old
`scored.jsonl`, `cache/`, `raw/`), runs `score_run` on each and `confirmatory()` on each run set, exactly as
`eval hypotheses` does; (2) scores three synthetic variants of `mockplan/step1_image_tierA_matched`;
(3) resumes every copy with `evaluate()` and a counting mock provider (original settings and run config, fresh
cache dir) and records how many requests it makes.

**1. Real mock runs: scored output byte-identical.**

| Run dir | rows | `scored.jsonl` SHA-256, old code = new code |
|---|---|---|
| mockplan/step1_image_tierA_matched | 74 | `5a96d522…40d2` = |
| mockplan/step2_image_tierA_pairs | 180 | `77cbbee1…09c6` = |
| mockplan/step3_text_only_textB | 100 | `10f5d759…4d96` = |
| mockplan/step4_image_textB | 100 | `e61c9422…99d0` = |
| mockplan/step5_image_levels | 150 | `4543d8ff…16d4` = |
| mockrehearsal/img_levels | 150 | `4fb59d10…1d59` = |
| mockrehearsal/img_textB | 100 | `140e8ae2…856c` = |
| mockrehearsal/img_tierA_matched | 74 | `f79c22de…82c3` = |
| mockrehearsal/img_tierA_pairs | 180 | `53e4e7a8…9bb1` = |
| mockrehearsal/txt_textB | 100 | `0e702333…db04` = |

`cmp` reports all 10 identical. The H1–H4 output (`confirmatory()`) is byte-identical for both run sets
(`32b9fa16…e7b0`, old = new). Sanity check: old-code `scored.jsonl` also equals the `scored.jsonl` already stored
in the mock run dirs (5 of 5 compared), so the harness reproduces the production scoring path.

**2. Synthetic variants.**

| Variant | What it models | Old code | New code |
|---|---|---|---|
| `resume_multirow` | 10 tasks have an `api_error` row *before* their terminal row (what a normal resume after a 503 produces) | 74 rows, 8 correct | **identical file** |
| `r4_terminal_then_nonterminal` | 3 tasks have a terminal row *followed* by an `api_error` row (needs two writers, R1) | 71/74 terminal | **identical file** (scoring was always last-row) |
| `r3_torn_last_line` | intact rows + a torn fragment `{"task_id": "t_x", "sta` without newline | **crash** (`JSONDecodeError`) | scores 74 rows; output equals the untorn run's (`5a96d522…`), fragment ignored with a warning |

**3. Resume behaviour** (requests made when re-running a finished run dir).

| Input | Old code | New code |
|---|---|---|
| each of the 10 real mock runs | 0 requests, `responses.jsonl` unchanged | 0 requests, `responses.jsonl` unchanged |
| `resume_multirow` | 0, unchanged | 0, unchanged |
| `r4_terminal_then_nonterminal` | 0 requests (the 3 tasks stay `api_error` forever) | 3 requests, exactly those 3 tasks, 3 rows appended |
| `r3_torn_last_line` | **crash** | 0 requests; fragment moved to `responses.jsonl.torn`, file truncated to its last newline |

**Verdict.** For a run directory whose `responses.jsonl` has no torn final line and in which no task has a
non-terminal row after a terminal one, both the scored output and the resume to-do list are identical before and
after all four fixes. Every file written by one process at a time has that property: the runner never appends a
row for a task once it has a terminal row, and every row is one `write()` ending in a newline. The only
outcome changes are on inputs where the old code crashed (R2, R3) or kept a task unfinishable (R4, reachable only
through R1).

What cannot be shown here: the live `test/` run dirs were deliberately not read. Before merging, the coordinator
can check the two preconditions on them *without opening answers* (statuses only): every file ends in `\n`, and
no task has a non-terminal row after a terminal one. If both hold, the verdict above applies to them.

## Per defect

### R1 (Medium): no run-directory lock

- **Root cause.** `evaluate()` computes its to-do list from `responses.jsonl` once, at session start, and nothing
  stops a second process from doing the same on the same dir. Both request every task; each rewrites the whole
  manifest, so one session record is lost.
- **Fix** (`bc0d06e`, follow-up `b6b9674`). `run_dir_lock()`: non-blocking `fcntl.flock(LOCK_EX|LOCK_NB)` on
  `<run_dir>/.lock`, taken before the manifest is read and held for the whole session. The original body moved
  unchanged into `_evaluate_locked()`. A held lock raises `RunDirBusyError`; `visuforge eval run` prints
  `STOP: run dir … is in use by another evaluation process` and exits 4. `flock` locks belong to the open file
  description, so a second open in the same process also conflicts (the test uses two threads), and the kernel
  drops the lock when the holder dies, including SIGKILL (the existing SIGKILL-then-resume test still passes).
  The `.lock` file is empty and stays in the dir; nothing reads run-dir listings.
- **Not covered.** Two *different* run dirs sharing one `cache_dir` with the same identity can still both request
  a task at the same moment (at most a duplicate request; with R2 the cache file cannot tear). POSIX only
  (`fcntl`); the project targets macOS/Linux/Docker.
- **Tests.** `test_concurrent_runs_on_same_dir_do_not_duplicate_requests` (strict xfail → pass; now also asserts
  the refusal is `RunDirBusyError`), `test_run_dir_lock_refuses_while_held_and_is_released_after_errors`,
  `test_cli_run_on_locked_dir_stops_with_exit_4`.
- **Impact.** None on scoring. A second concurrent `eval run` now fails fast instead of double-spending quota.

### R2 (Medium): non-atomic cache and manifest writes

- **Root cause.** `Path.write_text` truncates then writes. A kill in between leaves an empty/partial cache file;
  `json.loads(cpath.read_text())` then raises in a worker thread on every later resume, and because the cache is
  shared (`outputs/runs/cache`), across runs.
- **Fix** (`64d7620`). `_atomic_write()`: temp file in the same dir (`.<name>.<pid>.<thread>.tmp`) + `os.replace`
  for cache files and both manifest writes. `_read_cache()` treats a cache file that does not parse (one written
  before the fix) as a miss: the task is re-requested and the new answer atomically replaces the torn file. A torn
  `run_manifest.json` still raises: it holds the run identity and must not be silently recreated. `raw/` files
  (diagnostic only, read by no scoring code) are unchanged.
- **Tests.** `test_truncated_cache_file_is_treated_as_miss` (strict xfail → pass; now also checks the torn file was
  replaced), `test_cache_and_manifest_writes_are_atomic` (a kill before the rename leaves the previous manifest
  and cache files intact; no `.tmp` left on success).
- **Impact.** None on scoring; cache key and cache content format unchanged, so existing cache entries are still hits.

### R3 (Low): torn final line in `responses.jsonl`

- **Root cause.** Both `_read_jsonl` (runner) and `latest_responses` (scoring) `json.loads` every line. A row cut
  short by a kill during its append crashed both. Worse than the audit stated: had the runner simply skipped the
  fragment, its next append would have been glued onto it (the fragment has no newline), corrupting a line in the
  *middle* of the file.
- **Fix** (`740ea99`). Runner: `repair_torn_tail()` runs under the lock before reading. Only a final line *without*
  its trailing newline can be torn (each row is one write ending in `\n`). If it does not parse, it is appended to
  `responses.jsonl.torn` and the file is truncated after the last newline; the session records
  `torn_tail_bytes_removed`. If it parses (only the newline is missing), a newline is added. Scoring:
  `latest_responses` skips such a final line with a `UserWarning`; any unparseable line elsewhere still raises.
- **Tests.** `test_torn_last_response_line_is_tolerated` (strict xfail → pass),
  `test_torn_tail_repaired_before_append_and_kept_aside`, `test_unparseable_middle_line_still_raises`.
- **Impact.** For a file without a torn final line, `latest_responses` returns the same dict (same code path), so
  scoring is byte-identical (evidence above). For a torn file the old code produced no output at all.

### R4 (Low): runner "done" vs scoring "latest row"

- **Root cause.** Runner: done = task has *any* terminal row. Scoring: the *last* row counts. A terminal row
  followed by a non-terminal one (only possible with two writers, i.e. R1) was never re-requested, yet scored as
  `api_error`, so `run_plan.sh` reported the step incomplete forever.
- **Fix** (`fe32fe0`). `done` is computed from the last row per task, the same rule as scoring.
- **Test.** `test_runner_done_set_agrees_with_scoring_latest_row` (strict xfail → pass; also checks that the resume
  redid exactly one task).
- **Impact.** Scoring untouched. The to-do list differs from the old one only for files containing a
  terminal-then-non-terminal sequence (variant `r4_…` above); for every real mock run it is identical (0 requests).

### R6 (Low/Med): `run_plan.sh` hid the eval's exit code — `c5bc478`

`set +e; … | tee | tail -3; rc=${PIPESTATUS[0]}; set -e`. `rc ≠ 0` or no manifest → `STOP at step i: eval exited
rc (not a quota stop); see <log>`, exit 2 (the eval exits 0 on quota/5xx stops). The script now `cd`s to the repo
root; a relative `OUT_ROOT` is first made absolute against the caller's cwd, so existing invocations mean the same
thing. Checked with the mock config from a foreign cwd: 2 steps complete (exit 0); unknown provider → `STOP at
step 1: eval exited 1`, exit 2 (old script: Python traceback or a misleading "incomplete"); locked run dir →
`STOP … eval exited 4`; re-running a complete step → 0 requests, exit 0.

### R7 (Low): freeze gate in `hydrogen_resume.sh` — `c5bc478`

The gate now requires `git ls-files --error-unmatch "$FREEZE"`, an empty `git status --porcelain --ignored` for the
record and `docs/methodology.md`, and the record's `settings_sha256` in `docs/methodology.md`. Stage 1 creates the
pilot log's directory. Checked by running only the gate block: the committed `gemini_light` record → pass;
an untracked record → STOP (exit 5); a committed record whose hash is not in §12 (temporary local commit, then
removed) → STOP (exit 5). Not exercised: an *ignored* record (would need editing the shared `.git/info/exclude`);
it is untracked, so `ls-files --error-unmatch` rejects it.

### R8 (Low): `run_plan.sh` wrote `scored.jsonl` into test run dirs — `c5bc478`

The completeness check now counts last-row statuses over the manifest's `task_ids` with `latest_responses`; it
never reads `private/` and writes nothing. Verified equal to the old `score_run`-based counts on all 10 mock runs
and the two parseable variants (e.g. 74/74, 180/180, and 71/74 for the R4 variant). After a mock plan run no
`scored.jsonl` exists in the step dirs. Note: `scored.jsonl` files already written into `outputs/runs/test/**` by
earlier `run_plan.sh` calls stay there; this fix does not remove them.

## Docker: skipped tests

Image `visuforge:latest` (built 2026-12-04T07:33Z), `docker run --rm --network none visuforge:latest test -rs`:
4 skipped —

| Test | Needs | Recommendation |
|---|---|---|
| `test_score_audit.py::test_scorer_kappa_and_adjudication`, `::test_packet_holds_no_answers` | `evidence/human_audit_packet/audit_sheet.csv` **and** `evidence/AUDITOR_DO_NOT_OPEN/human_audit_key.csv` | **Keep skipping.** Both need the answer key, which must never enter the image. |
| `test_report_build.py:214` (the other one) | `node` | Keep skipping: installing Node.js only for a JS syntax check grows the image; it runs on the host. |
| `test_reliability_eval.py` git assertion (the other one) | `git` and `.git` | Keep skipping: the image intentionally has neither. |

At current HEAD the image skips more, because tests added since need generated artefacts (a fresh build of
`28fe62e`+this branch: 9 skipped, 253 passed before the change below):

| Test | Needs | Recommendation |
|---|---|---|
| `test_report_extras.py:188` | `evidence/shortcut_baselines_benchmark.json` (383 KB, git-tracked, no key) | **Ship it** (done: `.dockerignore` re-includes exactly this file) |
| `test_shortcuts.py` ×3 | `outputs/benchmark` (generated dataset) | Keep skipping; regenerating the benchmark inside `test` would add minutes. Covered on the host. |
| `test_supplementary_11b3.py:132` | `outputs/runs/mockrehearsal` | Keep skipping (mock-run outputs). |

Implemented (`e696911`): `.dockerignore` keeps `evidence` excluded and adds
`!evidence/shortcut_baselines_benchmark.json`. Verified in the rebuilt image: `/app/evidence` holds only that file;
`find /` finds no `*AUDITOR*` path and no `human_audit_key*`. A test now asserts that every `!` re-include is under
`evidence/` and none names `AUDITOR`.
With it, the image at branch HEAD gives **255 passed, 8 skipped, 0 failed**; `test_report_extras.py:188` now runs.


## `test_generation_is_deterministic` intermittent failure

**Cause found: a seed-dependent `RenderError`, not CPU load. Fixed in the test (`fc2d3ca`), with no assertion
removed.**

- *Root cause.* For some `(seed, level)` draws the generator produces a scene the renderer rejects
  (`RenderError: no arrow placement for e17`). The dataset pipeline catches such scenes, logs them and skips them
  (`dataset.py`), and the sibling property test `test_render_valid_and_solvers_agree` catches the error as well.
  `test_generation_is_deterministic` called `render_and_validate` without handling it, so it failed whenever
  Hypothesis happened to draw such a seed. Hypothesis draws fresh random seeds on every run, and the Docker image
  has no `.hypothesis/` database, so a rerun never replays the failing example. That is why the failure looked
  intermittent and was blamed on load.
- *How it was found.* While these fixes were being verified, the failure recurred once in a full Docker run that
  was **not** under load (it started after the host suite had finished): 1 failed, 254 passed. Its details were
  lost, because the output had been cut with `tail` and the container's `.hypothesis/patches/` were deleted with it.
  A rerun of the full suite and 10 looped runs of `tests/property` in Docker all passed. A direct scan of 720 random
  draws in the container (the test's own distribution, checking all three `@given` properties) found exactly one
  bad case: seed `4353020084174877027`, level 4 → `RenderError`. It reproduces deterministically on macOS as well
  (2 of 2 calls of the test body). An earlier host scan of 300 draws had found none. The rate is about 1 in 700
  draws, so a run of 15 examples fails roughly 2% of the time. Scenes, SVGs and PNGs were deterministic in every
  draw (0 differences out of ~1,000).
- *Ruled out.* The Hypothesis deadline: `deadline=None`. `HealthCheck.too_slow` only times data generation (two
  integers) against 30 s. Clocks, pids, temp paths, environment variables and thread pools: none appear on the
  generate → render path (`grep`). Memory: peak RSS was 196 MB on the host and 134 MB in the container, against a
  2 GiB VM. Load: under 16 `yes` processes on 8 cores, the host passed 20 of 20 runs (load average up to 116) and
  Docker passed 10 of 10. The stress processes were bounded by `timeout` and cleaned up.
- *Fix.* When `render_and_validate(a)` raises `RenderError`, the test now requires `render_and_validate(b)` to
  raise the identical error (a rejected scene must be rejected deterministically) and then returns. The seed is
  pinned with `@example(seed=4353020084174877027, level=4)`, so every run checks this case. Every previous
  assertion is still there. This is a change to a core-owned test file. It is not a semantics change.
- *Follow-up (not done).* Whether the renderer should be able to place that arrow at all is a generator/renderer
  question. The rejection rate is already bounded by `test_render_rejection_rate_is_low`.

## Merge recommendation

- **R6, R7, R8, Docker** (scripts, `cli.py`, `.dockerignore`, tests): no frozen file, no effect on any result.
  Merge between live sessions (the scripts are executed by the running job; replacing a bash script while bash
  is reading it can break the running instance). R6 + R8 are worth having before the next `run_plan.sh` call.
- **R1–R4** change frozen `runner.py` and `scoring.py`. The evidence above shows no outcome change for completed
  single-writer runs, but the hashes in §12.1 no longer match, and `cutoff_analysis.sh` does not check code
  hashes. Recommended: **merge after the 2026-12-05 cutoff analysis has been run with the frozen code**, then record
  it in `docs/decisions.md` and as a methodology deviation note ("runner/scoring changed after the cutoff for
  robustness only: R1–R4; scored output byte-identical on all completed runs, checked by …; post-cutoff sessions
  ran with runner `f22e916f…`/scoring `0d97753f…`"). Post-cutoff sessions are already reported separately
  (§11b.1), so they can use the new runner.
- If the fixes are wanted **before** the cutoff (e.g. a torn file actually occurs), the alternative is a recorded
  deviation now: re-freeze (new `code_sha256` for the two files, same settings/prompt/subset hashes) with the
  byte-identity check above repeated on the live run dirs' statuses-only preconditions, committed before the
  analysis. Choosing between these is the project lead's decision; nothing on this branch edits
  `docs/methodology.md`, `docs/decisions.md` or `evidence/freeze/`.
- Recovery without merging, should R2/R3 happen before the cutoff: delete the single torn cache file named in
  the traceback (R2), or move a torn final line of `responses.jsonl` aside by hand and log it in
  `docs/tracker.md` under Manual fixes (R3). That is exactly what the new code would do automatically.

## Test results

- Host (`uv run pytest -q`, final branch HEAD): **260 passed, 2 skipped, 0 failed, 0 xfailed** (129 s). Skips:
  `test_report_figures` (matplotlib not installed in this worktree's venv; `uv sync` without `--extra report`)
  and `test_supplementary_11b3.py:132` (no mock rehearsal run in the worktree). `outputs/benchmark` was a
  symlink to the main checkout's dataset (read-only), so `test_shortcuts` ran. Base `28fe62e`
  (`evidence/pytest.log`): 254 passed, 4 xfailed. `tests/unit/test_reliability_eval.py` went from 16 tests
  (12 pass + 4 strict xfail) to 21 tests, all passing. No `xfail` marker remains, and no assertion was loosened.
- `uv run ruff check src tests` and `ruff format --check`: clean.
- Docker image built from this branch (`visuforge:r1r4`, `--network none`): final HEAD **255 passed, 8 skipped, 0 failed** (143 s). The 8 skips are the 8 rows in the Docker section
above. An earlier run of the same image *before* `fc2d3ca` gave 1 failed (the seed-dependent determinism failure,
see that section); the reruns passed.
