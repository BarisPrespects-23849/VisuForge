"""Geometry validation on the emitted SVG (artifact-level; independent of the router's bookkeeping)."""

from __future__ import annotations

import math
import xml.etree.ElementTree as ET

from visuforge.reconstruct import NS, ReconGraph, ReconstructionError, reconstruct_svg

MIN_EDGE_MARGIN = 6
MIN_PARALLEL_GAP = 16
CROSS_CLEAR_BEND = 18
CROSS_CLEAR_DOT = 30
CROSS_CLEAR_SYMBOL = 14
CROSS_CLEAR_CROSS = 30
LABEL_MIN_PX = 16


def _pts(s: str):
    return [tuple(float(v) for v in t.split(",")) for t in s.split()]


def _text_box(el) -> tuple[float, float, float, float]:
    size = float(el.get("font-size"))
    w = 0.64 * size * len(el.text or "")
    x, y = float(el.get("x")), float(el.get("y"))
    return (x - w / 2, y - size / 2, x + w / 2, y + size / 2)


def _seg_box_dist(a, b, box) -> float:
    """Distance from an axis-aligned segment to an axis-aligned box (0 if intersecting)."""
    x0, y0, x1, y1 = box
    sx0, sx1 = min(a[0], b[0]), max(a[0], b[0])
    sy0, sy1 = min(a[1], b[1]), max(a[1], b[1])
    dx = max(x0 - sx1, sx0 - x1, 0)
    dy = max(y0 - sy1, sy0 - y1, 0)
    return math.hypot(dx, dy)


