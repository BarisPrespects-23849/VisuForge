"""Provider protocol, result type and typed errors."""

from __future__ import annotations

import base64
import os
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx

from visuforge.evaluate.config import ConfigError, ProviderConfig


class ProviderError(Exception):
    retryable: bool = False

    def __init__(self, message: str, *, status: int | None = None, raw: Any = None):
        super().__init__(message)
        self.status = status
        self.raw = raw


class RateLimitError(ProviderError):
    retryable = True

    def __init__(self, message: str, *, retry_after: float | None = None, **kw: Any):
        super().__init__(message, **kw)
        self.retry_after = retry_after


class QuotaExhaustedError(ProviderError):
    """A quota that will not refill within this session (per-day limit, or a limit of 0 for this model).

    Not retryable: the runner stops scheduling further requests instead of burning retries on every task.
    """

    def __init__(
        self, message: str, *, quota_id: str | None = None, quota_value: str | None = None, **kw: Any
    ):
        super().__init__(message, **kw)
        self.quota_id = quota_id
        self.quota_value = quota_value


class ProviderTimeout(ProviderError):
    retryable = True


class APIError(ProviderError):
    def __init__(self, message: str, *, retryable: bool = False, **kw: Any):
        super().__init__(message, **kw)
        self.retryable = retryable


class RefusalError(ProviderError):
    """The provider blocked the request/response (safety filter) without returning an answer."""


@dataclass
class ProviderResult:
    text: str
    input_tokens: int | None
    output_tokens: int | None
    model_reported: str | None
    raw: dict[str, Any] = field(default_factory=dict)
    finish_reason: str | None = None
    refused: bool = False  # provider-signalled refusal (stop_reason/finish_reason/refusal field)


class Provider(Protocol):
    name: str
    cfg: ProviderConfig
    is_mock: bool

    def complete(
        self,
        system: str,
        user_text: str,
        image_png: bytes | None,
        settings: ProviderConfig,
        *,
        task_id: str | None = None,
    ) -> ProviderResult: ...


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _dotenv_lookup(name: str, path: str = ".env") -> str | None:
    """Read NAME from a local, gitignored .env file (KEY=VALUE lines). The value is never logged."""
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                if k.strip() == name:
                    return v.strip().strip('"').strip("'") or None
    except OSError:
        return None
    return None


def api_key(cfg: ProviderConfig, default_env: str) -> str:
    """Environment variable first, then the local .env file. Error messages name the variable, never the value."""
    env = cfg.api_key_env or default_env
    key = os.environ.get(env) or _dotenv_lookup(env, os.environ.get("VISUFORGE_DOTENV", ".env"))
    if not key:
        raise ConfigError(f"{env} is not set (environment or .env)")
    return key


def _retry_after(resp: httpx.Response) -> float | None:
    v = resp.headers.get("retry-after")
    try:
        return float(v) if v is not None else None
    except ValueError:
        return None


class HTTPProvider:
    """Shared raw-httpx plumbing: POST JSON, map transport/status errors to typed errors."""

    is_mock = False
    default_env = ""

    def __init__(
        self, cfg: ProviderConfig, *, name: str | None = None, transport: httpx.BaseTransport | None = None
    ):
        self.cfg = cfg
        self.name = name or cfg.kind
        self._key = api_key(cfg, self.default_env)
        self._client = httpx.Client(transport=transport, timeout=httpx.Timeout(cfg.timeout_s))

    def close(self) -> None:
        self._client.close()

    def _post(
        self, url: str, headers: dict[str, str], body: dict[str, Any], timeout_s: float
    ) -> dict[str, Any]:
        try:
            resp = self._client.post(url, headers=headers, json=body, timeout=httpx.Timeout(timeout_s))
        except httpx.TimeoutException as e:
            raise ProviderTimeout(f"timeout after {timeout_s}s: {type(e).__name__}") from e
        except httpx.TransportError as e:
            raise APIError(f"transport error: {type(e).__name__}: {e}", retryable=True) from e
        try:
            data = resp.json()
        except ValueError:
            data = {"_non_json_body": resp.text[:2000]}
        if resp.status_code == 429:
            raise RateLimitError("rate limited (429)", retry_after=_retry_after(resp), status=429, raw=data)
        if resp.status_code in (408, 504):
            raise ProviderTimeout(f"server timeout ({resp.status_code})", status=resp.status_code, raw=data)
        if resp.status_code >= 500:
            raise APIError(
                f"server error {resp.status_code}", retryable=True, status=resp.status_code, raw=data
            )
        if resp.status_code >= 400:
            raise APIError(
                f"client error {resp.status_code}: {str(data)[:300]}", status=resp.status_code, raw=data
            )
        if not isinstance(data, dict):
            raise APIError("unexpected non-object JSON response", raw={"body": data})
        return data
