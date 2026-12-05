# Engineering reliability audit (Workstream 5), 2026-12-04

Scope: evaluation runner, cache and providers (`src/visuforge/evaluate/**`), the operational scripts
(`scripts/run_plan.sh`, `scripts/hydrogen_resume.sh`, `scripts/cutoff_analysis.sh`, `scripts/cross_platform_check.sh`),
Docker (`Dockerfile`, `docker/entrypoint.sh`, `.dockerignore`), `.gitignore`, and the background job that is due to
start the live Gemini runs at 13:47 IST today.

How it was checked. Mock provider and `httpx.MockTransport` only, in scratch directories (`outputs/_ws5/**`,
pytest `tmp_path`). No real API call was made. The live scripts (`run_plan.sh`, `hydrogen_resume.sh`) were read but
not run. Their pipeline and gate logic were reproduced with toy scripts in a scratch directory instead.
`outputs/runs/test/**`, `outputs/runs/pilot3/**`, `outputs/runs/cache/`, `outputs/analysis/**`,
`evidence/AUDITOR_DO_NOT_OPEN` and `.env` were not opened. Nothing under `src/`, `scripts/`, `configs/` or existing
tests was changed. Proposed fixes are given as diffs below.

New tests: `tests/unit/test_reliability_eval.py`. Results: 12 passed and 4 `xfail(strict=True)` on macOS. Inside the
Docker image: 11 passed, 1 skipped (no git there) and 4 xfail. Each xfail test describes the behaviour the code
should have. It fails today because of a defect listed below (R1 to R4). Once that defect is fixed, the test XPASSes,
which counts as a suite failure, so the marker has to be removed. I checked with `--runxfail` that each of the four
fails for the stated reason: `JSONDecodeError` ×2, 2 requests per task, `api_error` as the last row.

Git HEAD during the audit was `4c85949`. The working tree also held other workstreams' uncommitted edits
(`src/visuforge/report/builder.py`, `report/static/index.html`, `docs/figures/`, `scripts/paper_figures.py`), and the
Docker image was built from that working tree.

## Summary table

| ID | Severity | Finding | Affects today's 13:47 run? |
|---|---|---|---|
| R0 | **High** (operational) | The 13:47 job is not detached and nothing stops the Mac from sleeping | **Yes**: it may start late, stall, or not run |
| R1 | Medium | Nothing stops two processes from running on one run dir: every request duplicated, a session record lost | Only if someone starts a run by hand while the job (or an orphaned process from it) is still running |
| R2 | Medium | Cache and manifest writes are not atomic. A torn cache file makes every later resume crash | Only after a kill mid-write. Cleanup means deleting one file in the shared cache |
| R3 | Low | A torn last line in `responses.jsonl` crashes resume and scoring | Same as R2 (not seen in 6 kill experiments) |
| R4 | Low | The runner's "done" set (any terminal row) and scoring (last row) can disagree, so a unit can stay incomplete forever | Only via R1 |
| R5 | Medium | `docker run --rm visuforge test` fails 2 tests. The tracker's "[x] succeed" is out of date | No |
| R6 | Low/Med | `run_plan.sh` hides the eval's exit code. Failures show up as "incomplete" or as a bare Python traceback | Makes diagnosis harder only |
| R7 | Low | The `hydrogen_resume.sh` freeze gate checks only that files are clean in git, not that §12 holds the record | No (stage 3 is not reachable today) |
| R8 | Low | `run_plan.sh` writes `scored.jsonl`, with correctness, into test run dirs before the cutoff | Yes (files are written, not read). Blinding hygiene |
| R9 | Low | Client timeouts and transport errors are retried up to 4× (each may count against the daily quota). The 5xx rule does not cover them | Possible. Pilot latencies so far are well under the timeout |
| R10 | Low | SIGINT sent to the `uv` pid is ignored. SIGHUP kills `uv` but leaves the Python child running to the end | Yes, if the session ends while a step is running |
| R11 | Info (good) | SIGKILL/SIGTERM/SIGINT: no corrupted rows, and at most `concurrency` repeated requests on resume | — |
| R12 | Low | `cross_platform_check.sh` overwrites the evidence file before it succeeds, and leaves its temp dir behind | No |
| R13 | Low | The cache key has `PROMPT_VERSION` but not `prompt_sha256` or the user text | No (dev/benchmark task ids do not overlap: 0 shared) |
| R14 | Info | `run_manifest.json` keeps only the latest session's `git_sha`. HEAD moved during today's runs | No |
| S | Pass | Secrets: `.env` ignored by git and Docker, no key-shaped string in history, outputs or evidence | — |
| X | Pass | Cross-platform: no macOS-only commands in repo scripts. Scripts run under macOS `/bin/bash` 3.2 | — |
| Q | Pass | Quota/5xx logic matches methodology §11a | — |

