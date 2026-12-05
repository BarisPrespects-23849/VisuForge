"""Request-shape tests for each provider over httpx.MockTransport (no network)."""

from __future__ import annotations

import base64
import json

import httpx
import pytest

from visuforge.evaluate.config import ConfigError, ProviderConfig
from visuforge.evaluate.prompt import SYSTEM, build_messages
from visuforge.evaluate.providers import (
    APIError,
    MockProvider,
    ProviderTimeout,
    RateLimitError,
    build_provider,
)

PNG = b"\x89PNG\r\n\x1a\nfake-image-bytes"
TASK = {
    "task_id": "t_x",
    "image": "images/x.png",
    "question": "Can material flow from TK-101 to TK-202? Answer yes or no.",
    "answer_format": "yes or no",
}
SECRET_MARKERS = ["sc_secret_scene", '"reference"', "traps", "misread", "scene_id", "<svg"]

OK_BODIES = {
    "anthropic": {
        "content": [{"type": "text", "text": "ok\nFINAL: yes"}],
        "model": "m-rep",
        "stop_reason": "end_turn",
        "usage": {"input_tokens": 11, "output_tokens": 3},
    },
    "openai": {
        "model": "m-rep",
        "choices": [{"message": {"role": "assistant", "content": "FINAL: yes"}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 11, "completion_tokens": 3},
    },
    "gemini": {
        "modelVersion": "m-rep",
        "candidates": [{"content": {"parts": [{"text": "FINAL: yes"}]}, "finishReason": "STOP"}],
        "usageMetadata": {"promptTokenCount": 11, "candidatesTokenCount": 3},
    },
}
ENV = {"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY", "gemini": "GEMINI_API_KEY"}


@pytest.fixture(autouse=True)
def fake_keys(monkeypatch):
    for v in ENV.values():
        monkeypatch.setenv(v, "test-key-not-real")


def _capture(kind, status=200, body=None):
    seen: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        return httpx.Response(status, json=body if body is not None else OK_BODIES[kind])

    return seen, httpx.MockTransport(handler)


def _cfg(kind, **kw):
    return ProviderConfig(kind=kind, model="model-from-config", temperature=0.0, max_tokens=64, **kw)


@pytest.mark.parametrize("kind", ["anthropic", "openai", "gemini"])
@pytest.mark.parametrize("condition", ["image", "text_only"])
def test_request_shape(kind, condition):
    seen, transport = _capture(kind)
    cfg = _cfg(kind)
    prov = build_provider(cfg, transport=transport)
    system, user, image = build_messages(TASK, PNG, condition)
    res = prov.complete(system, user, image, cfg, task_id="t_x")
    assert res.text.endswith("FINAL: yes")
    assert (res.input_tokens, res.output_tokens, res.model_reported) == (11, 3, "m-rep")

    (req,) = seen
    raw = req.content.decode()
    body = json.loads(raw)
    b64 = base64.b64encode(PNG).decode()
    if condition == "image":
        assert b64 in raw
    else:
        assert b64 not in raw and "image/png" not in raw
        assert "not available" in raw
    for m in SECRET_MARKERS:
        assert m not in raw
    assert TASK["question"] in raw

    if kind == "anthropic":
        assert str(req.url) == "https://api.anthropic.com/v1/messages"
        assert req.headers["x-api-key"] == "test-key-not-real"
        assert req.headers["anthropic-version"] == "2023-06-01"
        assert body["system"] == SYSTEM and body["model"] == "model-from-config"
        assert body["max_tokens"] == 64 and body["temperature"] == 0.0
        blocks = body["messages"][0]["content"]
        if condition == "image":
            assert blocks[0] == {
                "type": "image",
                "source": {"type": "base64", "media_type": "image/png", "data": b64},
            }
        assert blocks[-1]["type"] == "text" and blocks[-1]["text"] == user
    elif kind == "openai":
        assert str(req.url) == "https://api.openai.com/v1/chat/completions"
        assert req.headers["authorization"] == "Bearer test-key-not-real"
        assert body["messages"][0] == {"role": "system", "content": SYSTEM}
        parts = body["messages"][1]["content"]
        # image first, then text: same order as the Anthropic and Gemini adapters
        assert parts[-1] == {"type": "text", "text": user}
        if condition == "image":
            assert parts[0]["image_url"]["url"] == "data:image/png;base64," + b64
        assert body["max_completion_tokens"] == 64
    else:
        assert str(req.url) == (
            "https://generativelanguage.googleapis.com/v1beta/models/model-from-config:generateContent"
        )
        assert req.headers["x-goog-api-key"] == "test-key-not-real"
        assert "key=" not in str(req.url)
        assert body["systemInstruction"]["parts"][0]["text"] == SYSTEM
        parts = body["contents"][0]["parts"]
        if condition == "image":
            assert parts[0] == {"inline_data": {"mime_type": "image/png", "data": b64}}
        assert parts[-1] == {"text": user}
        assert body["generationConfig"] == {"maxOutputTokens": 64, "temperature": 0.0}


def test_openai_temperature_omittable():
    seen, transport = _capture("openai")
    cfg = ProviderConfig(kind="openai", model="m", temperature=None, max_tokens_field="max_tokens")
    build_provider(cfg, transport=transport).complete("s", "u", None, cfg)
    body = json.loads(seen[0].content)
    assert "temperature" not in body and body["max_tokens"] == 1024


@pytest.mark.parametrize(
    "status,exc",
    [(429, RateLimitError), (500, APIError), (529, APIError), (400, APIError), (504, ProviderTimeout)],
)
def test_error_mapping(status, exc):
    _, transport = _capture("anthropic", status=status, body={"error": {"type": "x"}})
    cfg = _cfg("anthropic")
    with pytest.raises(exc) as ei:
        build_provider(cfg, transport=transport).complete("s", "u", None, cfg)
    assert ei.value.retryable == (status != 400)


def test_transport_timeout_maps():
    def handler(req):
        raise httpx.ReadTimeout("slow", request=req)

    cfg = _cfg("gemini")
    with pytest.raises(ProviderTimeout):
        build_provider(cfg, transport=httpx.MockTransport(handler)).complete("s", "u", None, cfg)


def test_refusal_signals():
    _, t = _capture("anthropic", body={**OK_BODIES["anthropic"], "stop_reason": "refusal", "content": []})
    cfg = _cfg("anthropic")
    assert build_provider(cfg, transport=t).complete("s", "u", None, cfg).refused
    body = {"choices": [{"message": {"content": None, "refusal": "no"}, "finish_reason": "stop"}]}
    _, t = _capture("openai", body=body)
    cfg = _cfg("openai")
    assert build_provider(cfg, transport=t).complete("s", "u", None, cfg).refused
    _, t = _capture("gemini", body={"promptFeedback": {"blockReason": "SAFETY"}})
    cfg = _cfg("gemini")
    assert build_provider(cfg, transport=t).complete("s", "u", None, cfg).refused


def test_missing_key_and_placeholder(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY")
    with pytest.raises(ConfigError):
        build_provider(_cfg("openai"))
    with pytest.raises(ConfigError):
        build_provider(ProviderConfig(kind="gemini", model="<fill-in>"))


def test_mock_is_deterministic_and_public_only():
    cfg = ProviderConfig(kind="mock", model="mock-random")
    p = MockProvider(cfg)
    system, user, image = build_messages(TASK, PNG, "image")
    a = p.complete(system, user, image, cfg, task_id="t_x").text
    b = MockProvider(cfg).complete(system, user, image, cfg, task_id="t_x").text
    assert a == b and "FINAL:" in a and "mock" in a
    c = MockProvider(ProviderConfig(kind="mock", model="mock-constant")).complete(system, user, image, cfg)
    assert c.text.endswith("FINAL: no")
