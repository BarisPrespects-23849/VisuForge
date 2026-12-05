"""Serialize a DisplayList to SVG. Emits geometry and paint only: no ids, classes or metadata."""

from __future__ import annotations

from xml.sax.saxutils import escape

from visuforge.render.primitives import Circle, DisplayList, Group, Polygon, Polyline, Rect, Text


def _f(v: float) -> str:
    return f"{v:.1f}".rstrip("0").rstrip(".")


def _paint(fill, stroke, width) -> str:
    return f'fill="{fill or "none"}" stroke="{stroke or "none"}" stroke-width="{_f(width)}"'


def _emit(item, out: list[str], indent: str) -> None:
    if isinstance(item, Group):
        out.append(f"{indent}<g>")
        for it in item.items:
            _emit(it, out, indent + "  ")
        out.append(f"{indent}</g>")
    elif isinstance(item, Polyline):
        pts = " ".join(f"{_f(x)},{_f(y)}" for x, y in item.points)
        dash = f' stroke-dasharray="{item.dash[0]} {item.dash[1]}"' if item.dash else ""
        out.append(
            f'{indent}<polyline points="{pts}" fill="none" stroke="{item.color}" '
            f'stroke-width="{_f(item.width)}" stroke-linejoin="miter" stroke-linecap="butt"{dash}/>'
        )
    elif isinstance(item, Polygon):
        pts = " ".join(f"{_f(x)},{_f(y)}" for x, y in item.points)
        out.append(f'{indent}<polygon points="{pts}" {_paint(item.fill, item.stroke, item.width)}/>')
    elif isinstance(item, Circle):
        out.append(
            f'{indent}<circle cx="{_f(item.center[0])}" cy="{_f(item.center[1])}" r="{_f(item.r)}" '
            f"{_paint(item.fill, item.stroke, item.width)}/>"
        )
    elif isinstance(item, Rect):
        out.append(
            f'{indent}<rect x="{_f(item.x0)}" y="{_f(item.y0)}" width="{_f(item.x1 - item.x0)}" '
            f'height="{_f(item.y1 - item.y0)}" rx="{_f(item.rx)}" {_paint(item.fill, item.stroke, item.width)}/>'
        )
    elif isinstance(item, Text):
        weight = ' font-weight="bold"' if item.bold else ""
        out.append(
            f'{indent}<text x="{_f(item.x)}" y="{_f(item.y)}" font-family="DejaVu Sans" '
            f'font-size="{item.size}"{weight} fill="{item.color}" text-anchor="middle" '
            f'dominant-baseline="central">{escape(item.text)}</text>'
        )
    else:  # pragma: no cover
        raise TypeError(type(item))


def to_svg(dl: DisplayList) -> str:
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{dl.width}" height="{dl.height}" '
        f'viewBox="0 0 {dl.width} {dl.height}">',
        f'  <rect x="0" y="0" width="{dl.width}" height="{dl.height}" fill="{dl.background}"/>',
    ]
    for g in dl.groups:
        _emit(g, out, "  ")
    out.append("</svg>")
    return "\n".join(out) + "\n"