Fixing R1–R4 or R9 means editing `evaluate/runner.py` (and `scoring.py` for R3). Both are **frozen, hashed files**
(freeze record §12.1, `code_sha256`). Changing them before the 2026-12-05 cutoff is a protocol deviation that would
have to be recorded in `docs/decisions.md` and methodology. My recommendation is to make only the script-level and
operational fixes (R0, R6, R7, R8, and R1 at script level) before the cutoff, and the runner fixes after it.

---

## R0 (High): the 13:47 background job may not run, or may stall

Evidence (process table at 12:06 IST, read-only):
- The job is `bash …/scratchpad/resume_1347.sh` (pid 2529). Its process group is 2528 (a `zsh -c` wrapper), and its
  parent is the `claude` process (pid 2089). It was not started with `nohup`, `disown`, `setsid` or launchd. When
  the Claude session ends, the job will be killed or orphaned, depending on how the session tears down its
  background shells.
- `pmset -g custom`: `sleep 1` on **AC and battery**. The machine sleeps after 1 minute idle. The only thing holding
  it awake is `caffeinate -i -t 300` (pid 6813), which the `claude` process starts while it is active. If the session
  goes idle, the Mac can sleep. The `while … sleep 30` wait loop then stops counting, and the job starts only after
  the Mac wakes. If the Mac sleeps mid-run, in-flight HTTP requests stall and then time out (see R9: each retry may
  cost quota).
- The waiter computes its start time with `date -j` (BSD only). That is fine on this Mac, but the script is not in
  the repo and cannot be reused on Linux.
- The tracker's fallback says to run the two scripts by hand "if the session ends first". If the session ended with
  SIGHUP while a step was running, the Python eval process can still be alive as an orphan (R10). A manual re-run
  then hits R1.

Proposed fix (operational, no code change). Have the user keep the Mac awake for as long as the waiter lives:

```sh
caffeinate -i -w 2529 &   # prevent idle sleep until pid 2529 (the waiter) exits
```

For future runs, start the job detached and awake:
`nohup caffeinate -i bash job.sh > job.log 2>&1 < /dev/null & disown`, or use a LaunchAgent. Before any manual
re-run, check `pgrep -fl "visuforge eval run"` and make sure nothing is printed.

## R1 (Medium): no run-directory lock

Experiment (`outputs/_ws5/conc`): two processes started 0.5 s apart on the same run dir, 80 tasks, mock provider.

```
planned 80; provider calls 153 by pid {A: 80, B: 73}; tasks requested twice 73
response rows 153 unique tasks 80
manifest sessions recorded 1 (2 processes ran)
```

Both processes compute the same to-do list. The cache does not help: each process checks it before the other has
written. The manifest is rewritten whole by each process, so one session record is lost. With a real provider this
doubles quota use. With a shared cache directory, two runs that overlap have the same race. The test
`test_concurrent_runs_on_same_dir_do_not_duplicate_requests` (xfail) pins it.

Proposed fix (runner; after the cutoff, or as a recorded deviation):

```diff
--- a/src/visuforge/evaluate/runner.py
+++ b/src/visuforge/evaluate/runner.py
@@
+import fcntl
@@ def evaluate(
     run_dir.mkdir(parents=True, exist_ok=True)
+    lock_f = open(run_dir / ".lock", "w")
+    try:
+        fcntl.flock(lock_f, fcntl.LOCK_EX | fcntl.LOCK_NB)  # released by the OS even on SIGKILL
+    except BlockingIOError:
+        lock_f.close()
+        raise RuntimeError(f"run dir {run_dir} is in use by another process") from None
@@
     finally:
         close = getattr(prov, "close", None)
         if provider is None and close:
             close()
+        lock_f.close()
```

