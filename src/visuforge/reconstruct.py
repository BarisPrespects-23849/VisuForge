"""Rebuild the logical graph from an emitted SVG file using geometry only.

This module deliberately knows nothing about the Scene model: it reads the drawing the way a
careful human would read it with the legend in hand (symbol shapes, fills, dots, arrowheads,
line endpoints). It must not import visuforge.scene, visuforge.generate or visuforge.solvers.
"""

from __future__ import annotations

import math
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

NS = "{http://www.w3.org/2000/svg}"
TOL = 2.5


class ReconstructionError(Exception):
    pass


@dataclass
class RNode:
    key: str
    kind: str  # tank | valve | pump | junction
    state: str | None
    center: tuple[float, float]
    bbox: tuple[float, float, float, float]
    label_at: tuple[float, float] | None = None  # where the label text is drawn (None for junctions)


@dataclass
class ReconGraph:
    nodes: dict[str, RNode] = field(default_factory=dict)
    edges: set[tuple[str, str]] = field(default_factory=set)
    crossings: list[tuple[float, float]] = field(default_factory=list)
    instruments: list[str] = field(default_factory=list)
    width: int = 0
    height: int = 0
    diagram_bottom: float = 0.0


def _pts(s: str) -> list[tuple[float, float]]:
    out = []
    for tok in s.split():
        x, y = tok.split(",")
        out.append((float(x), float(y)))
    return out


def _lum(color: str) -> float:
    c = color.lstrip("#")
    r, g, b = (int(c[i : i + 2], 16) / 255 for i in (0, 2, 4))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _is_dark(fill: str | None) -> bool:
    return fill not in (None, "none") and _lum(fill) < 0.5


def _bbox(points) -> tuple[float, float, float, float]:
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def reconstruct_svg(svg_text: str) -> ReconGraph:
    root = ET.fromstring(svg_text)
    rg = ReconGraph(width=int(float(root.get("width", 0))), height=int(float(root.get("height", 0))))
    groups = [el for el in root if el.tag == NS + "g"]
    pipes: list[list[tuple[float, float]]] = []
    arrows: list[list[tuple[float, float]]] = []
    rg.diagram_bottom = float(rg.height)
    for g in groups:
        kids = list(g)
        tags = [k.tag.replace(NS, "") for k in kids]
        # legend: introduced by a full-width horizontal rule
        if tags and tags[0] == "polyline":
            p = _pts(kids[0].get("points", ""))
            if len(p) == 2 and p[0][1] == p[1][1] and abs(p[1][0] - p[0][0]) > 0.8 * rg.width:
                rg.diagram_bottom = p[0][1]
                continue
    for g in groups:
        kids = list(g)
        tags = [k.tag.replace(NS, "") for k in kids]
        texts = [k.text or "" for k in kids if k.tag == NS + "text"]
        ys = []
        for k in kids:
            for attr in ("cy", "y"):
                if k.get(attr) is not None:
                    ys.append(float(k.get(attr)))
            if k.get("points"):
                ys += [p[1] for p in _pts(k.get("points"))]
        if ys and min(ys) >= rg.diagram_bottom - 1:
            continue  # legend content
        if tags == ["polyline"] and kids[0].get("stroke-dasharray") is None:
            pipes.append(_pts(kids[0].get("points", "")))
        elif tags == ["polygon"] and kids[0].get("stroke") in (None, "none"):
            arrows.append(_pts(kids[0].get("points", "")))
        elif tags == ["circle"] and _is_dark(kids[0].get("fill")) and float(kids[0].get("r")) < 10:
            cx, cy = float(kids[0].get("cx")), float(kids[0].get("cy"))
            key = f"J@{int(round(cx))},{int(round(cy))}"
            r = float(kids[0].get("r"))
            rg.nodes[key] = RNode(key, "junction", None, (cx, cy), (cx - r, cy - r, cx + r, cy + r))
        elif tags == ["rect", "text"]:
            x, y = float(kids[0].get("x")), float(kids[0].get("y"))
            w, h = float(kids[0].get("width")), float(kids[0].get("height"))
            _add(rg, texts[0], "tank", None, (x + w / 2, y + h / 2), (x, y, x + w, y + h), _text_xy(kids))
        elif tags == ["polygon", "polygon", "text"]:
            t1, t2 = _pts(kids[0].get("points")), _pts(kids[1].get("points"))
            apex = set(t1) & set(t2)
            if len(apex) != 1:
                raise ReconstructionError("valve triangles do not share an apex")
            fills = [_is_dark(k.get("fill")) for k in kids[:2]]
            if fills[0] != fills[1]:
                raise ReconstructionError(f"valve {texts[0]} has inconsistent fill")
            state = "closed" if fills[0] else "open"
            _add(rg, texts[0], "valve", state, next(iter(apex)), _bbox(t1 + t2), _text_xy(kids))
        elif (
            tags[0] == "circle"
            and tags[-1] == "text"
            and "polyline" in tags
            and any(k.get("stroke-dasharray") for k in kids)
        ):
            rg.instruments.append(texts[0])
        elif tags in (["circle", "polygon", "text"], ["circle", "polyline", "polyline", "text"]):
            c = kids[0]
            cx, cy, r = float(c.get("cx")), float(c.get("cy")), float(c.get("r"))
            state = "running" if tags[1] == "polygon" else "stopped"
            _add(rg, texts[0], "pump", state, (cx, cy), (cx - r, cy - r, cx + r, cy + r), _text_xy(kids))
        elif tags == ["rect"] and g is groups[0]:
            continue
        else:
            raise ReconstructionError(f"unrecognised group {tags}")

    # connect pipes to symbols
    pipe_ends: list[tuple[str, str, list[tuple[float, float]]]] = []
    for route in pipes:
        a = _attach(rg, route[0])
        b = _attach(rg, route[-1])
        pipe_ends.append((a, b, route))

    # arrowheads decide direction
    owner: dict[int, int] = {}
    for ai, tri in enumerate(arrows):
        tip = _tip(tri)
        hits = [pi for pi, (_, _, r) in enumerate(pipe_ends) if _on_polyline(tip, r)]
        if len(hits) != 1:
            raise ReconstructionError(f"arrowhead at {tip} lies on {len(hits)} pipes")
        if hits[0] in owner:
            raise ReconstructionError("pipe has more than one arrowhead")
        owner[hits[0]] = ai
    for pi, (a, b, route) in enumerate(pipe_ends):
        if pi not in owner:
            raise ReconstructionError(f"pipe {a}-{b} has no arrowhead")
        tri = arrows[owner[pi]]
        tip = _tip(tri)
        base = [p for p in tri if p != tip]
        bx, by = (base[0][0] + base[1][0]) / 2, (base[0][1] + base[1][1]) / 2
        dvec = (tip[0] - bx, tip[1] - by)
        seg = _segment_of(tip, route)
        svec = (route[seg + 1][0] - route[seg][0], route[seg + 1][1] - route[seg][1])
        forward = dvec[0] * svec[0] + dvec[1] * svec[1] > 0
        rg.edges.add((a, b) if forward else (b, a))

    # crossings: interior intersections of pipes, which must not coincide with any dot
    segs = [list(zip(r, r[1:], strict=False)) for _, _, r in pipe_ends]
    junctions = [n.center for n in rg.nodes.values() if n.kind == "junction"]
    for i, j in ((a, b) for a in range(len(segs)) for b in range(a + 1, len(segs))):
        for s1 in segs[i]:
            for s2 in segs[j]:
                p = _intersect(s1, s2)
                if p is None:
                    continue
                ends_i = {pipe_ends[i][2][0], pipe_ends[i][2][-1]}
                ends_j = {pipe_ends[j][2][0], pipe_ends[j][2][-1]}
                shared = [
                    q
                    for q in junctions
                    if any(math.dist(q, e) <= TOL for e in ends_i)
                    and any(math.dist(q, e) <= TOL for e in ends_j)
                ]
                if any(math.dist(p, q) < 12 for q in shared):
                    continue  # both pipes end at this junction: a joint, not a crossing
                rg.crossings.append(p)
    return rg


