"""Model providers (raw httpx, no SDKs) and a deterministic offline mock."""

from __future__ import annotations

import httpx

from visuforge.evaluate.config import ProviderConfig
from visuforge.evaluate.providers.anthropic import AnthropicProvider
from visuforge.evaluate.providers.base import (
    APIError,
    Provider,
    ProviderError,
    ProviderResult,
    ProviderTimeout,
    QuotaExhaustedError,
    RateLimitError,
    RefusalError,
)
from visuforge.evaluate.providers.gemini import GeminiProvider
from visuforge.evaluate.providers.mock import MockProvider
from visuforge.evaluate.providers.openai import OpenAIProvider

_KINDS = {
    "anthropic": AnthropicProvider,
    "openai": OpenAIProvider,
    "gemini": GeminiProvider,
    "mock": MockProvider,
}


def build_provider(
    cfg: ProviderConfig, *, name: str | None = None, transport: httpx.BaseTransport | None = None
) -> Provider:
    cfg.check_runnable()
    return _KINDS[cfg.kind](cfg, name=name, transport=transport)


__all__ = [
    "APIError",
    "AnthropicProvider",
    "GeminiProvider",
    "MockProvider",
    "OpenAIProvider",
    "Provider",
    "ProviderError",
    "ProviderResult",
    "ProviderTimeout",
    "QuotaExhaustedError",
    "RateLimitError",
    "RefusalError",
    "build_provider",
]
