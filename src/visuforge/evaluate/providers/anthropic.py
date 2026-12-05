"""Anthropic Messages API via raw httpx (no SDK)."""

from __future__ import annotations

from typing import Any

from visuforge.evaluate.config import ProviderConfig
from visuforge.evaluate.providers.base import HTTPProvider, ProviderResult, b64

API_URL = "https://api.anthropic.com/v1/messages"
API_VERSION = "2023-06-01"


class AnthropicProvider(HTTPProvider):
    default_env = "ANTHROPIC_API_KEY"

    def build_request(
        self, system: str, user_text: str, image_png: bytes | None, s: ProviderConfig
    ) -> tuple[str, dict[str, str], dict[str, Any]]:
        content: list[dict[str, Any]] = []
        if image_png is not None:
            content.append(
                {
                    "type": "image",
                    "source": {"type": "base64", "media_type": "image/png", "data": b64(image_png)},
                }
            )
        content.append({"type": "text", "text": user_text})
        body: dict[str, Any] = {
            "model": s.model,
            "max_tokens": s.max_tokens,
            "system": system,
            "messages": [{"role": "user", "content": content}],
        }
        if s.temperature is not None:
            body["temperature"] = s.temperature
        body.update(s.extra_body)
        headers = {
            "x-api-key": self._key,
            "anthropic-version": API_VERSION,
            "content-type": "application/json",
        }
        return (s.base_url or API_URL), headers, body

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
        data = self._post(url, headers, body, settings.timeout_s)
        text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
        usage = data.get("usage") or {}
        stop = data.get("stop_reason")
        return ProviderResult(
            text=text,
            input_tokens=usage.get("input_tokens"),
            output_tokens=usage.get("output_tokens"),
            model_reported=data.get("model"),
            raw=data,
            finish_reason=stop,
            refused=stop == "refusal",
        )
