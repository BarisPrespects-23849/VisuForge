"""Runner behaviour over httpx.MockTransport: retries, timeouts, cache/resume, leak-freedom."""

from __future__ import annotations

import json

import httpx
import pytest

from visuforge.evaluate.config import ProviderConfig, RunConfig
from visuforge.evaluate.runner import backoff_delay, estimate, evaluate

OK = {
    "content": [{"type": "text", "text": "thinking\n**FINAL:** yes"}],
    "model": "reported-model",
    "stop_reason": "end_turn",
    "usage": {"input_tokens": 1000, "output_tokens": 10},
}


@pytest.fixture(autouse=True)
def fake_key(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")


def _cfg(**kw):
    return ProviderConfig(kind="anthropic", model="model-from-config", **kw)


def _rows(run_dir):
    return [json.loads(x) for x in (run_dir / "responses.jsonl").read_text().splitlines()]


def test_retry_on_429_then_success(small_dataset, tmp_path):
    calls = []

    def handler(req):
        calls.append(req)
        if len(calls) == 1:
            return httpx.Response(429, headers={"retry-after": "2"}, json={"error": "slow down"})
        return httpx.Response(200, json=OK)

    sleeps: list[float] = []
    run = RunConfig(max_attempts=3, backoff_base_s=0.5, concurrency=1)
    m = evaluate(
        small_dataset,
        tmp_path / "r",
        _cfg(pricing={"input_per_mtok": 1.0, "output_per_mtok": 2.0}),
        "image",
        run_cfg=run,
        limit=1,
        transport=httpx.MockTransport(handler),
        sleep=sleeps.append,
    )
    (row,) = _rows(tmp_path / "r")
    assert len(calls) == 2 and row["attempts"] == 2
    assert len(sleeps) == 1 and sleeps[0] >= 2.0  # honours retry-after
    assert row["model"] == "model-from-config" and row["model_reported"] == "reported-model"
    assert row["cost_usd_est"] == pytest.approx(1000 * 1.0 / 1e6 + 10 * 2.0 / 1e6)
    assert row["mock"] is False and m["mock"] is False
    assert row["status"] in ("ok", "invalid")  # FINAL: yes is valid only for bool tasks


def test_timeout_after_max_attempts(small_dataset, tmp_path):
    n = []

    def handler(req):
        n.append(1)
        raise httpx.ReadTimeout("slow", request=req)

    run = RunConfig(max_attempts=3, concurrency=1)
    evaluate(
        small_dataset,
        tmp_path / "r",
        _cfg(timeout_s=0.01),
        "image",
        run_cfg=run,
        limit=2,
        transport=httpx.MockTransport(handler),
        sleep=lambda s: None,
    )
    rows = _rows(tmp_path / "r")
    assert len(rows) == 2 and len(n) == 6
    assert all(r["status"] == "timeout" and r["attempts"] == 3 for r in rows)


def test_non_retryable_error(small_dataset, tmp_path):
    n = []

    def handler(req):
        n.append(1)
        return httpx.Response(400, json={"error": "bad request"})

    evaluate(
        small_dataset,
        tmp_path / "r",
        _cfg(),
        "image",
        run_cfg=RunConfig(max_attempts=4),
        limit=1,
        transport=httpx.MockTransport(handler),
        sleep=lambda s: None,
    )
    (row,) = _rows(tmp_path / "r")
    assert row["status"] == "api_error" and row["attempts"] == 1 and len(n) == 1


def test_cache_and_resume(small_dataset, tmp_path):
    n = []

    def handler(req):
        n.append(1)
        return httpx.Response(200, json=OK)

    t = httpx.MockTransport(handler)
    run = RunConfig(cache_dir=str(tmp_path / "shared_cache"))
    evaluate(small_dataset, tmp_path / "r", _cfg(), "image", run_cfg=run, limit=5, transport=t)
    assert len(n) == 5
    # resume same run dir: nothing left to do
    m = evaluate(small_dataset, tmp_path / "r", _cfg(), "image", run_cfg=run, limit=5, transport=t)
    assert len(n) == 5 and m["sessions"][-1]["skipped_done"] == 5
    assert len(_rows(tmp_path / "r")) == 5
    # fresh run dir sharing the cache: zero provider calls, rows marked cached
    m2 = evaluate(small_dataset, tmp_path / "r2", _cfg(), "image", run_cfg=run, limit=5, transport=t)
    assert len(n) == 5 and m2["sessions"][-1]["cached"] == 5
    assert all(r["cached"] for r in _rows(tmp_path / "r2"))
    # a different condition is a different cache key
    evaluate(small_dataset, tmp_path / "r3", _cfg(), "text_only", run_cfg=run, limit=5, transport=t)
    assert len(n) == 10


def test_resume_retries_failed_items(small_dataset, tmp_path):
    state = {"fail": True}

    def handler(req):
        return httpx.Response(500, json={}) if state["fail"] else httpx.Response(200, json=OK)

    t = httpx.MockTransport(handler)
    run = RunConfig(max_attempts=1)
    evaluate(small_dataset, tmp_path / "r", _cfg(), "image", run_cfg=run, limit=3, transport=t)
    state["fail"] = False
    evaluate(small_dataset, tmp_path / "r", _cfg(), "image", run_cfg=run, limit=3, transport=t)
    rows = _rows(tmp_path / "r")
    assert [r["status"] for r in rows[:3]] == ["api_error"] * 3
    assert all(r["status"] != "api_error" for r in rows[3:]) and len(rows) == 6


def test_run_dir_identity_clash(small_dataset, tmp_path):
    t = httpx.MockTransport(lambda req: httpx.Response(200, json=OK))
    evaluate(small_dataset, tmp_path / "r", _cfg(), "image", limit=1, transport=t)
    with pytest.raises(ValueError, match="different run"):
        evaluate(small_dataset, tmp_path / "r", _cfg(), "text_only", limit=1, transport=t)


def test_requests_contain_only_public_data(small_dataset, tmp_path):
    bodies = []

    def handler(req):
        bodies.append(req.content.decode())
        return httpx.Response(200, json=OK)

    evaluate(small_dataset, tmp_path / "r", _cfg(), "image", transport=httpx.MockTransport(handler))
    private = [json.loads(x) for x in (small_dataset / "private/tasks.jsonl").read_text().splitlines()]
    scene_ids = {r["scene_id"] for r in private}
    blob = "\n".join(bodies)
    assert not any(s in blob for s in scene_ids)
    for key in ('"reference"', '"traps"', "misread_answers", "solver_b", "image_sha256"):
        assert key not in blob


def test_backoff_is_seeded_and_bounded():
    run = RunConfig(backoff_base_s=1.0, backoff_max_s=5.0, seed=1)
    assert backoff_delay(run, "t", 1) == backoff_delay(run, "t", 1)
    assert 0.5 <= backoff_delay(run, "t", 1) < 1.5
    assert backoff_delay(run, "t", 10) == 5.0


def test_estimate_makes_no_calls(small_dataset):
    cfg = _cfg(image_tokens_estimate=1000, pricing={"input_per_mtok": 1.0, "output_per_mtok": 1.0})
    e = estimate(small_dataset, cfg, "image", limit=4)
    assert e["n_tasks"] == 4 and e["input_tokens_est"] > 4000
    assert e["cost_usd_est_range"][0] <= e["cost_usd_est_range"][1]
    assert estimate(small_dataset, _cfg(), "image")["cost_usd_est_range"] is None