Script-level fix usable now, without touching frozen code (macOS has no `flock(1)`, so this uses an atomic `mkdir`):

```diff
--- a/scripts/run_plan.sh
+++ b/scripts/run_plan.sh
@@
 mkdir -p "$ROOT"
+if ! mkdir "$ROOT/.plan.lock" 2>/dev/null; then
+  echo "STOP: another run_plan.sh holds $ROOT/.plan.lock (pid $(cat "$ROOT/.plan.lock/pid" 2>/dev/null)); remove it only if that pid is gone"
+  exit 6
+fi
+echo $$ > "$ROOT/.plan.lock/pid"
+trap 'rm -rf "$ROOT/.plan.lock"' EXIT
```

## R2 (Medium): writes are not atomic; a torn cache file makes every later resume crash

`cpath.write_text(...)` and `man_path.write_text(...)` truncate the file and then write it. A kill between those two
steps leaves an empty or partial file. On resume, `json.loads(cpath.read_text())` raises `JSONDecodeError` inside a
worker thread. `evaluate` then fails on every resume until someone deletes the file by hand. The shared cache in
`outputs/runs/cache` makes this cross-run. The test `test_truncated_cache_file_is_treated_as_miss` (xfail) pins it.
A torn `run_manifest.json` does the same, and also breaks `run_plan.sh`'s `json.load`. The window is tiny
(one small write), and none of my 6 kill experiments hit it.

Proposed fix:

```diff
+def _atomic_write(p: Path, text: str) -> None:
+    tmp = p.with_name(f".{p.name}.{os.getpid()}.tmp")
+    tmp.write_text(text)
+    os.replace(tmp, p)  # atomic on POSIX
@@
-        if cpath.exists():
-            row = json.loads(cpath.read_text())
+        row = None
+        if cpath.exists():
+            try:
+                row = json.loads(cpath.read_text())
+            except (json.JSONDecodeError, UnicodeDecodeError):
+                cpath.unlink(missing_ok=True)  # torn write: treat as a miss
+        if row is not None:
             row.update({"cached": True, "ts": _now()})
@@
-        cpath.write_text(json.dumps(row, sort_keys=True))
+        _atomic_write(cpath, json.dumps(row, sort_keys=True))
@@  (both manifest writes)
-    man_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
+    _atomic_write(man_path, json.dumps(manifest, indent=2, sort_keys=True) + "\n")
```

Recovery today, if it ever happens: the traceback names the cache key. Delete that single cache file and re-run.

## R3 (Low): a torn last line in `responses.jsonl`

`_read_jsonl` (runner) and `latest_responses` (scoring) call `json.loads` on every line. A row cut off by a kill
during the append crashes both of them. `test_torn_last_response_line_is_tolerated` (xfail) pins it. I did not see
it in practice: each row is one `write()` of a few KB in append mode, and in every SIGKILL/SIGTERM/SIGINT experiment
all rows parsed. Proposed fix: skip a final line that does not parse, with a warning, and never skip a line in the
middle of the file. `scoring.py` is frozen, so this fix belongs after the cutoff. Recovery today: remove the torn
final line by hand and log the removal in `docs/tracker.md` under Manual fixes.

## R4 (Low): the runner's "done" set and scoring's "latest row" can disagree

The runner treats a task as done if **any** of its rows is terminal. `scoring.latest_responses` uses the **last**
row. If a terminal row is followed by a non-terminal one, which only R1 (two writers) can produce, the task is never
requested again. Yet it still scores as `api_error`, so `run_plan.sh` reports the step as incomplete on every call.
`test_runner_done_set_agrees_with_scoring_latest_row` (xfail) pins it. Fix: compute `done` from the last row per task,
as scoring does:

```diff
-    done = {r["task_id"] for r in _read_jsonl(resp_path) if r.get("status") in TERMINAL}
+    last = {r["task_id"]: r for r in _read_jsonl(resp_path)}
+    done = {t for t, r in last.items() if r.get("status") in TERMINAL}
```

