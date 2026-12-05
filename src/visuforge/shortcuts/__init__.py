"""Deterministic shortcut baselines (methodology section 11b.3 item 3; EXPLORATORY).

Each baseline is a fixed, idealised reader run on the dataset's private files (scenes, references, SVG). It is a
property of the dataset, not a model result. Agreement between a model and a baseline is behavioural agreement
only and is never evidence of the model's internal strategy.
"""

from visuforge.shortcuts.baselines import BASELINES, run_baselines, shortcut_report

__all__ = ["BASELINES", "run_baselines", "shortcut_report"]
