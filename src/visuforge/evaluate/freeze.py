"""Freeze record (docs/methodology.md section 5 step 2): everything a confirmatory run depends on, hashed.

Written once per model before its first test-split request. Refuses to freeze while any hashed source file has
uncommitted changes, so the recorded git SHA really contains the code that will score the run.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from visuforge.dataset import git_sha
from visuforge.evaluate.config import ProviderConfig
from visuforge.evaluate.prompt import PROMPT_VERSION, prompt_sha256
from visuforge.evaluate.runner import settings_sha
from visuforge.evaluate.subsets import SUBSETS, select_task_ids

SRC = Path(__file__).resolve().parents[1]
HASHED = {
    "evaluate/parse.py": SRC / "evaluate/parse.py",
    "evaluate/scoring.py": SRC / "evaluate/scoring.py",
    "metrics.py": SRC / "metrics.py",
    "evaluate/hypotheses.py": SRC / "evaluate/hypotheses.py",
    "evaluate/prompt.py": SRC / "evaluate/prompt.py",
    "evaluate/subsets.py": SRC / "evaluate/subsets.py",
    "evaluate/runner.py": SRC / "evaluate/runner.py",
}


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def subset_hash(dataset: Path, subset: str, seed: int = 0) -> tuple[int, str]:
    ids = select_task_ids(dataset, subset, seed)
    return len(ids), hashlib.sha256("\n".join(sorted(ids)).encode()).hexdigest()


def dirty_files() -> list[str]:
    out = subprocess.run(
        ["git", "status", "--porcelain", "--", *[str(p) for p in HASHED.values()]],
        capture_output=True,
        text=True,
        cwd=SRC,
    ).stdout
    return [line[3:] for line in out.splitlines() if line.strip()]


def freeze_record(
    dataset: Path,
    provider_name: str,
    cfg: ProviderConfig,
    tier: str,
    plan: list[dict[str, str]],
    data_use: str,
) -> dict[str, Any]:
    dirty = dirty_files()
    if dirty:
        raise RuntimeError(f"commit these before freezing: {dirty}")
    man = json.loads((dataset / "manifest.json").read_text())
    return {
        "frozen_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "provider": provider_name,
        "provider_kind": cfg.kind,
        "model": cfg.model,
        "settings": cfg.public_settings(),
        "settings_sha256": settings_sha(cfg),
        "prompt_version": PROMPT_VERSION,
        "prompt_sha256": prompt_sha256(),
        "git_sha": git_sha(),
        "code_sha256": {k: _sha(p) for k, p in HASHED.items()},
        "dataset": str(dataset),
        "benchmark_hashes": man.get("hashes"),
        "tier": tier,
        "plan": plan,
        "subset_id_hashes": {
            s: dict(zip(("n", "sha256"), subset_hash(dataset, s), strict=True)) for s in SUBSETS
        },
        "data_use": data_use,
    }
