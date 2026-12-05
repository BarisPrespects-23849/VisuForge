"""Display list: the only thing the SVG writer and the rasterizer see.

Primitives carry geometry and paint only — no node ids, types or states. Each symbol is a
``Group`` so that structure (which strokes belong together) is visible, as it is to a human.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from visuforge.generate import SYMBOL_HALF_ACROSS_V, SYMBOL_HALF_WIDTH
from visuforge.scene import NodeType, Scene, State

Color = str


@dataclass(frozen=True)
class Polyline:
    points: tuple[tuple[float, float], ...]
    width: float
    color: Color
    dash: tuple[int, int] | None = None


@dataclass(frozen=True)
class Circle:
    center: tuple[float, float]
    r: float
    fill: Color | None
    stroke: Color | None
    width: float = 0


@dataclass(frozen=True)
class Polygon:
    points: tuple[tuple[float, float], ...]
    fill: Color | None
    stroke: Color | None
    width: float = 0


@dataclass(frozen=True)
class Rect:
    x0: float
    y0: float
    x1: float
    y1: float
    fill: Color | None
    stroke: Color | None
    width: float = 0
    rx: float = 0


@dataclass(frozen=True)
class Text:
    x: float
    y: float
    text: str
    size: int
    color: Color
    bold: bool = False


Prim = Polyline | Circle | Polygon | Rect | Text


@dataclass
class Group:
    items: list[Prim | Group] = field(default_factory=list)


@dataclass
class DisplayList:
    width: int
    height: int
    background: Color
    groups: list[Group]


STYLES = {
    # non-semantic palettes used by invariance perturbations; all keep >= 7:1 contrast
    "default": {"bg": "#ffffff", "ink": "#111111", "pipe": "#1a1a1a", "label": "#111111", "muted": "#444444"},
    "blueprint": {
        "bg": "#f4f7fb",
        "ink": "#0b1f3a",
        "pipe": "#14315a",
        "label": "#0b1f3a",
        "muted": "#2c4870",
    },
    "warm": {"bg": "#fbf8f1", "ink": "#2a1a0a", "pipe": "#2f2116", "label": "#2a1a0a", "muted": "#5a4632"},
}

PIPE_W = 3
ARROW_LEN = 16
ARROW_HALF = 8
JUNCTION_R = 7
LABEL_PX = 18


class RenderError(Exception):
    pass


def _seg_iter(route):
    yield from zip(route, route[1:], strict=False)


def arrow_positions(scene: Scene) -> dict[str, tuple[float, float, str]]:
    """Choose one arrowhead per pipe: on the longest segment, away from crossings/ends/dots.

    Returns pipe_id -> (centre x, centre y, direction letter). The centre is direction-independent,
    so reversing a pipe (counterfactual) redraws the arrowhead in exactly the same place.
    """
    if scene.arrows is not None:
        return dict(scene.arrows)
    avoid = [c.at for c in scene.crossings] + [n.pos for n in scene.nodes if n.type == NodeType.JUNCTION]
    symbols = [(n.pos, SYMBOL_HALF_WIDTH[n.type]) for n in scene.nodes if n.type != NodeType.JUNCTION]
    out: dict[str, tuple[float, float, str]] = {}
    for p in scene.pipes:
        segs = sorted(
            _seg_iter(p.route),
            key=lambda s: -(abs(s[1][0] - s[0][0]) + abs(s[1][1] - s[0][1])),
        )
        placed = None
        for a, b in segs:
            length = abs(b[0] - a[0]) + abs(b[1] - a[1])
            if length < 40:
                continue
            ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
            d = "E" if ux > 0 else "W" if ux < 0 else "S" if uy > 0 else "N"
            mid = length / 2
            cands = sorted(range(18, int(length) - 17, 2), key=lambda t: abs(t - mid))
            for t in cands:
                tip = (a[0] + ux * (t + ARROW_LEN / 2), a[1] + uy * (t + ARROW_LEN / 2))
                tail = (tip[0] - ux * ARROW_LEN, tip[1] - uy * ARROW_LEN)
                ok = (
                    all(abs(tip[0] - q[0]) + abs(tip[1] - q[1]) >= 30 for q in avoid)
                    and all(abs(tail[0] - q[0]) + abs(tail[1] - q[1]) >= 30 for q in avoid)
                    and all(max(abs(tip[0] - c[0]) - hw, abs(tip[1] - c[1]) - 22) >= 14 for c, hw in symbols)
                    and all(max(abs(tip[0] - c[0]) - hw, abs(tip[1] - c[1]) - 22) >= 6 for c, hw in symbols)
                )
                if ok:
                    placed = (round(a[0] + ux * t, 2), round(a[1] + uy * t, 2), d)
                    break
            if placed:
                break
        if placed is None:
            raise RenderError(f"no arrow placement for {p.id}")
        out[p.id] = placed
    return out


def _arrow(cx, cy, d, color) -> Polygon:
    dx, dy = {"E": (1, 0), "W": (-1, 0), "S": (0, 1), "N": (0, -1)}[d]
    x, y = cx + dx * ARROW_LEN / 2, cy + dy * ARROW_LEN / 2  # tip
    if d == "E":
        pts = ((x, y), (x - ARROW_LEN, y - ARROW_HALF), (x - ARROW_LEN, y + ARROW_HALF))
    elif d == "W":
        pts = ((x, y), (x + ARROW_LEN, y - ARROW_HALF), (x + ARROW_LEN, y + ARROW_HALF))
    elif d == "S":
        pts = ((x, y), (x - ARROW_HALF, y - ARROW_LEN), (x + ARROW_HALF, y - ARROW_LEN))
    else:
        pts = ((x, y), (x - ARROW_HALF, y + ARROW_LEN), (x + ARROW_HALF, y + ARROW_LEN))
    return Polygon(pts, fill=color, stroke=None)


def tank_symbol(x, y, s) -> list[Prim]:
    hw = SYMBOL_HALF_WIDTH[NodeType.TANK]
    return [Rect(x - hw, y - 22, x + hw, y + 22, fill=s["bg"], stroke=s["ink"], width=3, rx=8)]


def valve_symbol(x, y, closed: bool, s) -> list[Prim]:
    hw = SYMBOL_HALF_WIDTH[NodeType.VALVE]
    fill = s["ink"] if closed else s["bg"]
    return [
        Polygon(((x - hw, y - 12), (x - hw, y + 12), (x, y)), fill=fill, stroke=s["ink"], width=2.5),
        Polygon(((x + hw, y - 12), (x + hw, y + 12), (x, y)), fill=fill, stroke=s["ink"], width=2.5),
    ]


def pump_symbol(x, y, running: bool, s) -> list[Prim]:
    r = SYMBOL_HALF_WIDTH[NodeType.PUMP]
    items: list[Prim] = [Circle((x, y), r, fill=s["bg"], stroke=s["ink"], width=2.5)]
    if running:
        items.append(Polygon(((x + 10, y), (x - 6, y - 9), (x - 6, y + 9)), fill=s["ink"], stroke=None))
    else:
        k = r * 0.68
        items.append(Polyline(((x - k, y - k), (x + k, y + k)), width=2.5, color=s["ink"]))
        items.append(Polyline(((x - k, y + k), (x + k, y - k)), width=2.5, color=s["ink"]))
    return items


# --- Directional Shortcut Challenge (ADR-010): symbols for orient W/N/S. Frozen scenes (orient None/E) never use these.
def _rot(dx: float, dy: float, d: str) -> tuple[float, float]:
    """Rotate an offset given for an east-facing symbol so that it faces direction d."""
    return {"E": (dx, dy), "W": (-dx, -dy), "S": (-dy, dx), "N": (dy, -dx)}[d]


def valve_symbol_v(x, y, closed: bool, s) -> list[Prim]:
    """Bow-tie with a vertical flow axis: triangles above and below, apex at the centre."""
    hh = SYMBOL_HALF_WIDTH[NodeType.VALVE]
    fill = s["ink"] if closed else s["bg"]
    return [
        Polygon(((x - 12, y - hh), (x + 12, y - hh), (x, y)), fill=fill, stroke=s["ink"], width=2.5),
        Polygon(((x - 12, y + hh), (x + 12, y + hh), (x, y)), fill=fill, stroke=s["ink"], width=2.5),
    ]


def pump_symbol_oriented(x, y, running: bool, d: str, s) -> list[Prim]:
    """Pump whose running-state triangle points along the pump's own flow direction d."""
    if not running or d == "E":
        return pump_symbol(x, y, running, s)
    r = SYMBOL_HALF_WIDTH[NodeType.PUMP]
    tri = tuple((x + ox, y + oy) for ox, oy in (_rot(10, 0, d), _rot(-6, -9, d), _rot(-6, 9, d)))
    return [
        Circle((x, y), r, fill=s["bg"], stroke=s["ink"], width=2.5),
        Polygon(tri, fill=s["ink"], stroke=None),
    ]


