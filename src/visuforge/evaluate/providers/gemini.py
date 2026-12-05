"""Google Gemini generateContent API via raw httpx (no SDK)."""

from __future__ import annotations

from typing import Any

from visuforge.evaluate.config import ProviderConfig
from visuforge.evaluate.providers.base import (
    HTTPProvider,
    ProviderResult,
    QuotaExhaustedError,
    RateLimitError,
    b64,
)

API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
_BLOCK_REASONS = {"SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII", "RECITATION", "IMAGE_SAFETY"}


def quota_info(body: Any) -> dict[str, Any]:
    """Quota violations and retry delay from a Google 429 error body (google.rpc QuotaFailure / RetryInfo)."""
    err = body.get("error") if isinstance(body, dict) else None
    details = (err.get("details") if isinstance(err, dict) else None) or []
    out: dict[str, Any] = {"violations": [], "retry_delay_s": None}
    for d in details:
        if not isinstance(d, dict):
            continue
        t = str(d.get("@type", ""))
        if t.endswith("QuotaFailure"):
            for v in d.get("violations") or []:
                out["violations"].append(
                    {k: v.get(k) for k in ("quotaId", "quotaMetric", "quotaValue") if v.get(k) is not None}
                )
        elif t.endswith("RetryInfo"):
            rd = str(d.get("retryDelay", "")).strip()
            try:
                out["retry_delay_s"] = float(rd.rstrip("s")) if rd else None
            except ValueError:
                pass
    return out


def is_session_fatal(info: dict[str, Any]) -> tuple[bool, str | None, str | None]:
    """A per-day quota, or any quota whose limit is 0 (model not in this tier), will not refill by retrying."""
    for v in info["violations"]:
        qid, val = str(v.get("quotaId", "")), v.get("quotaValue")
        if "PerDay" in qid or str(val) == "0":
            return True, qid or None, None if val is None else str(val)
    return False, None, None


class GeminiProvider(HTTPProvider):
    default_env = "GEMINI_API_KEY"

    def build_request(
        self, system: str, user_text: str, image_png: bytes | None, s: ProviderConfig
    ) -> tuple[str, dict[str, str], dict[str, Any]]:
        parts: list[dict[str, Any]] = []
        if image_png is not None:
            parts.append({"inline_data": {"mime_type": "image/png", "data": b64(image_png)}})
        parts.append({"text": user_text})
        gen: dict[str, Any] = {"maxOutputTokens": s.max_tokens}
        if s.temperature is not None:
            gen["temperature"] = s.temperature
        if s.thinking_budget is not None:
            gen["thinkingConfig"] = {"thinkingBudget": s.thinking_budget}
        # no "tools": no search, grounding or code execution during benchmark inference
        body: dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": gen,
        }
        body.update(s.extra_body)
        url = f"{s.base_url or API_BASE}/{s.model}:generateContent"
        headers = {"x-goog-api-key": self._key, "content-type": "application/json"}
        return url, headers, body

    def complete(
        self,
        system: str,
        user_text: str,
        image_png: bytes | None,
        settings: ProviderConfig,
        *,
        task_id: str | None = None,
    ) -> ProviderResult:
        url, headers, body = self.build_request(system, user_text, image_png, settings)
        try:
            data = self._post(url, headers, body, settings.timeout_s)
        except RateLimitError as e:
            info = quota_info(e.raw)
            fatal, qid, qval = is_session_fatal(info)
            if fatal:
                raise QuotaExhaustedError(
                    f"quota exhausted: {qid} (limit {qval})",
                    quota_id=qid,
                    quota_value=qval,
                    status=429,
                    raw=e.raw,
                ) from e
            if info["retry_delay_s"] is not None and e.retry_after is None:
                e.retry_after = info["retry_delay_s"]
            raise
        cands = data.get("candidates") or []
        cand = cands[0] if cands else {}
        parts = (cand.get("content") or {}).get("parts") or []
        text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        finish = cand.get("finishReason")
        block = (data.get("promptFeedback") or {}).get("blockReason")
        usage = data.get("usageMetadata") or {}
        out = usage.get("candidatesTokenCount")
        if out is not None and usage.get("thoughtsTokenCount") is not None:
            out += usage["thoughtsTokenCount"]  # thinking tokens are billed as output
        return ProviderResult(
            text=text,
            input_tokens=usage.get("promptTokenCount"),
            output_tokens=out,
            model_reported=data.get("modelVersion"),
            raw=data,
            finish_reason=finish or (f"blocked:{block}" if block else None),
            refused=bool(block) or (finish in _BLOCK_REASONS and not text),
        )