## R5 (Medium): the documented Docker test command fails 2 tests

```
docker build -t visuforge:ws5 .                                    real 39.5 s   exit 0 (mostly uncached)
docker run --rm --network none --user $(id -u):$(id -g) \
  -v $PWD/outputs/_ws5/docker/out:/app/outputs visuforge:ws5 demo   real 84.3 s   exit 0  (validate ok, 21/21 faults)
docker run --rm --network none visuforge:ws5 test                  real 121.5 s  exit 1  2 failed, 199 passed, 1 skipped
```

Both failures are in `tests/unit/test_score_audit.py`. They read `evidence/human_audit_packet/audit_sheet.csv` and the
key under `evidence/AUDITOR_DO_NOT_OPEN/`, but `.dockerignore` excludes `evidence/` (`FileNotFoundError`). The file was
added in `8010bc9` (2026-12-03 23:17), after the Docker evidence run (`evidence/docker/02_test.log`, all passed). The
tracker item "[x] `docker build`, `docker run --rm visuforge test` and `... demo` succeed" is therefore out of date.
The demo ran with `--network none`, so it is confirmed offline. No `.env` or `.env.*` exists anywhere in the image
(`find /` came back empty). Logs: `outputs/_ws5/docker/{build,run}.log`.

Proposed fix (test file owned by core). Skip when the evidence is absent, and do not put the answer key into the image:

```diff
--- a/tests/unit/test_score_audit.py
+++ b/tests/unit/test_score_audit.py
@@
 KEY = ROOT / "evidence/AUDITOR_DO_NOT_OPEN/human_audit_key.csv"
 SHEET = ROOT / "evidence/human_audit_packet/audit_sheet.csv"
+needs_evidence = pytest.mark.skipif(
+    not SHEET.exists(), reason="evidence/ is excluded from the Docker build context (.dockerignore)"
+)
```

Apply `@needs_evidence` to `test_scorer_kappa_and_adjudication` and `test_packet_holds_no_answers`. Then regenerate
`evidence/docker/02_test.log`.

## R6 (Low/Med): `run_plan.sh` hides the eval's exit code

`uv run visuforge eval run … 2>&1 | tee -a "$dir.log" | tail -3 || true` throws away the eval's status. Toy
reproduction (`scratchpad/ws5_pipe.sh`, same `set -euo pipefail` pattern, eval replaced by a ConfigError exit 2):
- Fresh step dir: the next `python3 -c "json.load(open('$dir/run_manifest.json'))"` raises `FileNotFoundError`. The
  script exits **1** with a traceback, not with the documented `exit 3` and "STOP …" line. The real cause is only in
  `$dir.log`.
- Step dir from an earlier session: `sessions[-1]` is the **previous** session. The script then prints "STOP at step
  i (incomplete); re-run this script later", so a persistent configuration error (missing key, wrong cwd for `.env`)
  looks like a quota stop, and the operator waits a day for nothing.
- `tail -3` shows nothing until the step ends, so live progress can only be seen in `$dir.log`.
- `run_plan.sh` does not `cd` to the repo root (`hydrogen_resume.sh` does). `DS`, the relative
  `cache_dir = "outputs/runs/cache"` and `.env` lookup all resolve against the caller's cwd. The 13:47 job does `cd`
  first, so it is not affected.

Proposed fix:

```diff
 set -euo pipefail
+cd "$(dirname "$0")/.."
@@
-  uv run visuforge eval run --dataset "$DS" --config "$CFG" --provider "$PROVIDER" \
-    --condition "$cond" --subset "$subset" --out "$dir" 2>&1 | tee -a "$dir.log" | tail -3 || true
+  set +e
+  uv run visuforge eval run --dataset "$DS" --config "$CFG" --provider "$PROVIDER" \
+    --condition "$cond" --subset "$subset" --out "$dir" 2>&1 | tee -a "$dir.log" | tail -3
+  rc=${PIPESTATUS[0]}
+  set -e
+  if [ "$rc" -ne 0 ] || [ ! -f "$dir/run_manifest.json" ]; then
+    echo "STOP at step $i: eval exited $rc (not a quota stop); see $dir.log"
+    exit 2
+  fi
```

