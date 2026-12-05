"""Discover which Gemini models this key can use, and probe real image-input support.

Never prints or stores the API key. The probe sends one tiny synthetic PNG (a filled square) per model and
records whether the model answers, plus latency and token usage. Free-tier eligibility is not exposed by the
API: a model counts as usable at zero cost if it answers on a key without billing. Quota/429 responses are
recorded as such, never as model failures.
"""

from __future__ import annotations

import io
import time
from typing import Any

import httpx
from PIL import Image, ImageDraw

from visuforge.evaluate.providers.base import b64
from visuforge.evaluate.providers.gemini import is_session_fatal, quota_info

BASE = "https://generativelanguage.googleapis.com/v1beta"


def _probe_png() -> bytes:
    img = Image.new("RGB", (96, 96), "white")
    ImageDraw.Draw(img).rectangle([24, 24, 72, 72], fill="black")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def list_models(key: str, client: httpx.Client | None = None) -> list[dict[str, Any]]:
    c = client or httpx.Client(timeout=30)
    out: list[dict[str, Any]] = []
    token = None
    while True:
        params = {"pageSize": 1000, **({"pageToken": token} if token else {})}
        r = c.get(f"{BASE}/models", params=params, headers={"x-goog-api-key": key})
        r.raise_for_status()
        data = r.json()
        for m in data.get("models", []):
            if "generateContent" in m.get("supportedGenerationMethods", []):
                out.append(
                    {
                        "id": m["name"].removeprefix("models/"),
                        "display_name": m.get("displayName"),
                        "input_token_limit": m.get("inputTokenLimit"),
                        "output_token_limit": m.get("outputTokenLimit"),
                        "thinking": m.get("thinking"),
                    }
                )
        token = data.get("nextPageToken")
        if not token:
            return out


def probe_image(key: str, model: str, client: httpx.Client | None = None) -> dict[str, Any]:
    c = client or httpx.Client(timeout=60)
    body = {
        "contents": [
            {
                "role": "user",
                "parts": [
                    {"inline_data": {"mime_type": "image/png", "data": b64(_probe_png())}},
                    {"text": "What shape is drawn in this image? Answer with one word."},
                ],
            }
        ],
        "generationConfig": {"maxOutputTokens": 2048},
    }
    t0 = time.perf_counter()
    try:
        r = c.post(f"{BASE}/models/{model}:generateContent", json=body, headers={"x-goog-api-key": key})
    except httpx.HTTPError as e:
        return {"model": model, "status": "transport_error", "error": type(e).__name__}
    dt = round(time.perf_counter() - t0, 2)
    if r.status_code == 429:
        try:
            body = r.json()
        except ValueError:
            body = {}
        info = quota_info(body)
        err = body.get("error") if isinstance(body, dict) else None
        msg = str(err.get("message", "")) if isinstance(err, dict) else ""
        fatal, qid, qval = is_session_fatal(info)
        return {
            "model": model,
            "status": "quota_exhausted" if fatal else "rate_limited",
            "latency_s": dt,
            "quota": info,
            "message": msg[:600],
            "not_in_free_tier": qval == "0" or "limit: 0" in msg,
        }
    if r.status_code >= 400:
        return {"model": model, "status": f"http_{r.status_code}", "latency_s": dt, "error": r.text[:300]}
    data = r.json()
    text = "".join(
        p.get("text", "")
        for cand in data.get("candidates", [])[:1]
        for p in cand.get("content", {}).get("parts", [])
    )
    usage = data.get("usageMetadata", {})
    return {
        "model": model,
        "status": "ok",
        "latency_s": dt,
        "answer": text.strip()[:80],
        "image_understood": "square" in text.lower() or "rectangle" in text.lower(),
        "prompt_tokens": usage.get("promptTokenCount"),
        "output_tokens": usage.get("candidatesTokenCount"),
        "thinking_tokens": usage.get("thoughtsTokenCount"),
        "model_version": data.get("modelVersion"),
    }
