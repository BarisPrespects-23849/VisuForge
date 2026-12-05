"""Solver B and the reconstructor must not depend on the generator, the Scene model or Solver A."""

from __future__ import annotations

import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src" / "visuforge"
FORBIDDEN = {
    "networkx",
    "visuforge.scene",
    "visuforge.generate",
    "visuforge.solvers.primary",
    "visuforge.layout",
    "visuforge.tasks",
    "visuforge.render",
}


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text())
    mods: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            mods.add(node.module)
    return mods


def _bad(mods: set[str]) -> set[str]:
    return {m for m in mods if any(m == f or m.startswith(f + ".") for f in FORBIDDEN)}


def test_solver_b_is_independent():
    assert _bad(_imports(SRC / "solvers" / "independent.py")) == set()


def test_reconstructor_is_independent():
    assert _bad(_imports(SRC / "reconstruct.py")) == set()
