"""Paper figures that need no model results (SVG + PNG into docs/figures/).

Every figure is drawn from the generated benchmark (`outputs/benchmark`: images, scene JSON, task metadata) and from
validation evidence (`evidence/`). Nothing here reads a model run: the script never opens `outputs/runs/` or
`outputs/analysis/`, and it reads reference answers only to show dataset composition and pair construction.

    uv run --extra report python scripts/paper_figures.py [--dataset outputs/benchmark] [--evidence evidence]
                                                          [--out docs/figures]

Figures
  fig1_pipeline            generation -> independent verification -> export -> pre-registered evaluation
  fig2_levels              one main-scene image per structural level (median component count of that level)
  fig3_crossing_junction   a dot-less crossing vs a junction dot, zoomed from one level-5 benchmark image
  fig4_counterfactual      a sensitivity pair: base, variant, pixel difference with its bbox and expected region
  fig5_composition         tasks by family x level; matched groups by operator; pairs by mutation
  fig6_verification        validator checks run on the benchmark (all passed) and scene rejections at generation
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle  # noqa: E402
from PIL import Image  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]

# Reference palette (dataviz skill): categorical slots 1-3, sequential blue ramp, recessive inks.
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
SEQ = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
INK, INK2, GRID, PANEL = "#191919", "#666666", "#e6e6e6", "#f5f5f5"

FAMILIES = ["count", "flow", "reach_set", "isolation", "route_gates", "bottleneck"]
LEVELS = [1, 2, 3, 4, 5]

# Curated examples (examples/README.md): chosen there from design metadata, not from answers.
CROSSING_EXAMPLE_IMAGE = "8ef293b727626065.png"  # level 5, crossing_as_junction matched group
CF_PAIR_ID = "pr_44dd89e12a17"  # first flow toggle_gate sensitivity pair by pair_id


def _rc() -> None:
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 9,
            "svg.hashsalt": "visuforge",  # deterministic SVG ids
            "svg.fonttype": "none",
            "axes.edgecolor": INK2,
            "axes.labelcolor": INK2,
            "xtick.color": INK2,
            "ytick.color": INK2,
        }
    )


def _save(fig, out: Path, name: str) -> list[Path]:
    paths = [out / f"{name}.svg", out / f"{name}.png"]
    fig.savefig(paths[0], bbox_inches="tight", metadata={"Date": None, "Creator": None})
    fig.savefig(paths[1], bbox_inches="tight", dpi=200, metadata={"Software": None})
    plt.close(fig)
    return paths


def _title(fig, title: str, subtitle: str) -> None:
    fig.suptitle(title, x=0.01, ha="left", fontsize=12, fontweight="bold", color=INK, y=1.0)
    fig.text(0.01, 0.955, subtitle, ha="left", va="top", fontsize=8.5, color=INK2)


def _source(fig, text: str) -> None:
    fig.text(0.01, -0.01, f"Source: {text}", ha="left", va="top", fontsize=7.5, color=INK2)


def _load_tasks(ds: Path) -> list[dict]:
    rows = [json.loads(line) for line in (ds / "private" / "tasks.jsonl").read_text().splitlines() if line]
    return sorted(rows, key=lambda r: r["task_id"])


def _scene(ds: Path, scene_id: str) -> dict:
    return json.loads((ds / "private" / "scenes" / f"{scene_id}.json").read_text())


def _img(ds: Path, rel: str) -> np.ndarray:
    return np.asarray(Image.open(ds / "public" / rel).convert("RGB"))


# --------------------------------------------------------------------------------------------- fig 1 pipeline
def fig_pipeline(out: Path) -> list[Path]:
    fig, ax = plt.subplots(figsize=(13, 6.6))
    fig.subplots_adjust(left=0.005, right=0.995, top=0.9, bottom=0.03)
    ax.set_xlim(0, 130)
    ax.set_ylim(0, 66)
    ax.axis("off")

    def box(x, y, w, h, head, body, edge=INK2, fill="white", weight="bold"):
        ax.add_patch(
            FancyBboxPatch(
                (x, y), w, h, boxstyle="round,pad=0.25,rounding_size=1.2", fc=fill, ec=edge, lw=1.2
            )
        )
        ax.text(x + w / 2, y + h - 1.6, head, ha="center", va="top", fontsize=8.6, color=INK, weight=weight)
        if body:
            ax.text(
                x + w / 2, y + h - 4.6, body, ha="center", va="top", fontsize=7.2, color=INK2, linespacing=1.3
            )
        return (x, y, w, h)

    def arrow(a, b, color=INK2, style="-|>", ls="-", rad=0.0):
        ax.add_patch(
            FancyArrowPatch(
                a,
                b,
                arrowstyle=style,
                mutation_scale=10,
                color=color,
                lw=1.1,
                linestyle=ls,
                connectionstyle=f"arc3,rad={rad}",
                shrinkA=2,
                shrinkB=2,
            )
        )

    def lane(y, h, label, bottom=False):
        ax.add_patch(Rectangle((0, y), 130, h, fc=PANEL, ec="none", zorder=-2))
        ax.text(
            1,
            y + 0.8 if bottom else y + h - 1.2,
            label,
            ha="left",
            va="bottom" if bottom else "top",
            fontsize=8,
            color=INK2,
            style="italic",
        )

    lane(46, 20, "1  Generate (seeded, deterministic)")
    lane(23, 22, "2  Verify every reference from different inputs")
    lane(0, 22, "3  Export, re-validate from files, evaluate under a frozen protocol", bottom=True)

    w, h, y1 = 21, 11, 49
    g = box(
        2, y1, w, h, "Graph generator", "levels L1-L5, gates, junctions,\ncycles, distractors\ngenerate.py"
    )
    lay = box(
        27,
        y1,
        w,
        h,
        "Layout + A* router",
        "orthogonal pipes; crossings\nperpendicular, away from dots\nlayout.py",
    )
    sc = box(
        52,
        y1,
        w,
        h,
        "Scene (logical truth)",
        "nodes, states, directed pipes,\ncrossings; semantics R1-R8\nscene.py",
        edge=INK,
    )
    dl = box(77, y1, w, h, "Display list", "no semantic ids\nrender/primitives.py")
    rd = box(
        102,
        y1,
        26,
        h,
        "SVG + PNG 1280x960",
        "one display list, two backends;\nlegend in every image\nrender/svg.py, raster.py",
    )
    for a, b in [(g, lay), (lay, sc), (sc, dl), (dl, rd)]:
        arrow((a[0] + a[2], a[1] + a[3] / 2), (b[0], b[1] + b[3] / 2))

    y2, h2 = 26, 12
    sa = box(
        2,
        y2,
        25,
        h2,
        "Solver A",
        "networkx on the Scene;\nalso the three misreading\noperators (trap tags)\nsolvers/primary.py",
        edge=BLUE,
    )
    rust = box(
        30, y2, 20, h2, "Rust verifier", "third implementation,\nreads scene JSON\nrust/verifier", edge=BLUE
    )
    ax.add_patch(Rectangle((53, y2 - 1.5), 48, h2 + 5.2, fc="none", ec=BLUE, ls=(0, (4, 3)), lw=1.0))
    ax.text(
        77,
        y2 + h2 + 1.9,
        "independence boundary: imports nothing from generator, scene, render or Solver A (test-enforced)",
        ha="center",
        va="center",
        fontsize=6.8,
        color=BLUE,
        zorder=5,
        bbox={"fc": PANEL, "ec": "none", "pad": 0.6},
    )
    rc = box(
        55,
        y2,
        21,
        h2,
        "Reconstruct from SVG",
        "geometry only: shapes, fills,\ndots, arrowheads, endpoints\nreconstruct.py",
        edge=BLUE,
    )
    sb = box(
        79,
        y2,
        20,
        h2,
        "Solver B",
        "own algorithms on the\nreconstructed graph\nsolvers/independent.py",
        edge=BLUE,
    )
    px = box(
        104,
        y2,
        24,
        h2,
        "Pixel probes on PNG",
        "dots dark, closed valves filled,\npump marks, contrast,\nno blob at crossings",
        edge=BLUE,
    )
    arrow((sc[0] + 4, sc[1]), (sa[0] + sa[2] - 4, sa[1] + sa[3]), rad=-0.15)
    arrow((sc[0] + 8, sc[1]), (rust[0] + rust[2] / 2, rust[1] + rust[3]), rad=-0.1)
    arrow((rd[0] + 4, rd[1]), (rc[0] + rc[2] / 2, rc[1] + rc[3]), rad=0.1)
    arrow((rd[0] + 20, rd[1]), (px[0] + px[2] / 2, px[1] + px[3]))
    arrow((rc[0] + rc[2], rc[1] + rc[3] / 2), (sb[0], sb[1] + sb[3] / 2))

    y3, h3 = 5, 12
    gate = box(
        2,
        y3,
        24,
        h3,
        "Accept a task only if",
        "Solver A = Solver B, every label\nin the question is drawn, and\nthe render passed all checks",
        edge=INK,
    )
    tk = box(
        29,
        y3,
        24,
        h3,
        "Tasks",
        "6 families; trap tags need a\nspecific wrong answer; matched\ntrap-control groups; CF pairs",
    )
    ex = box(56, y3, 21, h3, "Export", "public/: PNG, question,\nanswer format\nprivate/: references, scenes")
    va = box(
        80,
        y3,
        21,
        h3,
        "validate from files",
        "15 checks recomputed from\ndisk; 21-fault injection\nmatrix; Rust 498/498",
    )
    ev = box(
        104,
        y3,
        24,
        h3,
        "Model evaluation",
        "public/ only; prompt, parser,\nsettings hash-frozen; H1-H4\npre-registered, Holm",
        edge=ORANGE,
    )
    arrow((sa[0] + 10, sa[1]), (gate[0] + 10, gate[1] + gate[3]))
    arrow((sb[0] + 4, sb[1]), (gate[0] + gate[2] - 2, gate[1] + gate[3]))
    for a, b in [(gate, tk), (tk, ex), (ex, va), (va, ev)]:
        arrow((a[0] + a[2], a[1] + a[3] / 2), (b[0], b[1] + b[3] / 2))

    _title(
        fig,
        "VisuForge pipeline: data flows one way, and every answer is derived twice from different inputs",
        "Blue: verification components. Solver B sees only what was drawn (the SVG), so agreement with Solver A "
        "means the reference holds for the rendered image, not just for the generator's intent.",
    )
    _source(
        fig,
        "docs/architecture.md, docs/validation.md, ADR-002; counts from evidence/validation_summary.json "
        "and evidence/rust_verify_summary.json.",
    )
    return _save(fig, out, "fig1_pipeline")


# --------------------------------------------------------------------------------------------- fig 2 levels
def _main_scene_rows(tasks: list[dict]) -> dict[str, dict]:
    """scene_id -> one task row, for scenes none of whose tasks belong to a counterfactual pair."""
    pair_scenes = {r["scene_id"] for r in tasks if r["pair"]}
    out: dict[str, dict] = {}
    for r in tasks:
        if r["scene_id"] not in pair_scenes:
            out.setdefault(r["scene_id"], r)
    return out


def fig_levels(ds: Path, tasks: list[dict], out: Path) -> list[Path]:
    mains = _main_scene_rows(tasks)
    picks = []
    for lv in LEVELS:
        cand = sorted(
            (r for r in mains.values() if r["level"] == lv),
            key=lambda r: (r["difficulty"]["n_components"], r["scene_id"]),
        )
        picks.append(cand[(len(cand) - 1) // 2])  # median component count; ties broken by scene_id
    fig, axes = plt.subplots(1, 5, figsize=(16, 3.6))
    for ax, r in zip(axes, picks, strict=True):
        ax.imshow(_img(ds, r["image"]), interpolation="lanczos")
        ax.set_xticks([])
        ax.set_yticks([])
        for s in ax.spines.values():
            s.set_color(GRID)
        d = r["difficulty"]
        ax.set_title(f"Level {r['level']}", fontsize=10, color=INK, weight="bold", loc="left")
        ax.text(
            0,
            -0.04,
            f"{d['n_components']} components, {d['n_pipes']} pipes\n{d['n_junctions']} junction dots, "
            f"{d['n_crossings']} crossings\n{d['n_blocking']}/{d['n_gates']} gates blocking, cycle: "
            f"{'yes' if d['has_cycle'] else 'no'}\n{Path(r['image']).name}",
            transform=ax.transAxes,
            ha="left",
            va="top",
            fontsize=7.6,
            color=INK2,
            linespacing=1.35,
        )
    _title(
        fig,
        "One benchmark image per structural level",
        "Same 1280x960 canvas, 18 px labels and symbol sizes at every level (ADR-006): difficulty comes from "
        "structure only. Each panel is the main scene with the median component count of its level.",
    )
    fig.subplots_adjust(left=0.005, right=0.995, top=0.9, wspace=0.06)
    _source(fig, "outputs/benchmark/public/images and task difficulty metadata (private/tasks.jsonl).")
    return _save(fig, out, "fig2_levels")


# --------------------------------------------------------------------------------------------- fig 3 crossing
def fig_crossing_junction(ds: Path, tasks: list[dict], out: Path) -> list[Path]:
    row = next(r for r in tasks if r["image"].endswith(CROSSING_EXAMPLE_IMAGE))
    sc = _scene(ds, row["scene_id"])
    img = _img(ds, row["image"])
    half = 70
    juncs = sorted((n for n in sc["nodes"] if n["type"] == "junction"), key=lambda n: n["id"])
    crossings = sorted(sc["crossings"], key=lambda c: (c["at"][0], c["at"][1]))

    def clear(x, y, pts):  # no point of `pts` inside the (2*half)^2 crop centred on (x, y)
        return all(max(abs(px - x), abs(py - y)) > half + 6 for px, py in pts)

    # a crossing whose crop shows no junction dot, then the nearest junction whose crop shows no crossing
    cr = next(c for c in crossings if clear(*c["at"], [n["pos"] for n in juncs]))
    cx, cy = cr["at"]
    jn = min(
        (
            n
            for n in juncs
            if clear(*n["pos"], [c["at"] for c in crossings])
            and max(abs(n["pos"][0] - cx), abs(n["pos"][1] - cy)) > 2 * half
        ),
        key=lambda n: ((n["pos"][0] - cx) ** 2 + (n["pos"][1] - cy) ** 2, n["id"]),
    )
    jx, jy = jn["pos"]

    def crop(x, y):
        x0, y0 = int(max(0, x - half)), int(max(0, y - half))
        return img[y0 : y0 + 2 * half, x0 : x0 + 2 * half], (x0, y0)

    fig = plt.figure(figsize=(14, 5.6))
    gs = fig.add_gridspec(1, 3, width_ratios=[2.1, 1, 1], wspace=0.08)
    a0 = fig.add_subplot(gs[0])
    a0.imshow(img, interpolation="lanczos")
    for (x, y), col, lab in [((cx, cy), ORANGE, "A"), ((jx, jy), BLUE, "B")]:
        a0.add_patch(Rectangle((x - half, y - half), 2 * half, 2 * half, fill=False, ec=col, lw=2))
        a0.text(x - half, y - half - 8, lab, color=col, fontsize=11, weight="bold", ha="left", va="bottom")
    a0.set_xticks([])
    a0.set_yticks([])
    a0.set_title(f"Level 5 benchmark image {CROSSING_EXAMPLE_IMAGE}", fontsize=9, color=INK2, loc="left")

    for k, ((x, y), col, head, body) in enumerate(
        [
            (
                (cx, cy),
                ORANGE,
                "A  Crossing without a dot",
                "Not connected (rule R5). Drawn\nperpendicular and straight, >= 18 px\nfrom bends and ends, >= 30 px from "
                "dots.\nReading it as a joint is the\ncrossing_as_junction misreading;\ntasks it flips are trap-tagged.",
            ),
            (
                (jx, jy),
                BLUE,
                "B  Junction dot",
                "Joins every pipe that ends at it\n(rule R4); each pipe keeps its own\narrow direction.\n"
                f"Scene node {jn['id']} (junction).",
            ),
        ]
    ):
        ax = fig.add_subplot(gs[k + 1])
        c, _ = crop(x, y)
        ax.imshow(c, interpolation="nearest")
        ax.set_xticks([])
        ax.set_yticks([])
        for s in ax.spines.values():
            s.set_color(col)
            s.set_linewidth(2)
        ax.set_title(head, fontsize=10, color=INK, weight="bold", loc="left")
        ax.text(
            0,
            -0.04,
            body,
            transform=ax.transAxes,
            ha="left",
            va="top",
            fontsize=7.8,
            color=INK2,
            linespacing=1.35,
        )
    _title(
        fig,
        "The cue that decides connectivity: a dot, or its absence",
        "In this image, a reach_set question from TK-302 is a crossing_as_junction trap: the true answer is "
        "TK-267, TK-814; reading a crossing as a joint adds TK-419 (examples/README.md).",
    )
    fig.subplots_adjust(left=0.005, right=0.995, top=0.84)
    _source(
        fig,
        f"outputs/benchmark image {CROSSING_EXAMPLE_IMAGE}, scene {row['scene_id']} (crossing at "
        f"({cx:.0f}, {cy:.0f}), nearest junction at ({jx:.0f}, {jy:.0f})); 140x140 px crops, nearest-neighbour.",
    )
    return _save(fig, out, "fig3_crossing_junction")


# --------------------------------------------------------------------------------------------- fig 4 counterfactual
def fig_counterfactual(ds: Path, tasks: list[dict], out: Path) -> list[Path]:
    from visuforge.counterfactual import mutate
    from visuforge.scene import Scene
    from visuforge.validate.pixels import pixel_diff_bbox

    rows = [r for r in tasks if r["pair"] and r["pair"]["pair_id"] == CF_PAIR_ID]
    base = next(r for r in rows if r["pair"]["role"] == "base")
    var = next(r for r in rows if r["pair"]["role"] == "variant")
    kind, target = base["pair"]["mutation"], base["pair"]["mutation_target"]
    base_scene = Scene.model_validate(_scene(ds, base["scene_id"]))
    var_scene, region = mutate(base_scene, kind, target)
    assert var_scene.scene_id == var["scene_id"], "re-applied mutation does not reproduce the stored variant"
    pa, pb = (ds / "public" / base["image"]).read_bytes(), (ds / "public" / var["image"]).read_bytes()
    bbox = pixel_diff_bbox(pa, pb)
    assert bbox is not None
    ia, ib = _img(ds, base["image"]), _img(ds, var["image"])
    diff = np.abs(ia.astype(float) - ib.astype(float)).max(axis=2)
    changed = int((diff / 255.0 > 0.08).sum())
    node = next(n for n in base_scene.nodes if n.id == target)
    gx, gy = node.pos
    half = 90
    x0, y0 = int(gx - half), int(gy - half)

    fig = plt.figure(figsize=(15, 6.4))
    gs = fig.add_gridspec(2, 3, height_ratios=[1.35, 1], hspace=0.28, wspace=0.06)
    yes_no = {True: "yes", False: "no"}
    panels = [
        (ia, f"Base: {node.label} closed", f"{base['question']}\nReference: {yes_no.get(base['reference'])}"),
        (ib, f"Variant: {node.label} open", f"Same question, reference: {yes_no.get(var['reference'])}"),
    ]
    for k, (im, head, body) in enumerate(panels):
        ax = fig.add_subplot(gs[0, k])
        ax.imshow(im, interpolation="lanczos")
        ax.add_patch(Rectangle((x0, y0), 2 * half, 2 * half, fill=False, ec=ORANGE, lw=1.6))
        ax.set_xticks([])
        ax.set_yticks([])
        ax.set_title(head, fontsize=10, color=INK, weight="bold", loc="left")
        ax.text(0, -0.03, body, transform=ax.transAxes, ha="left", va="top", fontsize=7.6, color=INK2)
        zx = fig.add_subplot(gs[1, k])
        zx.imshow(im[y0 : y0 + 2 * half, x0 : x0 + 2 * half], interpolation="nearest")
        zx.set_xticks([])
        zx.set_yticks([])
        for s in zx.spines.values():
            s.set_color(ORANGE)
    ax = fig.add_subplot(gs[:, 2])
    ax.imshow(np.full_like(diff, 255.0), cmap="gray", vmin=0, vmax=255)
    ax.imshow(
        np.ma.masked_less_equal(diff, 0.08 * 255), cmap="Blues", vmin=0, vmax=255, interpolation="nearest"
    )
    ax.set_xlim(x0, x0 + 2 * half)
    ax.set_ylim(y0 + 2 * half, y0)
    rx0, ry0, rx1, ry1 = region
    ax.add_patch(Rectangle((rx0, ry0), rx1 - rx0, ry1 - ry0, fill=False, ec=INK2, lw=1.4, ls=(0, (4, 3))))
    bx0, by0, bx1, by1 = bbox
    ax.add_patch(Rectangle((bx0, by0), bx1 - bx0, by1 - by0, fill=False, ec=ORANGE, lw=1.8))
    ax.set_xticks([])
    ax.set_yticks([])
    ax.set_title("Pixel difference (zoom)", fontsize=10, color=INK, weight="bold", loc="left")
    ax.text(
        0,
        -0.02,
        f"Changed pixels (luminance > 0.08): {changed}, all in this crop.\n"
        f"Orange: bbox of changed pixels ({bx0},{by0})-({bx1},{by1}).\n"
        f"Dashed: expected region of the mutated element\n({rx0:.0f},{ry0:.0f})-({rx1:.0f},{ry1:.0f}). "
        "The pair is accepted only if\nthe bbox lies inside it (counterfactual.py).",
        transform=ax.transAxes,
        ha="left",
        va="top",
        fontsize=7.6,
        color=INK2,
        linespacing=1.35,
    )
    _title(
        fig,
        f"A sensitivity pair ({kind}): one drawn element changes, and so does the answer",
        f"Pair {CF_PAIR_ID}. Arrowheads are frozen across the pair, so only the toggled valve's pixels change. "
        "Invariance pairs (relayout, restyle) do the opposite: the drawing changes, the answer must not.",
    )
    fig.subplots_adjust(left=0.005, right=0.995, top=0.86)
    _source(
        fig,
        f"outputs/benchmark images {Path(base['image']).name} and {Path(var['image']).name}; region "
        "recomputed by re-applying the stored mutation to the base scene (it reproduces the stored variant id).",
    )
    return _save(fig, out, "fig4_counterfactual")


# --------------------------------------------------------------------------------------------- fig 5 composition
def fig_composition(ds: Path, tasks: list[dict], out: Path) -> list[Path]:
    man = json.loads((ds / "manifest.json").read_text())["counts"]
    grid = np.zeros((len(FAMILIES), len(LEVELS)), dtype=int)
    for r in tasks:
        grid[FAMILIES.index(r["family"]), LEVELS.index(r["level"])] += 1
    # cross-tab must reproduce the manifest marginals exactly
    assert {f: int(grid[i].sum()) for i, f in enumerate(FAMILIES)} == man["by_family"]
    assert {str(lv): int(grid[:, j].sum()) for j, lv in enumerate(LEVELS)} == man["by_level"]
    groups = Counter((r["match"]["operator"]) for r in tasks if r["match"] and r["match"]["role"] == "trap")
    assert dict(groups) == man["matched_groups"]
    pairs = Counter(
        (r["pair"]["kind"], r["pair"]["mutation"]) for r in tasks if r["pair"] and r["pair"]["role"] == "base"
    )
    assert sum(pairs.values()) == man["pairs"]

    fig = plt.figure(figsize=(14, 5.2))
    gs = fig.add_gridspec(1, 3, width_ratios=[1.5, 1, 1.1], wspace=0.55)
    ax = fig.add_subplot(gs[0])
    from matplotlib.colors import BoundaryNorm, ListedColormap

    bounds = [1, 5, 10, 15, 20, 30, 40]
    cmap = ListedColormap(SEQ)
    cmap.set_under("white")
    ax.imshow(grid, cmap=cmap, norm=BoundaryNorm(bounds, cmap.N, extend="max"), aspect="auto")
    for i in range(len(FAMILIES)):
        for j in range(len(LEVELS)):
            v = int(grid[i, j])
            ax.text(
                j,
                i,
                str(v) if v else "0",
                ha="center",
                va="center",
                fontsize=9,
                color="white" if v >= 20 else INK,
            )
    ax.set_xticks(range(5), [f"L{lv}\n({grid[:, j].sum()})" for j, lv in enumerate(LEVELS)])
    ax.set_yticks(range(len(FAMILIES)), [f"{f} ({grid[i].sum()})" for i, f in enumerate(FAMILIES)])
    ax.set_xticks(np.arange(-0.5, 5), minor=True)
    ax.set_yticks(np.arange(-0.5, len(FAMILIES)), minor=True)
    ax.grid(which="minor", color="white", lw=2)
    ax.tick_params(which="both", length=0, labelsize=8.5)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_title(
        f"a  Tasks by family and level (n = {grid.sum()})", fontsize=10, color=INK, weight="bold", loc="left"
    )

    def hbars(ax, labels, vals, title, color):
        y = np.arange(len(labels))[::-1]
        ax.barh(y, vals, color=color, height=0.6, edgecolor="white", linewidth=2)
        for yy, v in zip(y, vals, strict=True):
            ax.text(v + max(vals) * 0.02, yy, str(v), va="center", fontsize=8.5, color=INK)
        ax.set_yticks(y, labels, fontsize=8.5)
        ax.set_xlim(0, max(vals) * 1.18)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        ax.xaxis.grid(True, color=GRID, lw=0.8)
        ax.set_axisbelow(True)
        ax.tick_params(length=0, labelsize=8)
        ax.set_title(title, fontsize=10, color=INK, weight="bold", loc="left")

    ops = ["ignore_state", "ignore_direction", "crossing_as_junction"]
    hbars(
        fig.add_subplot(gs[1]),
        ops,
        [groups[o] for o in ops],
        f"b  Matched trap-control groups ({sum(groups.values())})",
        BLUE,
    )
    order = [
        ("sensitivity", "toggle_gate"),
        ("sensitivity", "reverse_pipe"),
        ("sensitivity", "remove_pipe"),
        ("invariance", "relayout"),
        ("invariance", "restyle"),
    ]
    ax3 = fig.add_subplot(gs[2])
    y = np.arange(len(order))[::-1]
    vals = [pairs[k] for k in order]
    cols = [BLUE if k[0] == "sensitivity" else AQUA for k in order]
    ax3.barh(y, vals, color=cols, height=0.6, edgecolor="white", linewidth=2)
    for yy, v in zip(y, vals, strict=True):
        ax3.text(v + 0.5, yy, str(v), va="center", fontsize=8.5, color=INK)
    ax3.set_yticks(y, [f"{m}\n({k})" for k, m in order], fontsize=8)
    ax3.set_xlim(0, max(vals) * 1.2)
    for s in ("top", "right"):
        ax3.spines[s].set_visible(False)
    ax3.xaxis.grid(True, color=GRID, lw=0.8)
    ax3.set_axisbelow(True)
    ax3.tick_params(length=0, labelsize=8)
    ax3.set_title(f"c  Counterfactual pairs ({sum(vals)})", fontsize=10, color=INK, weight="bold", loc="left")

    _title(
        fig,
        "Benchmark composition (test split, 498 tasks on 240 scenes)",
        "Design counts only; no model output. Marginals are checked against manifest.json at draw time. "
        "Pairs come from levels 2-5; matched groups share scene, image, level and family.",
    )
    fig.subplots_adjust(left=0.1, right=0.99, top=0.82)
    _source(
        fig,
        "outputs/benchmark/manifest.json (counts) and private/tasks.jsonl (family, level, match, pair "
        "fields); public_tasks sha256 58f1ff00062a56a6...",
    )
    return _save(fig, out, "fig5_composition")


# --------------------------------------------------------------------------------------------- fig 6 verification
def fig_verification(ds: Path, ev: Path, out: Path) -> list[Path]:
    summ = json.loads((ev / "validation_summary.json").read_text())
    rep = json.loads((ev / "benchmark_validation_report.json").read_text())
    rust = json.loads((ev / "rust_verify_summary.json").read_text())
    faults = json.loads((ev / "fault_matrix.json").read_text())
    rejections = json.loads((ds / "manifest.json").read_text())["scene_rejections"]
    failed = summ.get("failed_checks") or {}

    checks = sorted(summ["checks_run"].items(), key=lambda kv: (-kv[1], kv[0]))
    fig = plt.figure(figsize=(14, 6.2))
    gs = fig.add_gridspec(1, 2, width_ratios=[1.25, 1], wspace=0.55)
    ax = fig.add_subplot(gs[0])
    y = np.arange(len(checks))[::-1]
    vals = [v for _, v in checks]
    ax.barh(y, vals, color=BLUE, height=0.62, edgecolor="white", linewidth=2)
    for yy, (k, v) in zip(y, checks, strict=True):
        nf = len(failed.get(k, [])) if isinstance(failed.get(k), list) else int(failed.get(k, 0) or 0)
        ax.text(v + 6, yy, f"{v} run, {nf} failed", va="center", fontsize=7.8, color=INK)
    ax.set_yticks(y, [k for k, _ in checks], fontsize=8.2)
    ax.set_xlim(0, 640)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.xaxis.grid(True, color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(length=0, labelsize=8)
    ax.set_xlabel(
        "checks run by `visuforge validate outputs/benchmark` (per task, scene, pair or group)", fontsize=8
    )
    ax.set_title(
        f"a  Re-validation from files: ok = {str(summ['ok']).lower()}, {summ['n_issues']} issues",
        fontsize=10,
        color=INK,
        weight="bold",
        loc="left",
    )

    sa = rep["solver_agreement"]
    tiles = [
        ("Solver A = Solver B", f"{sa['agree']}/{sa['checked']}"),
        ("Rust verifier agrees", f"{rust['agree']}/{rust['tasks']}"),
        ("Injected faults detected", f"{faults['faults_detected']}/{faults['faults_total']}"),
        ("Tasks quarantined", str(len(rep["quarantined_tasks"]))),
    ]
    for k, (lab, val) in enumerate(tiles):
        fig.text(0.01 + k * 0.12, 0.865, val, fontsize=15, weight="bold", color=INK, ha="left")
        fig.text(0.01 + k * 0.12, 0.84, lab, fontsize=7.6, color=INK2, ha="left", va="top")

    merged: Counter = Counter()
    for k, v in rejections.items():
        merged[
            "too many components"
            if k.startswith("GenerationError: too many components")
            else k.replace("GenerationError: ", "")
        ] += v
    rej = sorted(merged.items(), key=lambda kv: (-kv[1], kv[0]))
    ax2 = fig.add_subplot(gs[1])
    y2 = np.arange(len(rej))[::-1]
    v2 = [v for _, v in rej]
    ax2.barh(y2, v2, color=INK2, height=0.6, edgecolor="white", linewidth=2)
    for yy, v in zip(y2, v2, strict=True):
        ax2.text(v + 1.5, yy, str(v), va="center", fontsize=8.5, color=INK)
    ax2.set_yticks(y2, [k for k, _ in rej], fontsize=8.2)
    ax2.set_xlim(0, max(v2) * 1.2)
    for s in ("top", "right"):
        ax2.spines[s].set_visible(False)
    ax2.xaxis.grid(True, color=GRID, lw=0.8)
    ax2.set_axisbelow(True)
    ax2.tick_params(length=0, labelsize=8)
    ax2.set_xlabel("generation attempts discarded before any task was written", fontsize=8)
    ax2.set_title(
        f"b  Rejected at generation ({sum(v2)} attempts)", fontsize=10, color=INK, weight="bold", loc="left"
    )

    _title(
        fig,
        "Verification of the references (benchmark test split)",
        "Every reference is re-derived from the scene (Solver A, Rust) and from the rendered SVG (Solver B); "
        "render_validation rejections are renders the pipeline itself produced and its own validators refused.",
    )
    fig.subplots_adjust(left=0.12, right=0.99, top=0.74)
    _source(
        fig,
        "evidence/validation_summary.json, benchmark_validation_report.json, rust_verify_summary.json, "
        "fault_matrix.json; outputs/benchmark/manifest.json (scene_rejections).",
    )
    return _save(fig, out, "fig6_verification")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dataset", type=Path, default=ROOT / "outputs" / "benchmark")
    ap.add_argument("--evidence", type=Path, default=ROOT / "evidence")
    ap.add_argument("--out", type=Path, default=ROOT / "docs" / "figures")
    a = ap.parse_args()
    for forbidden in ("runs", "analysis"):
        if forbidden in a.dataset.resolve().parts:
            raise SystemExit("refusing: paper figures use the benchmark only, never model runs")
    a.out.mkdir(parents=True, exist_ok=True)
    _rc()
    tasks = _load_tasks(a.dataset)
    written: list[Path] = []
    written += fig_pipeline(a.out)
    written += fig_levels(a.dataset, tasks, a.out)
    written += fig_crossing_junction(a.dataset, tasks, a.out)
    written += fig_counterfactual(a.dataset, tasks, a.out)
    written += fig_composition(a.dataset, tasks, a.out)
    written += fig_verification(a.dataset, a.evidence, a.out)
    for p in written:
        print(p.relative_to(ROOT) if p.is_relative_to(ROOT) else p)


if __name__ == "__main__":
    main()