def side_label_x(n_type: NodeType, x: float, text: str) -> float:
    """Centre x of an upright label placed to the right of a vertical-flow symbol."""
    return x + SYMBOL_HALF_ACROSS_V[n_type] + 8 + 0.64 * LABEL_PX * len(text) / 2


def build_display_list(scene: Scene, style: str | None = None) -> DisplayList:
    s = STYLES[style or scene.render.style]
    w, h = scene.render.canvas
    groups: list[Group] = []
    arrows = arrow_positions(scene)
    for p in scene.pipes:
        # canonical point order: route order is not semantic (arrowheads carry direction), so a reversed
        # pipe must rasterise to identical pixels apart from its arrowhead
        pts = p.route if tuple(p.route[0]) <= tuple(p.route[-1]) else list(reversed(p.route))
        groups.append(Group([Polyline(tuple((float(x), float(y)) for x, y in pts), PIPE_W, s["pipe"])]))
    for p in scene.pipes:
        cx, cy, d = arrows[p.id]
        groups.append(Group([_arrow(cx, cy, d, s["pipe"])]))
    for d in scene.distractors:
        bx, by = d.pos
        items: list[Prim | Group] = [Circle((bx, by), 26, fill=s["bg"], stroke=s["muted"], width=2)]
        if d.signal_to:
            items.append(
                Polyline(
                    ((bx, by + 26), (float(d.signal_to[0]), float(d.signal_to[1]))), 2, s["muted"], (6, 5)
                )
            )
        items.append(Text(bx, by, d.label, 14, s["muted"]))
        groups.append(Group(items))
    for n in scene.nodes:
        x, y = n.pos
        if n.type == NodeType.JUNCTION:
            groups.append(Group([Circle((x, y), JUNCTION_R, fill=s["pipe"], stroke=None)]))
            continue
        if n.orient in ("W", "N", "S"):  # challenge only (ADR-010)
            if n.type == NodeType.TANK:
                sym = tank_symbol(x, y, s)
            elif n.type == NodeType.VALVE:
                closed = n.state == State.CLOSED
                sym = valve_symbol(x, y, closed, s) if n.orient == "W" else valve_symbol_v(x, y, closed, s)
            else:
                sym = pump_symbol_oriented(x, y, n.state == State.RUNNING, n.orient, s)
            if n.orient == "W":
                lx, ly = float(x), float(y + {NodeType.TANK: 40, NodeType.VALVE: 30}.get(n.type, 32))
            else:
                lx, ly = side_label_x(n.type, x, n.label or ""), float(y)
            groups.append(Group([*sym, Text(lx, ly, n.label or "", LABEL_PX, s["label"], bold=True)]))
            continue
        if n.type == NodeType.TANK:
            sym = tank_symbol(x, y, s)
            ly = y + 40
        elif n.type == NodeType.VALVE:
            sym = valve_symbol(x, y, n.state == State.CLOSED, s)
            ly = y + 30
        else:
            sym = pump_symbol(x, y, n.state == State.RUNNING, s)
            ly = y + 32
        groups.append(Group([*sym, Text(x, ly, n.label or "", LABEL_PX, s["label"], bold=True)]))
    groups.append(legend(scene, s))
    return DisplayList(w, h, s["bg"], groups)