(The eval CLI exits 0 on a quota stop or a 5xx stop, so `rc != 0` really means a crash or a configuration error.)

## R7 (Low): the `hydrogen_resume.sh` freeze gate

Toy git repo (`mktemp -d`):
- Freeze file untracked → `git status --porcelain` prints `?? evidence/freeze/f.json` → the gate **stops**. Correct.
- Freeze file committed, `docs/methodology.md` **not** edited → empty output → the gate **passes**, even though §12
  does not hold the record.
- Freeze file ignored (e.g. via `.git/info/exclude`) → empty output → the gate **passes** with an uncommitted
  record. Not the case today: `git check-ignore evidence/freeze/x.json` exits 1, not ignored.

Other notes:
- `gate()` runs under `set -e` via `g=$(gate)`. If the pilot run dies before writing a manifest, the script exits 1
  with a traceback instead of a STOP message. It still fails closed.
- `tee -a "$PILOT.log"` needs `outputs/runs/pilot3/` to exist before `tee` opens the file. It exists now, so there is
  no effect today. On a fresh clone the log would be lost.
- `freeze_record` hashes only the seven frozen files. My uncommitted audit files cannot block today's stage-2 freeze.
  The provider adapters (`providers/gemini.py`, `base.py`) are not hashed (their request settings are, through
  `settings_sha256`).

Proposed fix:

```diff
-if [ -n "$(git status --porcelain -- "$FREEZE" docs/methodology.md)" ]; then
+if ! git ls-files --error-unmatch "$FREEZE" >/dev/null 2>&1 \
+   || [ -n "$(git status --porcelain --ignored -- "$FREEZE" docs/methodology.md)" ]; then
   echo "STOP: $FREEZE or docs/methodology.md has uncommitted changes; commit the freeze record first."
   exit 5
 fi
+sha=$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["settings_sha256"])' "$FREEZE")
+grep -q "$sha" docs/methodology.md || { echo "STOP: methodology section 12 does not contain $FREEZE ($sha)"; exit 5; }
@@ stage 1
+  mkdir -p "$(dirname "$PILOT")"
```

## R8 (Low): `run_plan.sh` writes correctness files before the cutoff

The completeness check calls `score_run(...)`. That reads `private/` and **writes `scored.jsonl`, including
`correct` and `reference`**, into every test run dir at every step. Nobody has to open these files, but they sit
next to the rows that the tracker says were looked at for "statuses only". Proposed fix: count statuses without
scoring.

```diff
-from visuforge.evaluate.scoring import score_run
-rows=score_run(Path('$dir'), Path('$DS'))
-print(sum(r['status'] in ('ok','invalid','truncated','refusal') for r in rows), len(rows))
+import json
+from visuforge.evaluate.scoring import latest_responses
+ids=json.load(open('$dir/run_manifest.json'))['task_ids']; last=latest_responses(Path('$dir'))
+print(sum(last.get(t,{}).get('status') in ('ok','invalid','truncated','refusal') for t in ids), len(ids))
```

## R9 (Low): timeouts and transport errors are retried up to 4×

With `configs/eval.gemini.toml` (`max_attempts = 4`, `server_error_max_attempts = 1`): any status ≥ 500, including a
server-side 504, is tried once (verified: `test_gemini_503_and_504_over_http_count_one_call_each`). A client-side
`httpx` timeout or transport error has `status=None`, so it is retried up to 4 times. If the server had already
accepted the request, each retry probably counts against the 20/day or daily quota. Methodology §11a only says
"5xx calls are not retried", so this does not contradict it, but it is a gap in quota protection. Pilot evidence
(`outputs/runs/pilot`, `pilot2`): max latency 52 s, against a timeout of 120/180 s. No timeouts so far. Possible fix
after the cutoff: an analogous `timeout_max_attempts` in `RunConfig` (not part of `settings_sha256`).

## R10 (Low): signal handling through `uv run`

Experiments (`outputs/_ws5/kill`, harness `scratchpad/ws5_sigint.py`, 80 tasks, 0.2 s per call, concurrency 2,
uv 0.5.26):

