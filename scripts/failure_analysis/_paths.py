"""Shared paths: repository root (two levels up) and the gitignored work dir for intermediate files."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT / "outputs" / "failure_analysis_work"
HERE = Path(__file__).resolve().parent
