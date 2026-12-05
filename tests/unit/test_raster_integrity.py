"""Raster integrity (audit M3): the PNG is checked against an independent resvg render of the published SVG."""

from __future__ import annotations

import ast
import json
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from typer.testing import CliRunner

from visuforge.validate import raster_integrity as ri

SRC = Path(__file__).resolve().parents[2] / "src" / "visuforge"
ROOT = Path(__file__).resolve().parents[2]
HAS_RESVG = ri.renderer_version() is not None
needs_resvg = pytest.mark.skipif(not HAS_RESVG, reason="optional extra 'raster' (resvg-py) not installed")


# ------------------------------------------------------------------------------------- independence
def test_checker_does_not_import_the_renderer_or_scene():
    """The check must derive its expectation from the SVG file, not from the code that drew the PNG."""
    tree = ast.parse((SRC / "validate" / "raster_integrity.py").read_text())
    mods: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            mods.add(node.module)
    forbidden = (
        "networkx",
        "visuforge.render",
        "visuforge.scene",
        "visuforge.generate",
        "visuforge.layout",
        "visuforge.tasks",
        "visuforge.solvers",
        "visuforge.dataset",
    )
    assert {m for m in mods if m.startswith(forbidden)} == set()


# ------------------------------------------------------------------------------------- mask compare
def _canvas() -> np.ndarray:
    a = np.ones((60, 80), dtype=np.float32)
    a[30:33, 5:75] = 0.07  # a 3 px "pipe"
    return a


def test_compare_identical_and_one_pixel_shift_are_clean():
    a = _canvas()
    assert ri.compare(a, a)["issues"] == []
    assert ri.compare(a, np.roll(a, 1, axis=0))["issues"] == []  # within the 1 px tolerance


def test_compare_flags_missing_and_extra_ink():
    a = _canvas()
    gap = a.copy()
    gap[29:34, 30:40] = 1.0  # 10 px of pipe not drawn
    res = ri.compare(a, gap)
    assert any("absent from PNG" in m for m in res["issues"]) and res["max_missing"] >= ri.MIN_COMPONENT
    blob = a.copy()
    blob[5:8, 5:8] = 0.0  # 9 px of foreign ink
    res = ri.compare(a, blob)
    assert any("absent from SVG" in m for m in res["issues"]) and res["max_extra"] == 9


def test_compare_ignores_isolated_pixels_and_reports_size_mismatch():
    a = _canvas()
    speck = a.copy()
    speck[10, 10] = 0.0
    assert ri.compare(a, speck)["issues"] == []
    assert ri.compare(a, a[:50])["issues"]


def test_components_are_8_connected_and_sorted():
    m = np.zeros((10, 10), bool)
    m[1, 1] = m[2, 2] = m[3, 3] = True  # diagonal chain: one component
    m[8, 8] = True
    comps = ri._components(m)
    assert [c[0] for c in comps] == [3, 1]
    assert comps[0][1] == (1, 1, 3, 3)


def test_label_alternatives_cover_one_digit_changes_and_scene_labels():
    alts = ri._alternatives("TK-164", ["TK-164", "TK-676", "XV-12", "P-123"])
    assert "TK-164" not in alts
    assert {"TK-165", "TK-064", "TK-184", "TK-676"} <= set(alts)
    assert "XV-12" not in alts and "P-123" not in alts and len(alts) == 27 + 1  # same length only


# ------------------------------------------------------------------------------------- missing renderer
def test_missing_renderer_skips_cleanly(monkeypatch, small_dataset):
    monkeypatch.setitem(sys.modules, "resvg_py", None)  # import resvg_py -> ImportError
    monkeypatch.setattr(ri, "renderer_version", lambda: None)
    with pytest.raises(ri.RendererUnavailable, match="uv sync --extra raster"):
        ri.check_dataset(small_dataset)
    from visuforge.cli import app

    res = CliRunner().invoke(app, ["raster-check", str(small_dataset)])
    assert res.exit_code == 3
    assert "SKIPPED" in res.output and "resvg-py" in res.output


