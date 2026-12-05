"""Reliability audit (WS5, docs/audit/reliability-2026-12-04.md): resume, cache, quota/5xx, secrets, run-dir locking.

Offline only: mock provider or httpx.MockTransport; no network, no real keys. Tests marked ``xfail(strict=True)``
pin a defect found by the audit: they describe the DESIRED behaviour, fail today, and will turn into an XPASS
(= suite failure, so the marker must then be removed) once the proposed fix lands. They are not weakened tests.
"""

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import textwrap
import threading
import time
from collections import Counter
from pathlib import Path

import httpx
import pytest

from visuforge.evaluate.config import ProviderConfig, RunConfig, load_eval_config
from visuforge.evaluate.providers.base import APIError, QuotaExhaustedError, RateLimitError
from visuforge.evaluate.providers.mock import MockProvider
from visuforge.evaluate.runner import TERMINAL, RunDirBusyError, evaluate, run_dir_lock
from visuforge.evaluate.scoring import latest_responses

ROOT = Path(__file__).resolve().parents[2]
MOCK = ProviderConfig(kind="mock", model="mock-random")


class Counting(MockProvider):
    """Mock that counts calls per task and can inject errors by call number (1-based)."""

    def __init__(self, cfg=MOCK, errors: dict[int, Exception] | None = None, delay: float = 0.0):
        super().__init__(cfg)
        self.errors = errors or {}
        self.delay = delay
        self.per_task: Counter[str] = Counter()
        self._lock = threading.Lock()

    def complete(self, system, user_text, image_png, settings, *, task_id=None):
        with self._lock:
            self.per_task[task_id] += 1
            n = sum(self.per_task.values())
        if self.delay:
            time.sleep(self.delay)
        if n in self.errors:
            raise self.errors[n]
        return super().complete(system, user_text, image_png, settings, task_id=task_id)


def _run(ds, rd, prov, n=None, **run_kw):
    run = RunConfig(**{"concurrency": 1, "max_attempts": 1, **run_kw})
    return evaluate(ds, rd, MOCK, "image", run_cfg=run, provider=prov, limit=n, sleep=lambda s: None)


def _rows(rd: Path) -> list[dict]:
    return [json.loads(x) for x in (rd / "responses.jsonl").read_text().splitlines() if x.strip()]


# ---------------------------------------------------------------- resume / kill


@pytest.mark.skipif(os.name != "posix", reason="POSIX signals")
def test_sigkill_mid_run_then_resume_no_corruption_at_most_one_repeat(small_dataset, tmp_path):
    """Real process killed with SIGKILL mid-run; resume completes with intact JSON rows.

    At most `concurrency` tasks (those in flight at the kill) are requested twice: the provider answered but
    neither the cache file nor the response row was written. That window is inherent (at-least-once).
    """
    rd, calls = tmp_path / "run", tmp_path / "calls.log"
    driver = tmp_path / "driver.py"
    driver.write_text(
        textwrap.dedent(
            f"""
            import os, sys, time
            from pathlib import Path
            from visuforge.evaluate.config import ProviderConfig, RunConfig
            from visuforge.evaluate.providers.mock import MockProvider
            from visuforge.evaluate.runner import evaluate
            class P(MockProvider):
                def complete(self, *a, task_id=None, **k):
                    with open({str(calls)!r}, "a") as f:
                        f.write(task_id + "\\n"); f.flush(); os.fsync(f.fileno())
                    time.sleep(float(sys.argv[1]))
                    return super().complete(*a, task_id=task_id, **k)
            cfg = ProviderConfig(kind="mock", model="mock-random")
            evaluate(Path({str(small_dataset)!r}), Path({str(rd)!r}), cfg, "image",
                     run_cfg=RunConfig(concurrency=1, max_attempts=1), provider=P(cfg))
            """
        )
    )
    p = subprocess.Popen([sys.executable, str(driver), "0.15"])
    deadline = time.time() + 60
    while time.time() < deadline and (not calls.exists() or len(calls.read_text().split()) < 5):
        time.sleep(0.05)
    p.send_signal(signal.SIGKILL)
    p.wait()
    before = _rows(rd)  # every line parses (a line is one small append; no torn rows observed)
    man = json.loads((rd / "run_manifest.json").read_text())
    assert man["finished"] is None and man["sessions"] == []  # a killed session leaves no session record
    n_planned = man["n_tasks"]
    assert 0 < len(before) < n_planned

    subprocess.run([sys.executable, str(driver), "0"], check=True)
    rows = _rows(rd)
    per_task = Counter(calls.read_text().split())
    assert len({r["task_id"] for r in rows}) == n_planned == len(rows)
    assert all(r["status"] in TERMINAL for r in rows)
    assert sum(per_task.values()) - n_planned <= 1  # concurrency 1 -> at most the one in-flight task repeats
    assert set(per_task) == {r["task_id"] for r in rows}


