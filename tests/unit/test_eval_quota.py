"""Free-tier quota handling: Google 429 parsing, session stop on per-day quota, request pacing (no network)."""

from __future__ import annotations

import json

import httpx
import pytest

from visuforge.evaluate.config import ProviderConfig, RunConfig
from visuforge.evaluate.providers import QuotaExhaustedError, RateLimitError, build_provider
from visuforge.evaluate.providers.gemini import is_session_fatal, quota_info
from visuforge.evaluate.runner import evaluate
from visuforge.evaluate.scoring import score_run


def _google_429(quota_id: str, value: str, delay: str = "37s") -> dict:
    return {
        "error": {
            "code": 429,
            "status": "RESOURCE_EXHAUSTED",
            "details": [
                {
                    "@type": "type.googleapis.com/google.rpc.QuotaFailure",
                    "violations": [
                        {
                            "quotaMetric": "generativelanguage.googleapis.com/generate_content_free_tier_requests",
                            "quotaId": quota_id,
                            "quotaValue": value,
                        }
                    ],
                },
                {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": delay},
            ],
        }
    }


OK = {
    "candidates": [{"content": {"parts": [{"text": "FINAL: yes"}]}, "finishReason": "STOP"}],
    "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 2},
    "modelVersion": "m",
}


@pytest.fixture(autouse=True)
def fake_key(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-not-real")


def _cfg():
    return ProviderConfig(kind="gemini", model="model-from-config", max_tokens=64)


def test_quota_info_parses_violations_and_delay():
    info = quota_info(_google_429("GenerateRequestsPerMinutePerProjectPerModel-FreeTier", "5", "12.5s"))
    assert info["retry_delay_s"] == 12.5
    assert info["violations"][0]["quotaValue"] == "5"
    assert is_session_fatal(info)[0] is False
    assert is_session_fatal(
        quota_info(_google_429("GenerateRequestsPerDayPerProjectPerModel-FreeTier", "20"))
    )[0]
    assert is_session_fatal(quota_info(_google_429("GenerateRequestsPerMinutePerProjectPerModel", "0")))[0]
    assert quota_info({"error": "plain"}) == {"violations": [], "retry_delay_s": None}
    assert quota_info("not json") == {"violations": [], "retry_delay_s": None}


def test_per_minute_429_is_retryable_with_body_delay():
    cfg = _cfg()
    t = httpx.MockTransport(lambda r: httpx.Response(429, json=_google_429("PerMinute", "5", "9s")))
    with pytest.raises(RateLimitError) as e:
        build_provider(cfg, transport=t).complete("s", "u", None, cfg)
    assert e.value.retryable and e.value.retry_after == 9.0


def test_per_day_429_is_not_retryable():
    cfg = _cfg()
    t = httpx.MockTransport(
        lambda r: httpx.Response(
            429, json=_google_429("GenerateRequestsPerDayPerProjectPerModel-FreeTier", "20")
        )
    )
    with pytest.raises(QuotaExhaustedError) as e:
        build_provider(cfg, transport=t).complete("s", "u", None, cfg)
    assert not e.value.retryable and e.value.quota_value == "20"


def test_runner_stops_on_daily_quota_and_resumes(small_dataset, tmp_path):
    calls = []

    def exhausted(req):
        calls.append(req)
        if len(calls) <= 2:
            return httpx.Response(200, json=OK)
        return httpx.Response(429, json=_google_429("GenerateRequestsPerDayPerProjectPerModel-FreeTier", "2"))

    run = RunConfig(concurrency=1, max_attempts=4)
    m = evaluate(
        small_dataset, tmp_path / "r", _cfg(), "image", run_cfg=run, limit=5,
        transport=httpx.MockTransport(exhausted), sleep=lambda s: None,
    )  # fmt: skip
    assert len(calls) == 3  # two answers, one quota hit, then no further requests (no retries either)
    stopped = m["sessions"][-1]["stopped"]
    assert stopped["reason"] == "quota_exhausted" and stopped["quota_value"] == "2"
    rows = [json.loads(x) for x in (tmp_path / "r/responses.jsonl").read_text().splitlines()]
    assert len(rows) == 2  # the quota-hit task is not written: it stays missing, not api_error
    scored = score_run(tmp_path / "r", small_dataset)
    assert sum(r["status"] == "missing" for r in scored) == 3

    # quota resets: resume completes the same run without repeating answered tasks
    resumed = []
    m2 = evaluate(
        small_dataset, tmp_path / "r", _cfg(), "image", run_cfg=run, limit=5,
        transport=httpx.MockTransport(lambda r: resumed.append(r) or httpx.Response(200, json=OK)),
        sleep=lambda s: None,
    )  # fmt: skip
    assert len(resumed) == 3 and "stopped" not in m2["sessions"][-1]
    assert m2["run_id"] == m["run_id"]


def test_min_interval_paces_requests(small_dataset, tmp_path):
    sleeps: list[float] = []
    run = RunConfig(concurrency=1, min_interval_s=30.0)
    evaluate(
        small_dataset, tmp_path / "r", _cfg(), "image", run_cfg=run, limit=3,
        transport=httpx.MockTransport(lambda r: httpx.Response(200, json=OK)), sleep=sleeps.append,
    )  # fmt: skip
    assert len(sleeps) == 2 and all(0 < s <= 30.0 for s in sleeps)  # no wait before the first request


def test_server_errors_not_retried_and_circuit_breaker(small_dataset, tmp_path):
    calls = []

    def overloaded(req):
        calls.append(req)
        return httpx.Response(503, json={"error": {"code": 503, "status": "UNAVAILABLE"}})

    run = RunConfig(
        concurrency=1, max_attempts=4, server_error_max_attempts=1, max_consecutive_server_errors=3
    )
    m = evaluate(
        small_dataset, tmp_path / "r", _cfg(), "image", run_cfg=run, limit=6,
        transport=httpx.MockTransport(overloaded), sleep=lambda s: None,
    )  # fmt: skip
    assert len(calls) == 3  # one attempt per task, stop after three overloaded tasks in a row
    s = m["sessions"][-1]
    assert s["stopped"]["reason"] == "provider_overloaded" and "_consec_5xx" not in s
    rows = [json.loads(x) for x in (tmp_path / "r/responses.jsonl").read_text().splitlines()]
    assert [r["status"] for r in rows] == ["api_error"] * 3  # non-terminal: retried on resume