# ------------------------------------------------------------------------------------- on real renders
@needs_resvg
def test_clean_dataset_has_no_issues(small_dataset, tmp_path):
    rep = ri.check_dataset(small_dataset)
    s = rep["summary"]
    assert s["ok"] and s["n_issues"] == 0, rep["issues"][:5]
    assert s["images_checked"] == len(list((small_dataset / "public/images").glob("*.png")))
    assert s["labels_checked"] > 0
    # margins: clean renders stay well inside the thresholds
    assert s["largest_missing_component_px"] < ri.MIN_COMPONENT
    assert s["largest_extra_component_px"] < ri.MIN_COMPONENT
    assert s["largest_label_distance_ratio"] < 0.95

    from visuforge.cli import app

    out = tmp_path / "ri.json"
    res = CliRunner().invoke(app, ["raster-check", str(small_dataset), "--out", str(out)])
    assert res.exit_code == 0, res.output
    assert json.loads(out.read_text())["summary"]["ok"] is True


@needs_resvg
def test_png_only_faults_are_detected(small_dataset):
    """Every PNG-only fault type, many instances, each changes what a viewer would answer."""
    from visuforge.validate.raster_faults import FAULTS, run_raster_faults

    fm = run_raster_faults(small_dataset, ri.check_image, max_scenes=6)
    assert fm["clean_rerender_mismatch"] == []
    for name in FAULTS:
        row = fm["by_fault"][name]
        assert row["applied"] >= 3, (name, row)
        assert row["detected"] == row["applied"], (name, row["missed"])
    # the label classifier is what catches one-digit changes the mask test is too tolerant for
    assert fm["by_fault"]["label_digit_changed"]["by_label"] >= 1


@needs_resvg
def test_audit_m3_reproduction_is_now_caught(small_dataset):
    """outputs/_audit_ws2/scripts/a5_png_faults.py, verbatim faults: arrowhead point-reflected through its
    centroid, pipe 0 and its arrow omitted, the first two tank labels swapped -- all in the PNG only."""
    from visuforge.render.primitives import Group, Polygon, Text, build_display_list
    from visuforge.render.raster import png_bytes, rasterize
    from visuforge.scene import Scene

    sid = sorted(p.stem for p in (small_dataset / "private/scenes").glob("*.json"))[0]
    scene = Scene.model_validate_json((small_dataset / "private/scenes" / f"{sid}.json").read_text())
    svg = (small_dataset / "private/svg" / f"{sid}.svg").read_text()
    dl = build_display_list(scene)
    assert ri.check_image(svg, png_bytes(rasterize(dl)))["issues"] == []

    n_pipes = len(scene.pipes)
    tri = dl.groups[n_pipes].items[0]
    cx, cy = sum(x for x, _ in tri.points) / 3, sum(y for _, y in tri.points) / 3
    rev = Polygon(tuple((2 * cx - x, 2 * cy - y) for x, y in tri.points), tri.fill, tri.stroke, tri.width)
    dl_a = replace(dl, groups=[*dl.groups[:n_pipes], Group([rev]), *dl.groups[n_pipes + 1 :]])
    dl_b = replace(dl, groups=[*dl.groups[1:n_pipes], *dl.groups[n_pipes + 1 :]])
    idx = [
        i
        for i, g in enumerate(dl.groups)
        if any(isinstance(it, Text) and str(it.text).startswith("TK-") for it in g.items)
    ][:2]
    groups = list(dl.groups)
    t0 = [it for it in groups[idx[0]].items if isinstance(it, Text)][0]
    t1 = [it for it in groups[idx[1]].items if isinstance(it, Text)][0]
    groups[idx[0]] = Group([it if it is not t0 else replace(t0, text=t1.text) for it in groups[idx[0]].items])
    groups[idx[1]] = Group([it if it is not t1 else replace(t1, text=t0.text) for it in groups[idx[1]].items])
    dl_c = replace(dl, groups=groups)
    for name, bad in (("arrow", dl_a), ("pipe", dl_b), ("labels", dl_c)):
        assert ri.check_image(svg, png_bytes(rasterize(bad)))["issues"], name


@needs_resvg
@pytest.mark.skipif(
    not (ROOT / "outputs/benchmark/private/svg").exists(), reason="needs generated outputs/benchmark"
)
def test_benchmark_sample_is_clean():
    """A sample of the real benchmark (all 240 images are covered by evidence/raster_integrity_benchmark.json)."""
    root = ROOT / "outputs/benchmark"
    recs = [json.loads(x) for x in (root / "private/tasks.jsonl").read_text().splitlines()]
    pairs = sorted({(r["scene_id"], r["image"]) for r in recs})[::40]
    for sid, img in pairs:
        svg = (root / "private/svg" / f"{sid}.svg").read_text()
        assert ri.check_image(svg, (root / "public" / img).read_bytes())["issues"] == [], sid