def _text_xy(kids) -> tuple[float, float] | None:
    for k in kids:
        if k.tag == NS + "text":
            return float(k.get("x")), float(k.get("y"))
    return None


def _add(rg: ReconGraph, label: str, kind: str, state, center, bbox, label_at=None) -> None:
    if label in rg.nodes:
        raise ReconstructionError(f"duplicate label {label}")
    rg.nodes[label] = RNode(label, kind, state, center, bbox, label_at)


def _attach(rg: ReconGraph, p: tuple[float, float]) -> str:
    hits = []
    for n in rg.nodes.values():
        if n.kind == "junction":
            if math.dist(p, n.center) <= TOL:
                hits.append(n.key)
        else:
            x0, y0, x1, y1 = n.bbox
            on_side = (abs(p[0] - x0) <= TOL or abs(p[0] - x1) <= TOL) and y0 - TOL <= p[1] <= y1 + TOL
            # vertical flow axis (rotated layouts): a pipe may also end on the top or bottom side
            on_top_bottom = (abs(p[1] - y0) <= TOL or abs(p[1] - y1) <= TOL) and x0 - TOL <= p[0] <= x1 + TOL
            if on_side or on_top_bottom:
                hits.append(n.key)
    if len(hits) != 1:
        raise ReconstructionError(f"pipe endpoint {p} touches {len(hits)} symbols")
    return hits[0]


def _tip(tri):
    # the tip is the vertex opposite the shortest side (isosceles arrowhead)
    best = None
    for i in range(3):
        a, b = tri[(i + 1) % 3], tri[(i + 2) % 3]
        side = math.dist(a, b)
        if best is None or side < best[0]:
            best = (side, tri[i])
    return best[1]


def _on_polyline(p, route) -> bool:
    return _segment_of(p, route) >= 0


def _segment_of(p, route) -> int:
    for i, (a, b) in enumerate(zip(route, route[1:], strict=False)):
        if (
            min(a[0], b[0]) - 0.6 <= p[0] <= max(a[0], b[0]) + 0.6
            and min(a[1], b[1]) - 0.6 <= p[1] <= max(a[1], b[1]) + 0.6
        ):
            return i
    return -1


def _intersect(s1, s2):
    (a, b), (c, d) = s1, s2
    h1, h2 = a[1] == b[1], c[1] == d[1]
    if h1 == h2:
        # parallel: collinear overlap is an error (ambiguous drawing)
        if h1 and a[1] == c[1] and min(a[0], b[0]) < max(c[0], d[0]) and min(c[0], d[0]) < max(a[0], b[0]):
            raise ReconstructionError("collinear pipe overlap")
        if (
            not h1
            and a[0] == c[0]
            and min(a[1], b[1]) < max(c[1], d[1])
            and min(c[1], d[1]) < max(a[1], b[1])
        ):
            raise ReconstructionError("collinear pipe overlap")
        return None
    hs, vs = (s1, s2) if h1 else (s2, s1)
    y = hs[0][1]
    x = vs[0][0]
    if min(hs[0][0], hs[1][0]) <= x <= max(hs[0][0], hs[1][0]) and min(vs[0][1], vs[1][1]) <= y <= max(
        vs[0][1], vs[1][1]
    ):
        return (x, y)
    return None
