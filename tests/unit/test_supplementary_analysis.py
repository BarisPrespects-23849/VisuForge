"""Supplementary interval methods against published worked examples (methodology 11b.2)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from supplementary_analysis import newcombe_diff_ci, newcombe_paired_ci  # noqa: E402


def test_newcombe_independent_worked_example():
    # Newcombe (1998) independent proportions, 56/70 vs 48/80 -> 0.0524 to 0.3339
    lo, hi = newcombe_diff_ci(56, 70, 48, 80)
    assert (round(lo, 4), round(hi, 4)) == (0.0524, 0.3339)


def test_newcombe_paired_camis_example():
    # PSI CAMIS "Confidence intervals for paired proportions": r,s,t,u = 20,15,6,5 -> 0.002602 to 0.369943
    lo, hi = newcombe_paired_ci(20, 15, 6, 5)
    assert (round(lo, 6), round(hi, 6)) == (0.002602, 0.369943)


def test_newcombe_paired_degenerate_and_symmetry():
    assert newcombe_paired_ci(0, 0, 0, 0) is None
    lo, hi = newcombe_paired_ci(10, 3, 3, 21)
    assert abs(lo + hi) < 1e-12 and lo < 0 < hi  # zero difference, symmetric interval