def check_svg(svg_text: str) -> tuple[list[str], ReconGraph | None]:
    issues: list[str] = []
    try:
        rg = reconstruct_svg(svg_text)
    except ReconstructionError as e:
        return [f"reconstruction: {e}"], None
    root = ET.fromstring(svg_text)
    W, _H = rg.width, rg.height
    groups = [g for g in root if g.tag == NS + "g"]
    pipes, texts, symbol_boxes = [], [], []
    for gi, g in enumerate(groups):
        kids = list(g)
        ys = [float(k.get("y") or k.get("cy") or 0) for k in kids if k.get("y") or k.get("cy")]
        ys += [p[1] for k in kids if k.get("points") for p in _pts(k.get("points"))]
        if ys and min(ys) >= rg.diagram_bottom - 1:
            continue
        for k in kids:
            tag = k.tag.replace(NS, "")
            if tag == "polyline" and k.get("stroke-dasharray") is None and len(kids) == 1:
                pipes.append((gi, _pts(k.get("points"))))
            if tag == "text":
                texts.append((gi, k.text, _text_box(k), float(k.get("font-size"))))
    for n in rg.nodes.values():
        if n.kind != "junction":
            symbol_boxes.append((n.key, n.bbox))

    # 1. everything inside the canvas, above the legend
    for _, label, (x0, y0, x1, y1), size in texts:
        if x0 < MIN_EDGE_MARGIN or y0 < MIN_EDGE_MARGIN or x1 > W - MIN_EDGE_MARGIN or y1 > rg.diagram_bottom:
            issues.append(f"clipped/out-of-area label {label}")
        if label and size < LABEL_MIN_PX and label.split("-")[0] in ("TK", "XV", "P"):
            issues.append(f"label {label} below minimum size")
    for _, route in pipes:
        for x, y in route:
            if not (
                MIN_EDGE_MARGIN <= x <= W - MIN_EDGE_MARGIN and MIN_EDGE_MARGIN <= y <= rg.diagram_bottom
            ):
                issues.append(f"pipe point out of area {(x, y)}")
    for key, (x0, y0, x1, y1) in symbol_boxes:
        if x0 < MIN_EDGE_MARGIN or y0 < MIN_EDGE_MARGIN or x1 > W - MIN_EDGE_MARGIN or y1 > rg.diagram_bottom:
            issues.append(f"clipped symbol {key}")

    # 2. labels do not overlap each other, symbols or pipes
    for i, (_gi, la, ba, _) in enumerate(texts):
        for _gj, lb, bb, _ in texts[i + 1 :]:
            if _overlap(ba, bb):
                issues.append(f"label overlap {la}/{lb}")
        for key, sb in symbol_boxes:
            if key != la and _overlap(ba, sb):
                issues.append(f"label {la} overlaps symbol {key}")
        for _, route in pipes:
            for a, b in zip(route, route[1:], strict=False):
                if _seg_box_dist(a, b, ba) < 2:
                    issues.append(f"pipe crosses label {la}")
                    break

    # 3. pipes do not run through foreign symbols
    for _, route in pipes:
        ends = {route[0], route[-1]}
        for a, b in zip(route, route[1:], strict=False):
            for key, sb in symbol_boxes:
                inner = (sb[0] + 1, sb[1] + 1, sb[2] - 1, sb[3] - 1)
                if _seg_box_dist(a, b, inner) == 0 and not (a in ends or b in ends):
                    issues.append(f"pipe passes through symbol {key}")

    # 4. parallel clearance between distinct pipes
    segs = [(pi, a, b) for pi, (_, r) in enumerate(pipes) for a, b in zip(r, r[1:], strict=False)]
    for i in range(len(segs)):
        pi, a, b = segs[i]
        for pj, c, d in segs[i + 1 :]:
            if pi == pj:
                continue
            if a[1] == b[1] and c[1] == d[1]:
                ov = min(max(a[0], b[0]), max(c[0], d[0])) - max(min(a[0], b[0]), min(c[0], d[0]))
                gap = abs(a[1] - c[1])
            elif a[0] == b[0] and c[0] == d[0]:
                ov = min(max(a[1], b[1]), max(c[1], d[1])) - max(min(a[1], b[1]), min(c[1], d[1]))
                gap = abs(a[0] - c[0])
            else:
                continue
            if ov > 0 and 0 < gap < MIN_PARALLEL_GAP:
                issues.append(f"parallel pipes {gap:.0f}px apart")

    # 4b. collinear near-miss: a segment of one pipe pointing at a segment of an unrelated pipe on the same line
    #     with a short gap reads as a connection (audit F1). Flag gaps <= 2 lattice cells with no symbol between.
    for i in range(len(segs)):
        pi, a, b = segs[i]
        for pj, c, d in segs[i + 1 :]:
            if pi == pj:
                continue
            if a[1] == b[1] == c[1] == d[1]:
                lo1, hi1 = sorted((a[0], b[0]))
                lo2, hi2 = sorted((c[0], d[0]))
                gap = max(lo2 - hi1, lo1 - hi2)
                mid = ((min(hi1, hi2) + max(lo1, lo2)) / 2, a[1])
            elif a[0] == b[0] == c[0] == d[0]:
                lo1, hi1 = sorted((a[1], b[1]))
                lo2, hi2 = sorted((c[1], d[1]))
                gap = max(lo2 - hi1, lo1 - hi2)
                mid = (a[0], (min(hi1, hi2) + max(lo1, lo2)) / 2)
            else:
                continue
            if 0 < gap <= 40 and not any(_seg_box_dist(mid, mid, sb) < 1 for _, sb in symbol_boxes):
                issues.append(f"collinear near-miss between pipes ({gap:.0f}px gap at {mid})")

    # 4c. a pipe must not pass through or graze an unrelated junction dot (audit F2)
    for _, route in pipes:
        ends = (route[0], route[-1])
        for d in [n.center for n in rg.nodes.values() if n.kind == "junction"]:
            if any(math.dist(d, e) <= 3 for e in ends):
                continue
            for a, b in zip(route, route[1:], strict=False):
                if _seg_box_dist(a, b, (d[0], d[1], d[0], d[1])) < 12:
                    issues.append(f"pipe passes within 12px of an unrelated junction dot at {d}")
                    break

    # 5. crossings are clean: away from bends/endpoints, dots, symbols and each other
    bends = [p for _, r in pipes for p in r]
    dots = [n.center for n in rg.nodes.values() if n.kind == "junction"]
    for k, c in enumerate(rg.crossings):
        if any(math.dist(c, p) < CROSS_CLEAR_BEND for p in bends):
            issues.append(f"crossing {c} too close to a bend or pipe end")
        if any(math.dist(c, d) < CROSS_CLEAR_DOT for d in dots):
            issues.append(f"crossing {c} too close to a junction dot")
        for _, sb in symbol_boxes:
            if _seg_box_dist(c, c, sb) < CROSS_CLEAR_SYMBOL:
                issues.append(f"crossing {c} too close to a symbol")
        for c2 in rg.crossings[k + 1 :]:
            if math.dist(c, c2) < CROSS_CLEAR_CROSS:
                issues.append(f"crossings {c} and {c2} too close")
    return sorted(set(issues)), rg


def _overlap(a, b) -> bool:
    return not (a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1])
