"""Rasterize a DisplayList with Pillow (2x supersampling, bundled font).

PNG is the artifact models see, so it is rendered directly from the same primitives as the SVG
and then checked independently by pixel probes (validate/pixels.py).
"""

from __future__ import annotations

import io
import math
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from visuforge.render.primitives import Circle, DisplayList, Group, Polygon, Polyline, Rect, Text

FONT_DIR = Path(__file__).resolve().parents[3] / "assets" / "fonts"
SS = 2  # supersampling factor


@lru_cache(maxsize=32)
def _font(size: int, bold: bool) -> ImageFont.FreeTypeFont:
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    # BASIC layout: Pillow otherwise switches to raqm where libfribidi is installed, which changes glyph pixels
    return ImageFont.truetype(str(FONT_DIR / name), size * SS, layout_engine=ImageFont.Layout.BASIC)


def _dashed(draw, pts, width, color, dash):
    on, off = dash
    for (x0, y0), (x1, y1) in zip(pts, pts[1:], strict=False):
        length = math.hypot(x1 - x0, y1 - y0)
        if length == 0:
            continue
        ux, uy = (x1 - x0) / length, (y1 - y0) / length
        t = 0.0
        while t < length:
            e = min(t + on, length)
            draw.line([(x0 + ux * t, y0 + uy * t), (x0 + ux * e, y0 + uy * e)], fill=color, width=width)
            t = e + off


def _draw(item, draw: ImageDraw.ImageDraw) -> None:
    if isinstance(item, Group):
        for it in item.items:
            _draw(it, draw)
        return
    if isinstance(item, Polyline):
        pts = [(x * SS, y * SS) for x, y in item.points]
        w = max(1, round(item.width * SS))
        if item.dash:
            _dashed(draw, pts, w, item.color, (item.dash[0] * SS, item.dash[1] * SS))
        else:
            draw.line(pts, fill=item.color, width=w, joint="curve")
            # square-off corners so orthogonal bends render as solid right angles
            for x, y in pts[1:-1]:
                r = w / 2
                draw.rectangle([x - r, y - r, x + r, y + r], fill=item.color)
    elif isinstance(item, Polygon):
        pts = [(x * SS, y * SS) for x, y in item.points]
        draw.polygon(
            pts,
            fill=item.fill,
            outline=item.stroke,
            width=max(1, round(item.width * SS)) if item.stroke else 1,
        )
    elif isinstance(item, Circle):
        cx, cy, r = item.center[0] * SS, item.center[1] * SS, item.r * SS
        draw.ellipse(
            [cx - r, cy - r, cx + r, cy + r],
            fill=item.fill,
            outline=item.stroke,
            width=max(1, round(item.width * SS)) if item.stroke else 0,
        )
    elif isinstance(item, Rect):
        draw.rounded_rectangle(
            [item.x0 * SS, item.y0 * SS, item.x1 * SS, item.y1 * SS],
            radius=item.rx * SS,
            fill=item.fill,
            outline=item.stroke,
            width=max(1, round(item.width * SS)) if item.stroke else 0,
        )
    elif isinstance(item, Text):
        draw.text(
            (item.x * SS, item.y * SS),
            item.text,
            fill=item.color,
            font=_font(item.size, item.bold),
            anchor="mm",
        )
    else:  # pragma: no cover
        raise TypeError(type(item))


def rasterize(dl: DisplayList) -> Image.Image:
    img = Image.new("RGB", (dl.width * SS, dl.height * SS), dl.background)
    draw = ImageDraw.Draw(img)
    for g in dl.groups:
        _draw(g, draw)
    return img.resize((dl.width, dl.height), Image.Resampling.LANCZOS)


def pixel_sha256(png: bytes) -> str:
    """Platform-independent image identity: hash of the decoded pixels (mode, size, raw bytes).

    PNG *bytes* differ across platforms because Pillow wheels bundle different zlib builds (zlib-ng on macOS,
    zlib on Linux) even though the decoded pixels are identical (docs/audit/docker-reproducibility.md, R1).
    """
    import hashlib

    img = Image.open(io.BytesIO(png))
    img.load()
    h = hashlib.sha256(f"{img.mode}|{img.size[0]}x{img.size[1]}|".encode())
    h.update(img.tobytes())
    return h.hexdigest()


def png_bytes(img: Image.Image) -> bytes:
    """Encode without any text/metadata chunks (no answer leakage, deterministic bytes)."""
    buf = io.BytesIO()
    clean = Image.new("RGB", img.size)
    clean.paste(img)
    clean.save(buf, format="PNG", optimize=False, compress_level=9)
    return buf.getvalue()
