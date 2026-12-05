"""PNG-only fault injection for the raster-integrity check (audit M3).

Simulates rasteriser bugs: the scene JSON and the SVG stay as published, only the PNG is wrong. Each fault edits
the display list *after* the SVG was written and rasterises the edited list with the production rasteriser, so
the faulted PNG differs from the published one exactly where the bug would show. This module is the attacker;
it may use ``visuforge.render``. The checker (``raster_integrity.py``) may not.

Every fault changes something a viewer reads: flow direction, connectivity, a label, a valve or pump state, or
junction-vs-crossing. Instance selection is deterministic (index arithmetic on sorted inputs, no RNG).
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

from visuforge.render.primitives import (
    JUNCTION_R,
    LABEL_PX,
    PIPE_W,
    Circle,
    DisplayList,
    Group,
    Polygon,
    Polyline,
    Text,
    build_display_list,
)
from visuforge.render.raster import pixel_sha256, png_bytes, rasterize
from visuforge.scene import Scene

Fault = Callable[[DisplayList, int], Iterator[tuple[str, DisplayList]]]


def _with(dl: DisplayList, idx: int, group: Group | None) -> DisplayList:
    groups = list(dl.groups)
    if group is None:
        del groups[idx]
    else:
        groups[idx] = group
    return replace(dl, groups=groups)


def _pipes(dl: DisplayList) -> list[int]:
    return [
        i
        for i, g in enumerate(dl.groups)
        if len(g.items) == 1 and isinstance(g.items[0], Polyline) and g.items[0].dash is None
    ][: _n_arrows(dl)]


def _arrows(dl: DisplayList) -> list[int]:
    return [
        i
        for i, g in enumerate(dl.groups)
        if len(g.items) == 1 and isinstance(g.items[0], Polygon) and g.items[0].stroke is None
    ]


def _n_arrows(dl: DisplayList) -> int:
    return len(_arrows(dl))


def _labelled(dl: DisplayList, prefix: str) -> list[int]:
    """Indices of symbol groups whose label (bold Text) starts with prefix."""
    out = []
    for i, g in enumerate(dl.groups):
        t = g.items[-1] if g.items else None
        if isinstance(t, Text) and t.bold and t.size == LABEL_PX and t.text.startswith(prefix):
            out.append(i)
    return out


def _pick(seq: list, k: int, salt: int) -> list:
    """Up to k items of seq, spread deterministically (salt rotates the start)."""
    if not seq:
        return []
    k = min(k, len(seq))
    start = salt % len(seq)
    step = max(1, len(seq) // k)
    return [seq[(start + j * step) % len(seq)] for j in range(k)]


# --------------------------------------------------------------------------------------------- faults
def arrow_reversed(dl: DisplayList, salt: int, k: int = 2) -> Iterator[tuple[str, DisplayList]]:
    """Arrowhead mirrored along its own axis, same footprint centre (what a reversed pipe would show)."""
    for i in _pick(_arrows(dl), k, salt):
        tri: Polygon = dl.groups[i].items[0]  # type: ignore[assignment]
        xs, ys = [p[0] for p in tri.points], [p[1] for p in tri.points]
        cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        horizontal = len(set(xs)) == 2  # the two base corners share x when the arrow points E or W
        pts = tuple((2 * cx - x, y) if horizontal else (x, 2 * cy - y) for x, y in tri.points)
        yield f"arrowhead group {i} reversed", _with(dl, i, Group([replace(tri, points=pts)]))


def pipe_segment_removed(dl: DisplayList, salt: int, k: int = 2) -> Iterator[tuple[str, DisplayList]]:
    """One straight segment of a pipe route not drawn (the rest of the pipe and its arrowhead stay)."""
    for n, i in enumerate(_pick(_pipes(dl), k, salt)):
        pl: Polyline = dl.groups[i].items[0]  # type: ignore[assignment]
        pts = pl.points
        s = (salt + n) % (len(pts) - 1)
        parts = [pts[: s + 1], pts[s + 1 :]]
        items = [replace(pl, points=p) for p in parts if len(p) >= 2]
        yield f"pipe group {i} segment {s} removed", _with(dl, i, Group(items) if items else None)


def pipe_removed(dl: DisplayList, salt: int, k: int = 1) -> Iterator[tuple[str, DisplayList]]:
    """A whole pipe and its arrowhead not drawn (audit M3 case b)."""
    pipes, arrows = _pipes(dl), _arrows(dl)
    for j in _pick(list(range(len(pipes))), k, salt):
        groups = [g for gi, g in enumerate(dl.groups) if gi not in (pipes[j], arrows[j])]
        yield f"pipe {j} and its arrowhead removed", replace(dl, groups=groups)


def pipe_stub_added(dl: DisplayList, salt: int, k: int = 2) -> Iterator[tuple[str, DisplayList]]:
    """An extra 40 px pipe stub drawn perpendicular from a pipe's longest segment (a T-contact with no dot).

    The stub starts a quarter of the way along the segment, clear of the arrowhead near its midpoint.
    """
    for n, i in enumerate(_pick(_pipes(dl), k, salt)):
        pl: Polyline = dl.groups[i].items[0]  # type: ignore[assignment]
        segs = list(zip(pl.points, pl.points[1:], strict=False))
        a, b = max(segs, key=lambda s: abs(s[1][0] - s[0][0]) + abs(s[1][1] - s[0][1]))
        sign = 1 if (salt + n) % 2 else -1
        sx, sy = a[0] + 0.25 * (b[0] - a[0]), a[1] + 0.25 * (b[1] - a[1])
        start = (sx, sy)
        end = (sx, sy + sign * 40) if a[1] == b[1] else (sx + sign * 40, sy)
        stub = Polyline((start, end), PIPE_W, pl.color)
        groups = [*dl.groups[:-1], Group([stub]), dl.groups[-1]]
        yield f"40 px pipe stub added on pipe group {i}", replace(dl, groups=groups)


def _set_label(g: Group, text: str) -> Group:
    t: Text = g.items[-1]  # type: ignore[assignment]
    return Group([*g.items[:-1], replace(t, text=text)])


def labels_swapped(dl: DisplayList, salt: int, k: int = 2) -> Iterator[tuple[str, DisplayList]]:
    """Two labels of the same kind (tank/tank, valve/valve, pump/pump) exchanged (audit M3 case c)."""
    made = 0
    for prefix in ("TK-", "XV-", "P-")[salt % 3 :] + ("TK-", "XV-", "P-")[: salt % 3]:
        idx = _labelled(dl, prefix)
        if len(idx) < 2 or made >= k:
            continue
        a, b = idx[salt % len(idx)], idx[(salt + 1) % len(idx)]
        ta, tb = dl.groups[a].items[-1].text, dl.groups[b].items[-1].text  # type: ignore[union-attr]
        out = _with(_with(dl, a, _set_label(dl.groups[a], tb)), b, _set_label(dl.groups[b], ta))
        made += 1
        yield f"labels {ta} and {tb} swapped", out


def label_digit_changed(dl: DisplayList, salt: int, k: int = 2) -> Iterator[tuple[str, DisplayList]]:
    """One digit of one label changed (e.g. TK-164 -> TK-165): a label that names a different element."""
    idx = [i for p in ("TK-", "XV-", "P-") for i in _labelled(dl, p)]
    for n, i in enumerate(_pick(sorted(idx), k, salt)):
        t: str = dl.groups[i].items[-1].text  # type: ignore[union-attr]
        digits = [j for j, c in enumerate(t) if c.isdigit()]
        j = digits[(salt + n) % len(digits)]
        new = t[:j] + str((int(t[j]) + 1 + (salt + n) % 8) % 10) + t[j + 1 :]
        yield f"label {t} drawn as {new}", _with(dl, i, _set_label(dl.groups[i], new))


def valve_fill_flipped(dl: DisplayList, salt: int, k: int = 2) -> Iterator[tuple[str, DisplayList]]:
    """Open valve drawn filled (closed) or closed valve drawn hollow (open)."""
    for i in _pick(_labelled(dl, "XV-"), k, salt):
        g = dl.groups[i]
        tris = [it for it in g.items if isinstance(it, Polygon)]
        ink, bg = tris[0].stroke, dl.background
        new_fill = bg if tris[0].fill == ink else ink
        items = [replace(it, fill=new_fill) if isinstance(it, Polygon) else it for it in g.items]
        state = "open" if new_fill == bg else "closed"
        yield f"valve {g.items[-1].text} drawn {state}", _with(dl, i, Group(items))  # type: ignore[union-attr]


def pump_state_flipped(dl: DisplayList, salt: int, k: int = 1) -> Iterator[tuple[str, DisplayList]]:
    """Running pump drawn with the stopped X, or stopped pump drawn with the running triangle."""
    for i in _pick(_labelled(dl, "P-"), k, salt):
        g = dl.groups[i]
        c: Circle = g.items[0]  # type: ignore[assignment]
        x, y = c.center
        ink = c.stroke
        if any(isinstance(it, Polygon) for it in g.items):
            kk = c.r * 0.68
            glyph: list = [
                Polyline(((x - kk, y - kk), (x + kk, y + kk)), 2.5, ink),
                Polyline(((x - kk, y + kk), (x + kk, y - kk)), 2.5, ink),
            ]
            state = "stopped"
        else:
            glyph = [Polygon(((x + 10, y), (x - 6, y - 9), (x - 6, y + 9)), fill=ink, stroke=None)]
            state = "running"
        yield f"pump {g.items[-1].text} drawn {state}", _with(dl, i, Group([c, *glyph, g.items[-1]]))  # type: ignore[arg-type]


def junction_dot_removed(dl: DisplayList, salt: int, k: int = 1) -> Iterator[tuple[str, DisplayList]]:
    """A junction dot not drawn: connected pipes now look like a crossing."""
    dots = [
        i
        for i, g in enumerate(dl.groups)
        if len(g.items) == 1 and isinstance(g.items[0], Circle) and g.items[0].r == JUNCTION_R
    ]
    for i in _pick(dots, k, salt):
        yield f"junction dot group {i} removed", _with(dl, i, None)


def crossing_dot_added(
    dl: DisplayList, salt: int, k: int = 1, crossings: list[tuple[float, float]] | None = None
) -> Iterator[tuple[str, DisplayList]]:
    """A junction dot drawn on a plain crossing: unconnected pipes now look connected."""
    pipe_color = dl.groups[_pipes(dl)[0]].items[0].color  # type: ignore[union-attr]
    for c in _pick(crossings or [], k, salt):
        dot = Circle((float(c[0]), float(c[1])), JUNCTION_R, fill=pipe_color, stroke=None)
        groups = [*dl.groups[:-1], Group([dot]), dl.groups[-1]]
        yield f"dot added on crossing at {c}", replace(dl, groups=groups)


FAULTS: dict[str, Fault] = {
    "arrow_reversed": arrow_reversed,
    "pipe_segment_removed": pipe_segment_removed,
    "pipe_removed": pipe_removed,
    "pipe_stub_added": pipe_stub_added,
    "labels_swapped": labels_swapped,
    "label_digit_changed": label_digit_changed,
    "valve_fill_flipped": valve_fill_flipped,
    "pump_state_flipped": pump_state_flipped,
    "junction_dot_removed": junction_dot_removed,
    "crossing_dot_added": crossing_dot_added,
}


def run_raster_faults(
    root: Path, check: Callable[[str, bytes], dict[str, Any]], max_scenes: int | None = None
) -> dict[str, Any]:
    """Inject every fault type into the PNG of every scene of a dataset and count how many ``check`` flags.

    ``check(svg_text, png_bytes)`` is the raster-integrity check. Before injecting, the scene's clean display
    list is re-rasterised and must reproduce the published PNG pixel-for-pixel (otherwise the scene is skipped
    and counted under ``clean_rerender_mismatch``).
    """
    priv = [json.loads(x) for x in (root / "private/tasks.jsonl").read_text().splitlines() if x.strip()]
    pub_images = {json.loads(x)["image"] for x in (root / "public/tasks.jsonl").read_text().splitlines() if x}
    image_of: dict[str, str] = {}
    for r in priv:
        if r["image"] in pub_images:
            image_of.setdefault(r["scene_id"], r["image"])
    rows: dict[str, dict[str, Any]] = {
        n: {"applied": 0, "detected": 0, "by_mask": 0, "by_label": 0, "missed": []} for n in FAULTS
    }
    mismatch: list[str] = []
    for salt, sid in enumerate(sorted(image_of)[:max_scenes]):
        scene = Scene.model_validate_json((root / "private/scenes" / f"{sid}.json").read_text())
        svg = (root / "private/svg" / f"{sid}.svg").read_text()
        dl = build_display_list(scene)
        published = (root / "public" / image_of[sid]).read_bytes()
        if pixel_sha256(png_bytes(rasterize(dl))) != pixel_sha256(published):
            mismatch.append(sid)
            continue
        crossings = [tuple(c.at) for c in scene.crossings]
        for name, fault in FAULTS.items():
            gen = (
                fault(dl, salt, crossings=crossings)  # type: ignore[call-arg]
                if name == "crossing_dot_added"
                else fault(dl, salt)
            )
            for desc, bad in gen:
                png = png_bytes(rasterize(bad))
                if pixel_sha256(png) == pixel_sha256(published):
                    continue  # the edit drew nothing different: not an applied fault
                rows[name]["applied"] += 1
                found = check(svg, png)["issues"]
                if found:
                    rows[name]["detected"] += 1
                    rows[name]["by_mask"] += any(m.startswith("ink ") for m in found)
                    rows[name]["by_label"] += any(m.startswith("label ") for m in found)
                else:
                    rows[name]["missed"].append(f"{sid}: {desc}")
    applied = sum(r["applied"] for r in rows.values())
    detected = sum(r["detected"] for r in rows.values())
    return {
        "scenes": len(sorted(image_of)[:max_scenes]) - len(mismatch),
        "clean_rerender_mismatch": mismatch,
        "faults_applied": applied,
        "faults_detected": detected,
        "by_fault": rows,
    }