def test_resume_skips_terminal_retries_nonterminal_counts_calls(small_dataset, tmp_path):
    prov = Counting(errors={2: APIError("server error 503", retryable=True, status=503)})
    _run(small_dataset, tmp_path / "r", prov, n=6)
    st = Counter(r["status"] for r in _rows(tmp_path / "r"))
    assert st["api_error"] == 1 and sum(st.values()) == 6
    prov2 = Counting()
    m = _run(small_dataset, tmp_path / "r", prov2, n=6)
    assert sum(prov2.per_task.values()) == 1  # only the non-terminal row is re-requested
    assert m["sessions"][-1]["skipped_done"] == 5
    latest = latest_responses(tmp_path / "r")
    assert all(r["status"] in TERMINAL for r in latest.values()) and len(latest) == 6


def test_cache_hit_after_lost_response_row_makes_no_call(small_dataset, tmp_path):
    """Kill between cache write and responses append: the cache answers on resume (no repeat request)."""
    run = {"cache_dir": str(tmp_path / "cache")}
    _run(small_dataset, tmp_path / "r", Counting(), n=4, **run)
    lines = (tmp_path / "r/responses.jsonl").read_text().splitlines()
    (tmp_path / "r/responses.jsonl").write_text("\n".join(lines[:2]) + "\n")
    prov = Counting()
    m = _run(small_dataset, tmp_path / "r", prov, n=4, **run)
    assert sum(prov.per_task.values()) == 0 and m["sessions"][-1]["cached"] == 2


def test_cache_key_separates_settings_condition_and_provider(small_dataset, tmp_path):
    cache = str(tmp_path / "cache")
    _run(small_dataset, tmp_path / "a", Counting(), n=3, cache_dir=cache)
    p = Counting()
    _run(small_dataset, tmp_path / "b", p, n=3, cache_dir=cache)
    assert sum(p.per_task.values()) == 0  # same identity: served from cache
    other = MOCK.model_copy(update={"max_tokens": 7})  # settings change -> new key
    p2 = Counting(other)
    evaluate(
        small_dataset,
        tmp_path / "c",
        other,
        "image",
        run_cfg=RunConfig(cache_dir=cache),
        provider=p2,
        limit=3,
    )
    assert sum(p2.per_task.values()) == 3
    p3 = Counting()
    evaluate(
        small_dataset,
        tmp_path / "d",
        MOCK,
        "image",
        provider_name="other_name",
        run_cfg=RunConfig(cache_dir=cache),
        provider=p3,
        limit=3,
    )
    assert sum(p3.per_task.values()) == 3


def test_truncated_cache_file_is_treated_as_miss(small_dataset, tmp_path):
    cache = tmp_path / "cache"
    _run(small_dataset, tmp_path / "r", Counting(), n=3, cache_dir=str(cache))
    victim = sorted(cache.glob("*.json"))[0]
    victim.write_text(victim.read_text()[:40])  # torn write (killed mid write_text)
    (tmp_path / "r/responses.jsonl").unlink()
    _run(
        small_dataset, tmp_path / "r", Counting(), n=3, cache_dir=str(cache)
    )  # desired: re-request, no crash
    assert len(_rows(tmp_path / "r")) == 3
    assert json.loads(victim.read_text())["task_id"]  # the re-requested answer replaced the torn file


