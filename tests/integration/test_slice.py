"""Phase-1 acceptance tests: the vertical slice is deterministic, verified and leak-free."""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image

from visuforge.dataset import build_dataset, load_config
from visuforge.validate.dataset import validate_dataset

ROOT = Path(__file__).resolve().parents[2]


def _build(tmp: Path) -> dict:
    return build_dataset(load_config(ROOT / "configs/slice.toml"), tmp)


def test_slice_deterministic(tmp_path):
    m1 = _build(tmp_path / "a")
    m2 = _build(tmp_path / "b")
    assert m1["hashes"] == m2["hashes"]
    assert (tmp_path / "a/manifest.json").read_text() == (tmp_path / "b/manifest.json").read_text()


def test_slice_validates(tmp_path):
    _build(tmp_path / "s")
    rep = validate_dataset(tmp_path / "s")
    assert rep["summary"]["ok"], rep["issues"]
    assert rep["summary"]["checks_run"]["reference_solver_b"] == 1


def test_public_png_has_no_metadata_and_public_has_no_answers(tmp_path):
    _build(tmp_path / "s")
    pub = [json.loads(x) for x in (tmp_path / "s/public/tasks.jsonl").read_text().splitlines()]
    assert pub and all(set(t) == {"task_id", "image", "question", "answer_format"} for t in pub)
    for t in pub:
        img = Image.open(tmp_path / "s/public" / t["image"])
        assert {k for k in img.info if k != "dpi"} == set()


def test_small_dataset_validates(small_dataset):
    rep = validate_dataset(small_dataset)
    assert rep["summary"]["ok"], rep["issues"][:10]
    manifest = json.loads((small_dataset / "manifest.json").read_text())
    assert manifest["counts"]["tasks_accepted"] >= 20
