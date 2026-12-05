"""OpenAI Chat Completions API via raw httpx (no SDK)."""

from __future__ import annotations

from typing import Any

from visuforge.evaluate.config import ProviderConfig
from visuforge.evaluate.providers.base import HTTPProvider, ProviderResult, b64

API_URL = "https://api.openai.com/v1/chat/completions"


class OpenAIProvider(HTTPProvider):
    default_env = "OPENAI_API_KEY"

    def build_request(
        self, system: str, user_text: str, image_png: bytes | None, s: ProviderConfig
    ) -> tuple[str, dict[str, str], dict[str, Any]]:
        # image first, then text: same order as the Anthropic and Gemini adapters (condition parity)
        content: list[dict[str, Any]] = []
        if image_png is not None:
            content.append(
                {"type": "image_url", "image_url": {"url": "data:image/png;base64," + b64(image_png)}}
            )
        content.append({"type": "text", "text": user_text})
        body: dict[str, Any] = {
            "model": s.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": content}],
            s.max_tokens_field: s.max_tokens,
        }
        # some reasoning models reject `temperature`; leave it unset in config to omit it
        if s.temperature is not None:
            body["temperature"] = s.temperature
        body.update(s.extra_body)
        headers = {"authorization": f"Bearer {self._key}", "content-type": "application/json"}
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
        choices = data.get("choices") or [{}]
        msg = choices[0].get("message") or {}
        content = msg.get("content")
        if isinstance(content, list):  # tolerate content-part arrays
            content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
        finish = choices[0].get("finish_reason")
        usage = data.get("usage") or {}
        return ProviderResult(
            text=content or "",
            input_tokens=usage.get("prompt_tokens"),
            output_tokens=usage.get("completion_tokens"),
            model_reported=data.get("model"),
            raw=data,
            finish_reason=finish,
            refused=bool(msg.get("refusal")) or finish == "content_filter",
        )