| Signal → target | Exit | Calls at signal → at exit | Rows | Session recorded |
|---|---|---|---|---|
| SIGINT → python | −2, immediate | 34 → 34 | 34 | no |
| SIGTERM → python | −15, immediate | 36 → 36 | 34 | no |
| SIGTERM → uv (forwarded) | 143, immediate | 34 → 34 | 32 | no |
| **SIGINT → uv pid only** | **0 after 4.6 s** | **36 → 80** | 80 | yes (run finished) |
| **SIGHUP → uv** | uv −1; **Python child orphaned, finished all 80** | 36 → 80 | 80 | yes |
| SIGKILL → python, then resume | — | 17 calls / 16 rows, then 81 calls / 80 rows | 80 unique | resume yes |

Consequences:
- Ctrl-C at a terminal reaches the whole process group and stops the run. Sending SIGINT to the `uv` pid alone, as
  a supervisor would, does nothing.
- If the session hangs up the shell, `uv` dies but the eval keeps making requests in the background. Its pipe to
  `tee` is gone, so the log is lost. Any manual "resume by hand" started meanwhile runs concurrently (R1).
- Killed sessions leave `sessions` unchanged and `finished: null`. `run_plan.sh` then reads the previous session's
  status. That is harmless only because the terminal-row count check comes after it.

Proposed fix: in long-running scripts, call `.venv/bin/visuforge` (or `uv run --no-sync` plus `exec`) so that signals
reach Python directly. In `evaluate`, catch `KeyboardInterrupt`, set `stop`, `shutdown(cancel_futures=True)`, and
record the session as `{"stopped": {"reason": "interrupted"}}`.

## R11 (Info, verified good): kill and resume correctness

- After every kill, all lines of `responses.jsonl` parsed. Resume requested only tasks without a terminal row. Final
  state: 80 rows for 80 planned tasks, all terminal.
- Requests repeated across a kill are at most the tasks that were in flight. With SIGKILL and concurrency 1 there was
  exactly one repeat (81 calls for 80 tasks). This at-least-once window cannot be avoided: the provider answered, but
  neither the cache nor the row was written.
- A kill between the cache write and the row append costs nothing: the cache answers on resume
  (`test_cache_hit_after_lost_response_row_makes_no_call`).
- Cache identity: the key changes with settings, condition and provider name (`test_cache_key_separates_…`). The run
  dir refuses an identity clash (existing test).

## R12 (Low): `cross_platform_check.sh`

The script truncates `evidence/docker/cross_platform_hashes.txt` before it runs anything. Under `set -e`, a failed
`docker build` or `run` leaves a partial evidence file with no `result` line. `WORK=$(mktemp -d)` is never removed.
Proposed fix: write to `"$WORK/out.txt"`, `mv` it to `$OUT` at the end, and add `trap 'rm -rf "$WORK"' EXIT`. Its
content was otherwise reviewed and is fine. The provenance header records git SHA, host and platforms. Current
evidence: macOS arm64 = linux/arm64 = linux/amd64 on all four hashes (git `f2d1407`). I did not re-run it, because
it refuses to run on a dirty tree, and another workstream had uncommitted `src/` changes.

## R13 (Low): cache key contents

`cache_key = sha256(provider|model|PROMPT_VERSION|condition|task_id|image_sha|settings_sha)`. It does not contain
`prompt_sha256` or the question text. An edit to the prompt that did not bump `PROMPT_VERSION` would therefore be
served stale answers from the **shared** cache (the run-dir identity check would catch it only within one dir).
`prompt.py` is frozen and hashed, so the live risk is nil. Dev and benchmark task ids do not overlap (0 of 137 × 498),
so the shared cache cannot mix the splits up. Fix after the cutoff: add `prompt_sha256()` and `sha256(user_text)`
to the key (this invalidates the cache, so do it only between models or studies).

## R14 (Info): provenance per session

`git_sha` in `run_manifest.json` is overwritten at each session start, and sessions do not record it. HEAD moved
during the live runs (`2011930` → `4c85949` while I was auditing). The cutoff script checks settings, prompt and
subset hashes, not code. Suggestion: add `git_sha` to each `sessions[]` entry.

