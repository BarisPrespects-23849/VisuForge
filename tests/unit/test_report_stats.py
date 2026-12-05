"""Unit tests for the report's Wilson interval and answer normalisation."""

from __future__ import annotations

import pytest

from visuforge.report.stats import normalize, proportion, wilson


def test_wilson_known_values():
    lo, hi = wilson(8, 10)
    # reference values for the 95% Wilson score interval of 8/10
    assert lo == pytest.approx(0.4902, abs=1e-4)
    assert hi == pytest.approx(0.9433, abs=1e-4)


def test_wilson_edges():
    assert wilson(0, 0) == (0.0, 1.0)
    lo, hi = wilson(0, 20)
    assert lo == 0.0 and 0 < hi < 0.2
    lo, hi = wilson(20, 20)
    assert hi == 1.0 and 0.8 < lo < 1
    with pytest.raises(ValueError):
        wilson(3, 2)


@pytest.mark.parametrize("k,n", [(1, 3), (5, 7), (50, 100), (999, 1000)])
def test_wilson_contains_point_estimate(k, n):
    lo, hi = wilson(k, n)
    assert lo <= k / n <= hi


def test_proportion_cell():
    c = proportion(3, 4)
    assert c["k"] == 3 and c["n"] == 4 and c["acc"] == 0.75 and c["lo"] < 0.75 < c["hi"]
    assert proportion(0, 0)["acc"] is None


def test_normalize():
    assert normalize("bool", "Yes") is True
    assert normalize("bool", False) is False
    assert normalize("int", "4") == 4
    assert normalize("label_set", "tk-2, TK-1") == ["TK-1", "TK-2"]
    assert normalize("label_set", "none") == []
    assert normalize("label_seq", ["xv-2", "XV-1"]) == ["XV-2", "XV-1"]
    assert normalize("label", " xv-101 ") == "XV-101"
    assert normalize("int", "many") is None


def test_binom_upper_p_section14_threshold():
    from visuforge.report.stats import binom_upper_p

    # methodology section 14: "above chance" needs >= 24/36 (P = 0.033)
    assert binom_upper_p(24, 36) == pytest.approx(0.0326, abs=5e-4)
    assert binom_upper_p(23, 36) > 0.05
    assert binom_upper_p(0, 10) == pytest.approx(1.0)
