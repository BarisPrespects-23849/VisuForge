"""Deterministic offline mock provider. Sees only public inputs (prompt text + image bytes + task_id).

Every result it produces is flagged ``mock`` downstream and must never be reported as model performance.
"""

from __future__ import annotations

import hashlib
import re

import numpy as np

from visuforge.evaluate.config import ProviderConfig
from visuforge.evaluate.parse import LABEL_RE
from visuforge.evaluate.providers.base import ProviderResult

_FMT_RE = re.compile(r"^Answer format: (.*)\.$", re.MULTILINE)


def _format_kind(user_text: str) -> str:
    m = _FMT_RE.search(user_text)
    f = (m.group(1) if m else "").lower()
    if f.startswith("yes or no"):
        return "bool"
    if "integer" in f:
        return "int"
    if "in order" in f:
        return "label_seq"
    if "list of labels" in f:
        return "label_set"
    if "label" in f:
        return "label"
    return "unknown"


class MockProvider:
    is_mock = True

    def __init__(self, cfg: ProviderConfig, *, name: str | None = None, transport=None):
        cfg.check_runnable()
        self.cfg = cfg
        self.name = name or "mock"
        self.strategy = cfg.model.removeprefix("mock-")
        self.calls = 0

    def close(self) -> None:
        pass

    def _answer(self, user_text: str, task_id: str | None) -> str:
        kind = _format_kind(user_text)
        if self.strategy == "constant":
            return {"bool": "no", "int": "0", "label": "none", "label_set": "none", "label_seq": "none"}.get(
                kind, "none"
            )
        seed_src = task_id if task_id is not None else user_text
        rng = np.random.default_rng(int.from_bytes(hashlib.sha256(seed_src.encode()).digest()[:8], "big"))
        mentioned = sorted(
            {f"{p.upper()}-{n}" for p, n in LABEL_RE.findall(user_text.split("Answer format:")[0])}
        )
        if kind == "bool":
            return "yes" if rng.random() < 0.5 else "no"
        if kind == "int":
            return str(int(rng.integers(0, 7)))
        if kind == "label":
            return f"XV-{int(rng.integers(100, 1000))}"
        if kind in ("label_set", "label_seq"):
            pool = mentioned + [f"TK-{int(rng.integers(100, 1000))}" for _ in range(2)]
            picks = [x for x in pool if rng.random() < 0.4]
            return ", ".join(picks) if picks else "none"
        return "none"

    def complete(
        self,
        system: str,
        user_text: str,
        image_png: bytes | None,
        settings: ProviderConfig,
        *,
        task_id: str | None = None,
    ) -> ProviderResult:
        self.calls += 1
        ans = self._answer(user_text, task_id)
        text = f"[mock:{self.strategy}] This is a mock response, not a model output.\nFINAL: {ans}"
        return ProviderResult(
            text=text,
            input_tokens=None,
            output_tokens=None,
            model_reported=f"mock-{self.strategy}",
            raw={"mock": True, "strategy": self.strategy},
            finish_reason="mock",
        )
