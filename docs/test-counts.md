# Test counts per environment (single source of truth)

Other documents point here instead of repeating test counts. **Current (2026-12-05):** host **293 passed, 0 skipped, 0 xfailed** at `9b5fcb0`; Docker **274 passed, 19
skipped, 0 xfailed** at `ae4da15`; snapshot row below. The earlier rows were measured on 2026-12-04 at git
`26e92c4` (macOS arm64, Apple M1, Python 3.12.1, Docker engine 29.6.1). Older counts quoted in dated logs
(`docs/tracker.md`, `docs/methodology.md`, `docs/submission-checklist.md` §4, `docs/publication.md`,
`evidence/pytest.log`) are historical and correct for their own commits.

The suite has 265 test outcomes in every environment; only how many pass or skip changes.

| Environment | Command | Result | Wall time |
|---|---|---|---|
| Host, full checkout with `outputs/` generated (benchmark, dev, mock rehearsal run present) | `uv run pytest -q` | **261 passed, 4 xfailed**, exit 0 | 5 min 12 s |
| Fresh clone, judge path (`git clone`, `uv sync --extra report`) | `uv run pytest -q` | **257 passed, 4 skipped, 4 xfailed**, exit 0 | 5 min 15 s |
| Fresh clone, plain `uv sync` (no `report` extra, so no matplotlib) | `uv run pytest -q` | **255 passed, 5 skipped, 4 xfailed**, exit 0 | 5 min 2 s |
| Docker image built from that fresh clone | `docker build -t visuforge:docs . && docker run --rm --network none visuforge:docs test` | **252 passed, 9 skipped, 4 xfailed**, exit 0 | 8 min 31 s |
| Docker image at `b93aa2b` (after `.dockerignore` ships the baselines evidence, `b49d020`) | `docker build -t visuforge . && docker run --rm --network none visuforge test` | **253 passed, 8 skipped, 4 xfailed**, exit 0 | 2 min 34 s |
| Host at `8220634` (+ audit packet v2 tests, + raster-check tests) | `uv run pytest -q` | **279 passed, 4 xfailed**, exit 0 | 2 min 31 s |
| Docker image at `8220634` | `docker run --rm --network none visuforge test` | **265 passed, 14 skipped, 4 xfailed**, exit 0 (6 more skips: 5 audit tests need keys or packets, 1 raster test needs `outputs/benchmark`) | 3 min 8 s |
| Public snapshot of `8220634` (no audit keys) | `uv sync --extra report --extra raster && uv run pytest -q` | **271 passed, 8 skipped, 4 xfailed** | 2 min 26 s |
| Host at `9b5fcb0` (2026-12-05: R1–R4 merged, so the 4 former xfails now pass; + findings/report tests) | `uv run pytest -q -p no:cacheprovider` | **293 passed**, exit 0 (`evidence/pytest.log`) | 2 min 37 s |
| Public snapshot of `e38fc46` (2026-12-05; clone in a scratch dir, no audit keys, no `outputs/`) | `uv sync --extra report --extra raster && uv run pytest -q` | **285 passed, 8 skipped** | 2 min 31 s |
| Docker image from `git archive` of `ae4da15` (2026-12-05) | `docker run --rm --network none visuforge:final test` | **274 passed, 19 skipped**, exit 0 (`evidence/docker/09_final_2026-12-05.log`); skips: 5 findings tests (image has no `evidence/analysis`), 7 audit-key tests, 4 need `outputs/benchmark`, 1 mock rehearsal, 1 `git`, 1 `node` | 3 min 16 s |

Wall times were taken with all four runs (and a live evaluation) sharing one machine, so they are slower than
on an idle machine (an earlier idle host run took about 2 min, `evidence/pytest.log`).

## Why tests skip

Every skip is environmental: the test needs a file or tool that the environment does not have.

| Skipped test(s) | Needs | Host | Fresh clone (`--extra report`) | Fresh clone (plain) | Docker |
|---|---|---|---|---|---|
| `tests/unit/test_shortcuts.py` (3 tests) | `outputs/benchmark` (gitignored; build with `uv run visuforge generate --config configs/benchmark.toml --out outputs/benchmark --force`) | run | skip | skip | skip |
| `tests/unit/test_supplementary_11b3.py::test_exploratory_section_on_mock_run` | a mock-provider rehearsal run under `outputs/runs/mockrehearsal` (gitignored; exists only in the author's checkout) | run | skip | skip | skip |
| `tests/integration/test_report_figures.py` (module) | matplotlib (`report` extra) | run | run | skip | run |
| `tests/unit/test_score_audit.py` (9 tests since `45cea48`; 2 before) | the human-audit packets and answer keys under `evidence/` (`.dockerignore` excludes most of `evidence/`) | run | run | run | 7 skip (public snapshot without keys: 3 skip) |
| `tests/integration/test_report_extras.py::test_baselines_section_matches_evidence` | `evidence/shortcut_baselines_benchmark.json` | run | run | run | run since `b49d020` (skip before) |
| `tests/unit/test_reliability_eval.py` (git-based test, line 378) | `git` and a `.git` directory (the image has neither) | run | run | run | skip |
| `tests/integration/test_report_build.py` (JS syntax test, line 214) | `node` (not in the image) | run | run | run | skip |

In a fresh clone, generating the benchmark makes the 3 shortcut tests run; the mock-rehearsal test still skips.

## Why 4 tests xfailed (until 2026-12-05)

**Resolved:** R1–R4 were merged on 2026-12-05 under ADR-011, after the collected runs scored identically under
the frozen and fixed code. The four tests below now pass, and their `xfail` markers were removed on the fix branch. History:
the 4 xfails were strict (`xfail(strict=True)`) and pin known, deferred defects in frozen evaluation code
(`docs/audit/reliability-2026-12-04.md`, `docs/limitations.md` "Evaluation infrastructure"). They are expected to
fail; if one starts passing, the suite fails, so a silent fix cannot go unnoticed.

| Test (`tests/unit/test_reliability_eval.py`) | Defect |
|---|---|
| `test_concurrent_runs_on_same_dir_do_not_duplicate_requests` | R1: no run-directory lock; two processes on one run dir duplicate every request |
| `test_truncated_cache_file_is_treated_as_miss` | R2: a truncated or empty cache file crashes every resume |
| `test_torn_last_response_line_is_tolerated` | R3: a torn last line in `responses.jsonl` crashes resume and scoring |
| `test_runner_done_set_agrees_with_scoring_latest_row` | R4: the runner's "done" set and scoring's last row can disagree (reachable only via R1) |

## Re-measuring

```bash
uv run pytest -q -rsx                                   # -rsx prints every skip and xfail with its reason
docker build -t visuforge . && docker run --rm --network none visuforge test -rsx
```

Update this file, and only this file, when the counts change.
