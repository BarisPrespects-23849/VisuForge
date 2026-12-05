"""Pixel probes on the PNG — the artifact models actually see.

Probe locations come from the SVG reconstruction (not from the Scene), and expectations are
stated in terms of visible evidence: dots are dark discs, crossings have no disc, closed valves
are filled, running pumps show a triangle, stopped pumps show an X, labels have contrast.
"""

from __future__ import annotations

import io
import math

import numpy as np
from PIL import Image

from visuforge.reconstruct import ReconGraph

DARK = 0.45  # luminance threshold for "ink"


def load_png(data: bytes) -> tuple[np.ndarray, dict]:
    img = Image.open(io.BytesIO(data))
    info = dict(img.info)
    arr = np.asarray(img.convert("RGB"), dtype=np.float32) / 255.0
    lum = 0.2126 * arr[..., 0] + 0.7152 * arr[..., 1] + 0.0722 * arr[..., 2]
    return lum, {"mode": img.mode, "size": img.size, "info": info, "format": img.format}


def _sample(lum: np.ndarray, x: float, y: float) -> float:
    xi, yi = int(round(x)), int(round(y))
    if not (0 <= yi < lum.shape[0] and 0 <= xi < lum.shape[1]):
        return 1.0
    return float(lum[yi, xi])


def _dark_frac(lum, pts) -> float:
    return sum(_sample(lum, x, y) < DARK for x, y in pts) / len(pts)


def contrast_ratio(l1: float, l2: float) -> float:
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def check_png(data: bytes, rg: ReconGraph, expected_size: tuple[int, int]) -> list[str]:
    issues: list[str] = []
    lum, meta = load_png(data)
    if meta["format"] != "PNG":
        issues.append("not a PNG")
    if tuple(meta["size"]) != tuple(expected_size):
        issues.append(f"size {meta['size']} != {expected_size}")
    if meta["mode"] != "RGB":
        issues.append(f"mode {meta['mode']}")
    leaked = {k: v for k, v in meta["info"].items() if k not in ("dpi",)}
    if leaked:
        issues.append(f"PNG carries metadata chunks: {sorted(leaked)}")
    bg = float(np.median(lum))

    for n in rg.nodes.values():
        cx, cy = n.center
        if n.kind == "junction":
            disc = [(cx + dx, cy + dy) for dx in (-3, 0, 3) for dy in (-3, 0, 3)]
            if _dark_frac(lum, disc) < 0.9:
                issues.append(f"junction dot not visible at {n.key}")
        elif n.kind == "valve":
            x0, y0, x1, y1 = n.bbox
            if y1 - y0 > x1 - x0:  # vertical bow-tie (rotated layouts): triangles above and below the apex
                inside = [(cx + dx, cy + sy * dy) for sy in (-1, 1) for dy in (9, 12) for dx in (-2, 0, 2)]
            else:
                inside = [(cx + sx * dx, cy + dy) for sx in (-1, 1) for dx in (9, 12) for dy in (-2, 0, 2)]
            frac = _dark_frac(lum, inside)
            if n.state == "closed" and frac < 0.8:
                issues.append(f"closed valve {n.key} not visibly filled ({frac:.2f})")
            if n.state == "open" and frac > 0.2:
                issues.append(f"open valve {n.key} appears filled ({frac:.2f})")
        elif n.kind == "pump":
            tri = [(cx + dx, cy + dy) for dx in (-3, 0, 3) for dy in (-2, 0, 2)]
            xpts = [(cx + s * d, cy + t * d) for d in (6, 9) for s in (-1, 1) for t in (-1, 1)]
            if n.state == "running" and _dark_frac(lum, tri) < 0.8:
                issues.append(f"running pump {n.key} triangle not visible")
            if n.state == "stopped" and _dark_frac(lum, xpts) < 0.75:
                issues.append(f"stopped pump {n.key} X not visible")
            if n.state == "stopped" and _dark_frac(lum, [(cx + 4, cy - 6), (cx - 6, cy + 3)]) > 0.5:
                issues.append(f"stopped pump {n.key} looks like it has a triangle")
        if n.kind != "junction":
            x0, y0, x1, y1 = n.bbox
            if n.label_at is not None and n.label_at[1] < y1:
                # label beside the symbol (rotated layouts): probe around where the text is drawn
                lx, ly = n.label_at
                half = 0.64 * 18 * len(n.key) / 2
                band = lum[int(ly - 10) : int(ly + 10), int(lx - half) : int(lx + half)]
            else:
                # label sits under the symbol: darkest pixel in the label band vs background
                band = lum[int(y1 + 4) : int(y1 + 30), int(x0 - 10) : int(x1 + 10)]
            if band.size == 0 or contrast_ratio(float(band.min()), bg) < 4.5:
                issues.append(f"label for {n.key} has insufficient contrast")

    for c in rg.crossings:
        cx, cy = c
        diag = [(cx + sx * 5, cy + sy * 5) for sx in (-1, 1) for sy in (-1, 1)]
        if _dark_frac(lum, diag) > 0:
            issues.append(f"crossing at {c} has a dot-like blob")
        ring = [
            (cx + 12 * math.cos(a), cy + 12 * math.sin(a))
            for a in np.linspace(0, 2 * math.pi, 32, endpoint=False)
        ]
        if _dark_frac(lum, ring) > 0.3:
            issues.append(f"crossing at {c} is cluttered")
    return issues


def pixel_diff_bbox(a: bytes, b: bytes, thresh: float = 0.08) -> tuple[int, int, int, int] | None:
    la, _ = load_png(a)
    lb, _ = load_png(b)
    if la.shape != lb.shape:
        return (0, 0, la.shape[1], la.shape[0])
    ys, xs = np.nonzero(np.abs(la - lb) > thresh)
    if len(xs) == 0:
        return None
    return int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())
