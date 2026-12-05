"""Every injected fault must be detected by (at least one of) its expected validators."""

from __future__ import annotations

import pytest

from visuforge.validate.faults import FAULTS, run_fault_matrix


@pytest.fixture(scope="module")
def matrix(small_dataset, tmp_path_factory):
    return run_fault_matrix(small_dataset, tmp_path_factory.mktemp("faults"))


def test_clean_baseline_passes(matrix):
    assert matrix["baseline_clean_ok"]


def test_most_faults_applicable(matrix):
    assert matrix["faults_applied"] >= len(FAULTS) - 2, [r for r in matrix["rows"] if not r["applied"]]


@pytest.mark.parametrize("name", [f.name for f in FAULTS])
def test_fault_detected(matrix, name):
    row = next(r for r in matrix["rows"] if r["fault"] == name)
    if not row["applied"]:
        pytest.skip(f"precondition not met in fixture: {row.get('note')}")
    assert row["detected"], row