## Secrets (pass)

- `.gitignore`: `.env`, `.env.*` (with `!.env.example`). `git check-ignore -v .env` → `.gitignore:5`. The only
  tracked env file is `.env.example`.
- `.dockerignore`: `.env`, `.env.*`, `**/.env`, `**/.env.*`, `*.pem`, `*.key`, `.git`, `.claude`. The built image
  contains no `.env*` file.
- Key-pattern grep (Google `AIza…`, `sk-ant-`, `sk-or-v1-`, `sk-…`, `Bearer …`, `x-goog-api-key: <literal>`). Only
  counts are reported here and no value was printed:
  - `git log --all -p`: 0 `AIza`-shaped strings. The 3 matches are source code (`headers={"x-goog-api-key": key}` or
    `self._key`), i.e. variable names. The only literal test key is `test-key-not-real`.
  - `outputs/runs/{pilot,pilot2,mockplan,mockrehearsal}`: 0 files. `evidence/` (with `AUDITOR_DO_NOT_OPEN` excluded):
    0 files.
- Code: keys travel only in headers (`x-goog-api-key`, `x-api-key`, `authorization`), never in URLs. Error messages
  name the env var only. `public_settings()` records `api_key_env` (the name), not the key. Test
  `test_api_key_never_written_to_run_dir_or_cache` sets a key-shaped sentinel, drives a 400, a transport error and
  200s, and finds the sentinel in no file under the run dir or the cache.
- Caveat: `_dotenv_lookup` reads `.env` relative to the cwd (see R6).

## Quota and 5xx handling vs. pre-registered protocol (pass)

Methodology §11a says: a per-day or zero-quota 429 stops the session, and its rows stay `missing` and resumable;
5xx calls are not retried; three consecutive 5xx stop the session. Only non-terminal rows are retried on resume (§5
step 3). The tests below verify the implementation against that:
- `configs/eval.gemini.toml` run section: `stop_on_quota_exhausted=true`, `server_error_max_attempts=1`,
  `max_consecutive_server_errors=3`, `concurrency=1` (`test_frozen_gemini_run_config_…`).
- QuotaExhaustedError on call 3 → exactly 3 calls, `stopped.reason=quota_exhausted`, 2 rows (the quota-hit task has
  no row, so it is `missing`), and the resume asks for exactly the remaining 6.
- 503 ×3 → 3 calls, one per task, `provider_overloaded`. 503, 503, ok, 503, 503, ok → no stop (the counter resets).
  Over real HTTP, alternating 503/504 → 3 calls, then stop.
- A per-minute 429 is retried and honours `retry_after` (sleep ≥ 9 s).
- Note: with concurrency > 1, "consecutive" means consecutive in completion order. The Gemini config uses 1.

## Cross-platform (pass, with notes)

- No `date -j`, `sed -i ''`, `stat -f`, `readlink -f`, `mapfile`, `declare -A` or `gdate` in `scripts/`, `docker/`,
  the `Dockerfile` or the docs. All scripts use `#!/usr/bin/env bash`, which resolves to `/bin/bash` 3.2.57 on this
  Mac. No bash-4 features or empty-array expansions under `set -u` were found.
- `date -u +%FT%TZ`, `mktemp -d`, `uname -srm` and `seq` behave the same on GNU and BSD. The scripts need
  `python3` and `uv` on the host.
- The Docker image has no `git`. `git_sha()` and git-based checks degrade there. This is why my test skips its git
  assertion inside the container.

## Artefacts

- `tests/unit/test_reliability_eval.py` (16 tests: 12 pass, 4 strict xfail = R1–R4). Full host suite with it:
  `uv run pytest -q` → 214 passed, 4 xfailed, exit 0 (129 s).
- Docker Desktop was started for this audit. Images `visuforge:ws5` and `visuforge:ws5b` were left in place.
- Scratch evidence, not committed: `outputs/_ws5/kill/` (signal experiments), `outputs/_ws5/conc/` (concurrent runs),
  `outputs/_ws5/docker/{build,run,reliability_tests_in_docker}.log`, `outputs/_ws5/pytest_full.log`.
