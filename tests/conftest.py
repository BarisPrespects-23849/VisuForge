from __future__ import annotations

from pathlib import Path

import pytest

from visuforge.dataset import build_dataset

ROOT = Path(__file__).resolve().parents[1]

SMALL_CFG = {
    "dataset": {"name": "test-small", "split": "dev", "master_seed": 7},
    "levels": [
        {"level": 1, "scenes": 2},
        {"level": 2, "scenes": 2},
        {"level": 3, "scenes": 2},
        {"level": 4, "scenes": 1},
    ],
    "tasks": {
        "families": ["count", "flow", "reach_set", "route_gates", "bottleneck", "isolation"],
        "per_scene": 4,
    },
    "counterfactual": {
        "enabled": True,
        "master_seed": 7,
        "levels": [2, 3],
        "sensitivity_pairs": 4,
        "invariance_pairs": 2,
    },
}


@pytest.fixture(scope="session")
def small_dataset(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("ds") / "small"
    build_dataset(SMALL_CFG, out)
    return out
