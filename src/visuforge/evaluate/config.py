"""Evaluation config (TOML). Model names and prices come ONLY from config; nothing is defaulted or invented."""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

PLACEHOLDER = "<fill-in>"


class ConfigError(ValueError):
    pass


class Pricing(BaseModel):
    model_config = ConfigDict(extra="forbid")
    input_per_mtok: float | None = None  # USD per 1M input tokens
    output_per_mtok: float | None = None  # USD per 1M output tokens

    @property
    def complete(self) -> bool:
        return self.input_per_mtok is not None and self.output_per_mtok is not None


class ProviderConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["anthropic", "openai", "gemini", "mock"]
    model: str
    api_key_env: str | None = None
    base_url: str | None = None
    max_tokens: int = 1024
    temperature: float | None = None  # None -> parameter omitted from the request
    timeout_s: float = 120.0
    max_tokens_field: str = "max_completion_tokens"  # openai only
    thinking_budget: int | None = (
        None  # gemini: generationConfig.thinkingConfig.thinkingBudget (None = model default)
    )
    extra_body: dict[str, Any] = Field(default_factory=dict)  # merged into the request body verbatim
    pricing: Pricing | None = None
    image_tokens_estimate: int | None = None  # per image, for `estimate` only
    output_tokens_estimate: list[int] | None = None  # [low, high], for `estimate` only

    @property
    def is_mock(self) -> bool:
        return self.kind == "mock"

    def check_runnable(self) -> None:
        if not self.model or PLACEHOLDER in self.model:
            raise ConfigError(f"provider model is a placeholder ({self.model!r}); fill it in the config")
        if self.is_mock and self.model not in ("mock-random", "mock-constant"):
            raise ConfigError("mock provider model must be 'mock-random' or 'mock-constant'")

    def public_settings(self) -> dict[str, Any]:
        """Settings safe to record in provenance (env var *name* only, never a key)."""
        return self.model_dump(mode="json")


class RunConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    concurrency: int = 2
    max_attempts: int = 4
    backoff_base_s: float = 1.0
    backoff_max_s: float = 60.0
    min_interval_s: float = 0.0  # minimum gap between request starts (free-tier RPM pacing)
    # stop the session on a per-day / zero quota instead of failing each remaining task
    stop_on_quota_exhausted: bool = True
    # Free tier: failed 5xx calls count against the daily request quota, so retrying them burns budget.
    server_error_max_attempts: int | None = None  # attempts for 5xx errors (None = max_attempts)
    max_consecutive_server_errors: int = 0  # stop after this many tasks in a row end in 5xx (0 = off)
    seed: int = 0
    shuffle: bool = False
    cache_dir: str | None = None  # default: <run_dir>/cache


class EvalConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run: RunConfig = Field(default_factory=RunConfig)
    providers: dict[str, ProviderConfig]

    def provider(self, name: str | None) -> tuple[str, ProviderConfig]:
        if name is None:
            if len(self.providers) != 1:
                raise ConfigError(
                    f"several providers configured; pick one with --provider {sorted(self.providers)}"
                )
            name = next(iter(self.providers))
        if name not in self.providers:
            raise ConfigError(f"unknown provider {name!r}; configured: {sorted(self.providers)}")
        return name, self.providers[name]


def load_eval_config(path: Path) -> EvalConfig:
    with open(path, "rb") as f:
        return EvalConfig.model_validate(tomllib.load(f))