def legend(scene: Scene, s) -> Group:
    w, h = scene.render.canvas
    top = h - scene.render.legend_height
    items: list[Prim | Group] = [Polyline(((10.0, top + 6.0), (w - 10.0, top + 6.0)), 1.5, s["muted"])]
    row1 = top + 40
    row2 = top + 88
    tx = 14  # legend text size
    x = 40
    items.append(Rect(x - 6, row1 - 12, x + 26, row1 + 12, s["bg"], s["ink"], 2.5, 5))
    items.append(Text(x + 70, row1, "Tank", tx, s["ink"]))
    x = 170
    items += [
        Polygon(((x - 12, row1 - 8), (x - 12, row1 + 8), (x, row1)), s["bg"], s["ink"], 2),
        Polygon(((x + 12, row1 - 8), (x + 12, row1 + 8), (x, row1)), s["bg"], s["ink"], 2),
    ]
    items.append(Text(x + 70, row1, "Valve: open", tx, s["ink"]))
    x = 340
    items += [
        Polygon(((x - 12, row1 - 8), (x - 12, row1 + 8), (x, row1)), s["ink"], s["ink"], 2),
        Polygon(((x + 12, row1 - 8), (x + 12, row1 + 8), (x, row1)), s["ink"], s["ink"], 2),
    ]
    items.append(Text(x + 76, row1, "Valve: closed", tx, s["ink"]))
    x = 520
    items += [
        Circle((x, row1), 12, s["bg"], s["ink"], 2),
        Polygon(((x + 7, row1), (x - 4, row1 - 6), (x - 4, row1 + 6)), s["ink"], None),
    ]
    items.append(Text(x + 80, row1, "Pump: running", tx, s["ink"]))
    x = 710
    items += [
        Circle((x, row1), 12, s["bg"], s["ink"], 2),
        Polyline(((x - 8, row1 - 8), (x + 8, row1 + 8)), 2, s["ink"]),
        Polyline(((x - 8, row1 + 8), (x + 8, row1 - 8)), 2, s["ink"]),
    ]
    items.append(Text(x + 80, row1, "Pump: stopped", tx, s["ink"]))
    x = 900
    items += [
        Polyline(((x - 20, row1), (x + 20, row1)), 2.5, s["pipe"]),
        Polygon(((x + 8, row1), (x - 4, row1 - 6), (x - 4, row1 + 6)), s["pipe"], None),
    ]
    items.append(Text(x + 80, row1, "Flow direction", tx, s["ink"]))
    x = 60
    items += [
        Polyline(((x - 20, row2), (x + 20, row2)), 2.5, s["pipe"]),
        Polyline(((x, row2 - 20), (x, row2)), 2.5, s["pipe"]),
        Circle((x, row2), 5, s["pipe"], None),
    ]
    items.append(Text(x + 140, row2, "Junction dot: pipes connected", tx, s["ink"]))
    x = 400
    items += [
        Polyline(((x - 20, row2), (x + 20, row2)), 2.5, s["pipe"]),
        Polyline(((x, row2 - 20), (x, row2 + 20)), 2.5, s["pipe"]),
    ]
    items.append(Text(x + 160, row2, "Crossing, no dot: NOT connected", tx, s["ink"]))
    x = 770
    items += [Polyline(((x - 22, row2), (x + 22, row2)), 2, s["muted"], (6, 5))]
    items.append(Text(x + 120, row2, "Signal line (not a pipe)", tx, s["ink"]))
    items.append(Text(w - 160, row2, "Closed/stopped blocks flow", tx, s["ink"]))
    return Group(items)