def test_cache_and_manifest_writes_are_atomic(small_dataset, tmp_path, monkeypatch):
    """A kill between writing the temp file and the rename leaves the previous file intact (never torn)."""
    import visuforge.evaluate.runner as runner_mod

    cache = tmp_path / "cache"
    _run(small_dataset, tmp_path / "r", Counting(), n=2, cache_dir=str(cache))
    man = tmp_path / "r/run_manifest.json"
    before = man.read_text()
    assert not list(tmp_path.rglob("*.tmp"))  # temp files are renamed away on success

    def killed(*a, **k):
        raise KeyboardInterrupt("simulated kill before rename")

    monkeypatch.setattr(runner_mod.os, "replace", killed)
    with pytest.raises(KeyboardInterrupt):
        _run(small_dataset, tmp_path / "r", Counting(), n=2, cache_dir=str(cache))
    assert man.read_text() == before  # old manifest still complete and parseable
    assert all(json.loads(p.read_text()) for p in cache.glob("*.json"))


def test_torn_last_response_line_is_tolerated(small_dataset, tmp_path):
    _run(small_dataset, tmp_path / "r", Counting(), n=3)
    with open(tmp_path / "r/responses.jsonl", "a") as f:
        f.write('{"task_id": "t_x", "sta')  # killed mid-append, no newline
    _run(small_dataset, tmp_path / "r", Counting(), n=3)


def test_torn_tail_repaired_before_append_and_kept_aside(small_dataset, tmp_path):
    rd = tmp_path / "r"
    _run(small_dataset, rd, Counting(), n=3)
    full = (rd / "responses.jsonl").read_text().splitlines()
    torn = full[2][:50]
    (rd / "responses.jsonl").write_text("\n".join(full[:2]) + "\n" + torn)  # 3rd row torn by a kill
    with pytest.warns(UserWarning, match="torn final line"):
        latest = latest_responses(rd)  # scoring reads the intact rows, no crash
    assert len(latest) == 2
    prov = Counting()
    m = _run(small_dataset, rd, prov, n=3)
    s = m["sessions"][-1]
    assert s["skipped_done"] == 2 and s["written"] == 1  # only the torn task is redone (here from the cache)
    assert sum(prov.per_task.values()) + s["cached"] == 1
    assert s["torn_tail_bytes_removed"] == len(torn)
    assert (rd / "responses.jsonl.torn").read_text() == torn + "\n"
    rows = _rows(rd)  # every line parses: the new row was not glued onto the fragment
    assert len(rows) == 3 and all(r["status"] in TERMINAL for r in rows)


def test_unparseable_middle_line_still_raises(tmp_path):
    rd = tmp_path / "r"
    rd.mkdir()
    (rd / "responses.jsonl").write_text('{"task_id": "a", "status": "ok"}\n{"task_\n{"task_id": "b"}\n')
    with pytest.raises(json.JSONDecodeError):
        latest_responses(rd)


def test_concurrent_runs_on_same_dir_do_not_duplicate_requests(small_dataset, tmp_path):
    prov = Counting(delay=0.02)
    errs: list[BaseException] = []

    def go():
        try:
            _run(small_dataset, tmp_path / "r", prov, n=10)
        except Exception as e:  # desired: the second run refuses (run dir locked)
            errs.append(e)

    ts = [threading.Thread(target=go) for _ in range(2)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert max(prov.per_task.values()) == 1
    assert all(isinstance(e, RunDirBusyError) for e in errs), errs  # refused cleanly, nothing else failed


def test_run_dir_lock_refuses_while_held_and_is_released_after_errors(small_dataset, tmp_path):
    rd = tmp_path / "r"
    rd.mkdir()
    with run_dir_lock(rd):
        with pytest.raises(RunDirBusyError):
            _run(small_dataset, rd, Counting(), n=2)
    assert not (rd / "responses.jsonl").exists()  # the refused session wrote nothing
    _run(small_dataset, rd, Counting(), n=2)
    other = MOCK.model_copy(update={"max_tokens": 7})
    with pytest.raises(ValueError, match="different run"):  # identity clash raised inside the lock
        evaluate(small_dataset, rd, other, "image", run_cfg=RunConfig(), provider=Counting(other), limit=2)
    prov = Counting()
    _run(small_dataset, rd, prov, n=2)  # lock was released by the failed session
    assert sum(prov.per_task.values()) == 0


def test_runner_done_set_agrees_with_scoring_latest_row(small_dataset, tmp_path):
    """A terminal row followed by a later non-terminal row (possible only with two writers) is never repaired."""
    _run(small_dataset, tmp_path / "r", Counting(), n=2)
    first = _rows(tmp_path / "r")[0]
    late = {**first, "status": "api_error", "parsed": None, "error": "APIError: server error 503"}
    with open(tmp_path / "r/responses.jsonl", "a") as f:
        f.write(json.dumps(late, sort_keys=True) + "\n")
    m = _run(small_dataset, tmp_path / "r", Counting(), n=2)  # resume: redoes exactly that task
    assert m["sessions"][-1]["skipped_done"] == 1 and m["sessions"][-1]["written"] == 1
    assert latest_responses(tmp_path / "r")[first["task_id"]]["status"] in TERMINAL


def test_cli_run_on_locked_dir_stops_with_exit_4(small_dataset, tmp_path):
    from typer.testing import CliRunner

    from visuforge.evaluate.cli import app

    cfg = tmp_path / "eval.toml"
    cfg.write_text('[providers.mock_random]\nkind = "mock"\nmodel = "mock-random"\n')
    rd = tmp_path / "r"
    rd.mkdir()
    args = ["run", "--dataset", str(small_dataset), "--config", str(cfg), "--out", str(rd)]
    with run_dir_lock(rd):
        res = CliRunner().invoke(app, args)
    assert res.exit_code == 4 and "in use by another evaluation process" in res.output
    assert CliRunner().invoke(app, args).exit_code == 0


# ---------------------------------------------------------------- quota / 5xx (methodology 11a)


def test_frozen_gemini_run_config_matches_preregistered_retry_protocol():
    run = load_eval_config(ROOT / "configs/eval.gemini.toml").run
    assert run.stop_on_quota_exhausted is True
    assert run.server_error_max_attempts == 1  # "5xx calls are not retried"
    assert run.max_consecutive_server_errors == 3  # "three consecutive 5xx stop the session"
    assert run.concurrency == 1


def test_quota_exhausted_stops_session_leaves_rows_missing_and_resumes(small_dataset, tmp_path):
    q = QuotaExhaustedError("quota", quota_id="PerDay", quota_value="20", status=429)
    prov = Counting(errors={3: q})
    m = _run(small_dataset, tmp_path / "r", prov, n=8, max_attempts=4)
    s = m["sessions"][-1]
    assert s["stopped"]["reason"] == "quota_exhausted" and s["provider_calls"] == 3
    assert sum(prov.per_task.values()) == 3  # nothing after the stop, no retry of a per-day 429
    assert len(_rows(tmp_path / "r")) == 2  # the quota-hit task leaves no row (missing, not api_error)
    prov2 = Counting()
    m2 = _run(small_dataset, tmp_path / "r", prov2, n=8, max_attempts=4)
    assert sum(prov2.per_task.values()) == 6 and "stopped" not in m2["sessions"][-1]


def test_5xx_not_retried_and_three_consecutive_stop(small_dataset, tmp_path):
    e503 = APIError("server error 503", retryable=True, status=503)
    prov = Counting(errors={1: e503, 2: e503, 3: e503})
    m = _run(
        small_dataset,
        tmp_path / "r",
        prov,
        n=8,
        max_attempts=4,
        server_error_max_attempts=1,
        max_consecutive_server_errors=3,
    )
    assert sum(prov.per_task.values()) == 3 and max(prov.per_task.values()) == 1
    assert m["sessions"][-1]["stopped"]["reason"] == "provider_overloaded"
    assert [r["status"] for r in _rows(tmp_path / "r")] == ["api_error"] * 3


def test_5xx_counter_resets_on_success(small_dataset, tmp_path):
    e503 = APIError("server error 503", retryable=True, status=503)
    prov = Counting(errors={1: e503, 2: e503, 4: e503, 5: e503})
    m = _run(
        small_dataset,
        tmp_path / "r",
        prov,
        n=6,
        max_attempts=4,
        server_error_max_attempts=1,
        max_consecutive_server_errors=3,
    )
    assert "stopped" not in m["sessions"][-1] and sum(prov.per_task.values()) == 6


def test_per_minute_429_is_retried_with_backoff(small_dataset, tmp_path):
    prov = Counting(errors={1: RateLimitError("rate limited (429)", retry_after=9.0, status=429)})
    sleeps: list[float] = []
    evaluate(
        small_dataset,
        tmp_path / "r",
        MOCK,
        "image",
        run_cfg=RunConfig(concurrency=1, max_attempts=4, server_error_max_attempts=1),
        provider=prov,
        limit=1,
        sleep=sleeps.append,
    )
    (row,) = _rows(tmp_path / "r")
    assert row["status"] == "ok" and row["attempts"] == 2 and sleeps and sleeps[0] >= 9.0


def test_gemini_503_and_504_over_http_count_one_call_each(small_dataset, tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "ws5-sentinel-not-a-key")
    n = []

    def handler(req):
        n.append(1)
        return httpx.Response(
            503 if len(n) % 2 else 504, json={"error": {"code": 503, "message": "overloaded"}}
        )

    cfg = ProviderConfig(kind="gemini", model="model-from-config", max_tokens=64)
    m = evaluate(
        small_dataset,
        tmp_path / "r",
        cfg,
        "image",
        run_cfg=RunConfig(
            concurrency=1, max_attempts=4, server_error_max_attempts=1, max_consecutive_server_errors=3
        ),
        transport=httpx.MockTransport(handler),
        limit=6,
        sleep=lambda s: None,
    )
    assert len(n) == 3 and m["sessions"][-1]["stopped"]["reason"] == "provider_overloaded"


# ---------------------------------------------------------------- secrets


def test_api_key_never_written_to_run_dir_or_cache(small_dataset, tmp_path, monkeypatch):
    sentinel = "TEST-SENTINEL-not-a-real-key-7f3c9a1e5b"
    monkeypatch.setenv("GEMINI_API_KEY", sentinel)
    seen = []
    ok = {
        "candidates": [{"content": {"parts": [{"text": "FINAL: yes"}]}, "finishReason": "STOP"}],
        "usageMetadata": {"promptTokenCount": 1, "candidatesTokenCount": 1},
    }

    def handler(req):
        seen.append(req.headers.get("x-goog-api-key"))
        assert sentinel not in str(req.url)  # key travels in a header, never in the URL
        k = len(seen)
        if k == 1:
            return httpx.Response(400, json={"error": {"message": "API key not valid"}})
        if k == 2:
            raise httpx.ConnectError("boom", request=req)
        return httpx.Response(200, json=ok)

    cfg = ProviderConfig(kind="gemini", model="model-from-config", max_tokens=64)
    evaluate(
        small_dataset,
        tmp_path / "r",
        cfg,
        "image",
        run_cfg=RunConfig(concurrency=1, max_attempts=1, cache_dir=str(tmp_path / "cache")),
        transport=httpx.MockTransport(handler),
        limit=4,
        sleep=lambda s: None,
    )
    assert seen and all(h == sentinel for h in seen)
    for p in [*tmp_path.rglob("*")]:
        if p.is_file():
            assert sentinel not in p.read_text(errors="ignore"), p


def test_env_files_excluded_from_git_and_docker_context():
    gi = (ROOT / ".gitignore").read_text().splitlines()
    di = (ROOT / ".dockerignore").read_text().splitlines()
    assert ".env" in gi and ".env.*" in gi
    assert ".env" in di and "**/.env" in di and "**/.env.*" in di
    assert "evidence" in di  # evidence/ excluded wholesale; only listed non-secret files are re-included
    reincluded = [x for x in di if x.startswith("!")]
    assert all(x.startswith("!evidence/") and "AUDITOR" not in x.upper() for x in reincluded), reincluded
    if shutil.which("git") is None or not (ROOT / ".git").exists():
        pytest.skip("git unavailable (e.g. inside the Docker image, which has neither git nor .git)")
    r = subprocess.run(["git", "check-ignore", "-q", ".env"], cwd=ROOT)
    assert r.returncode == 0
