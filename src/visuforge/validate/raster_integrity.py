"""Raster integrity: does each public PNG show what the published SVG says? (audit M3)

Answers are verified against the scene JSON (Solver A, Rust) and the SVG (Solver B), but models see the PNG,
which Pillow rasterises from the same display list as the SVG. This check closes that gap *independently of the
Pillow backend*: it re-renders the exported SVG with a different renderer (resvg, Rust, via the optional
``resvg-py`` wheel; text from the bundled DejaVu fonts only) and compares the two rasters as ink masks.

Comparison (structure-aware, tolerant of anti-aliasing and font hinting differences):

* a pixel is *ink* if its luminance is below ``INK``; a pixel is *ink-ish* if below ``FAINT``;
* ``missing`` ink: ink in the reference with no ink-ish PNG pixel within ``RADIUS`` px (Chebyshev);
* ``extra`` ink: ink in the PNG with no ink-ish reference pixel within ``RADIUS`` px;
* discrepant pixels are grouped into 8-connected components; a component of ``MIN_COMPONENT`` or more pixels
  is an issue.

The mask test catches shapes (pipes, arrowheads, fills, dots, glyph sets) but is deliberately blind to sub-glyph
differences such as ``6`` vs ``8``. Labels therefore get a second, OCR-free test: every SVG ``<text>`` that
contains a digit is classified among confusable alternatives (each one-digit substitution and every other
same-length label of the scene), all rendered by resvg at the same position. The PNG patch must be closer to
the expected text than to every alternative; distances are lightly blurred, and each 8 px column strip may shift
by up to 2 px horizontally and 1 px vertically, to absorb the renderers' different glyph advances and hinting.

Inputs are only the files a dataset publishes: ``private/tasks.jsonl`` (image -> scene id),
``private/svg/<scene>.svg`` and ``public/images/*.png``. This module must not import the display list, the SVG
writer or the rasteriser (``visuforge.render``), nor the Scene/generator (enforced by
``tests/unit/test_raster_integrity.py``). It does not change ``visuforge validate``.
"""

from __future__ import annotations

import io
import json
import xml.etree.ElementTree as ET
from collections import deque
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

FONT_DIR = Path(__file__).resolve().parents[3] / "assets" / "fonts"

INK = 0.35  # luminance below which a pixel is ink (strict side of the hysteresis)
FAINT = 0.65  # luminance below which a pixel counts as "some ink" (lenient side)
RADIUS = 1  # positional tolerance in px (Chebyshev) for anti-aliasing / hinting differences
MIN_COMPONENT = 4  # discrepant components of at least this many pixels are issues
BLUR = 3  # box-filter size applied before label template distances
STRIP = 8  # label patches are compared in column strips of this width ...
SHIFT_X, SHIFT_Y = 2, 1  # ... each strip may shift independently by up to this many px
_PAD = 48
_NS = "{http://www.w3.org/2000/svg}"

MISSING_DEPENDENCY = (
    "raster-check needs the optional independent SVG renderer 'resvg-py'. "
    "Install it with `uv sync --extra raster` (or `pip install resvg-py`)."
)


class RendererUnavailable(RuntimeError):
    pass


def renderer_version() -> str | None:
    try:
        from importlib.metadata import version

        import resvg_py  # noqa: F401

        return version("resvg_py")
    except Exception:  # ImportError, PackageNotFoundError
        return None


def _luminance(img: Image.Image) -> np.ndarray:
    a = np.asarray(img.convert("RGB"), dtype=np.float32) / 255.0
    return 0.2126 * a[..., 0] + 0.7152 * a[..., 1] + 0.0722 * a[..., 2]


def _resvg(svg_text: str) -> np.ndarray:
    try:
        import resvg_py
    except ImportError as e:
        raise RendererUnavailable(MISSING_DEPENDENCY) from e
    png = resvg_py.svg_to_bytes(svg_string=svg_text, skip_system_fonts=True, font_dirs=[str(FONT_DIR)])
    return _luminance(Image.open(io.BytesIO(bytes(png))))


@lru_cache(maxsize=4)
def render_reference(svg_text: str) -> np.ndarray:
    """Rasterise the SVG with resvg (bundled fonts only, no system fonts) and return its luminance.

    Cached for the fault matrix, which compares many faulted PNGs against one reference; callers must not
    mutate the returned array.
    """
    return _resvg(svg_text)


def _dilate(mask: np.ndarray, r: int) -> np.ndarray:
    """Binary dilation with a (2r+1)x(2r+1) square, without SciPy."""
    out = mask.copy()
    h, w = mask.shape
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            if dx == 0 and dy == 0:
                continue
            ys, yd = (slice(0, h - dy), slice(dy, h)) if dy >= 0 else (slice(-dy, h), slice(0, h + dy))
            xs, xd = (slice(0, w - dx), slice(dx, w)) if dx >= 0 else (slice(-dx, w), slice(0, w + dx))
            out[yd, xd] |= mask[ys, xs]
    return out


def _components(mask: np.ndarray) -> list[tuple[int, tuple[int, int, int, int]]]:
    """8-connected components of a sparse mask: (size, bbox x0,y0,x1,y1), largest first, deterministic."""
    ys, xs = np.nonzero(mask)
    todo = set(zip(ys.tolist(), xs.tolist(), strict=True))
    comps: list[tuple[int, tuple[int, int, int, int]]] = []
    for start in sorted(todo):
        if start not in todo:
            continue
        todo.discard(start)
        q = deque([start])
        n, y0, x0, y1, x1 = 0, start[0], start[1], start[0], start[1]
        while q:
            y, x = q.popleft()
            n += 1
            y0, y1, x0, x1 = min(y0, y), max(y1, y), min(x0, x), max(x1, x)
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    nb = (y + dy, x + dx)
                    if nb in todo:
                        todo.discard(nb)
                        q.append(nb)
        comps.append((n, (x0, y0, x1, y1)))
    comps.sort(key=lambda c: (-c[0], c[1]))
    return comps


def compare(
    ref: np.ndarray,
    png: np.ndarray,
    *,
    radius: int = RADIUS,
    min_component: int = MIN_COMPONENT,
) -> dict[str, Any]:
    """Compare two luminance rasters of the same drawing. Returns stats and issue strings."""
    if ref.shape != png.shape:
        return {
            "issues": [f"size {png.shape[1]}x{png.shape[0]} != SVG {ref.shape[1]}x{ref.shape[0]}"],
            "max_missing": None,
            "max_extra": None,
        }
    missing = (ref < INK) & ~_dilate(png < FAINT, radius)
    extra = (png < INK) & ~_dilate(ref < FAINT, radius)
    out: dict[str, Any] = {"issues": []}
    for kind, mask in (("missing", missing), ("extra", extra)):
        comps = _components(mask)
        out[f"max_{kind}"] = comps[0][0] if comps else 0
        out[f"{kind}_pixels"] = int(mask.sum())
        for size, (x0, y0, x1, y1) in comps:
            if size < min_component:
                break
            what = "ink in SVG absent from PNG" if kind == "missing" else "ink in PNG absent from SVG"
            out["issues"].append(f"{what}: {size} px at x {x0}-{x1}, y {y0}-{y1}")
    return out


# ------------------------------------------------------------------------------------------- labels
def _box(a: np.ndarray, k: int = BLUR) -> np.ndarray:
    """Mean filter over the last two axes (edge-padded, same shape)."""
    if k <= 1:
        return a
    p = k // 2
    pad = [(0, 0)] * (a.ndim - 2) + [(p + 1, p), (p + 1, p)]
    c = np.pad(a, pad, mode="edge").cumsum(-2).cumsum(-1)
    return (c[..., k:, k:] - c[..., :-k, k:] - c[..., k:, :-k] + c[..., :-k, :-k]) / (k * k)


def _alternatives(text: str, others: list[str]) -> list[str]:
    alts = {text[:j] + d + text[j + 1 :] for j, c in enumerate(text) if c.isdigit() for d in "0123456789"}
    alts |= {o for o in others if len(o) == len(text)}
    alts.discard(text)
    return sorted(alts)


def _svg_texts(svg_text: str) -> tuple[str, list[ET.Element]]:
    root = ET.fromstring(svg_text)
    bg = next((el.get("fill", "#ffffff") for el in root if el.tag == _NS + "rect"), "#ffffff")
    texts = [el for el in root.iter(_NS + "text") if any(c.isdigit() for c in (el.text or ""))]
    return bg, texts


def _candidate_inks(el: ET.Element, bg: str, cands: list[str], box: tuple[int, int, int, int]) -> np.ndarray:
    """Render every candidate string with the element's own attributes at its own (sub-pixel) position."""
    from xml.sax.saxutils import escape, quoteattr

    x0, y0, w, h = box
    x, y = float(el.get("x", 0)) - x0, float(el.get("y", 0)) - y0
    attrs = " ".join(f"{k}={quoteattr(v)}" for k, v in sorted(el.attrib.items()) if k not in ("x", "y"))
    body = "".join(f'<text x="{x}" y="{y + j * h}" {attrs}>{escape(c)}</text>' for j, c in enumerate(cands))
    H = h * len(cands)
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{H}" viewBox="0 0 {w} {H}">'
        f'<rect x="0" y="0" width="{w}" height="{H}" fill={quoteattr(bg)}/>{body}</svg>'
    )
    return (1.0 - _resvg(svg)).reshape(len(cands), h, w)


@lru_cache(maxsize=4)
def _label_models(
    svg_text: str,
) -> tuple[tuple[str, str, list[str], tuple[int, int, int, int], np.ndarray], ...]:
    """Per label: (text, position, candidates, PNG window y0,x0,h,w, blurred expected inks of all candidates).

    Depends on the SVG only, so the fault matrix reuses it for every faulted PNG of a scene.
    """
    bg, texts = _svg_texts(svg_text)
    labels = [el.text or "" for el in texts]
    ref_ink = np.pad(1.0 - render_reference(svg_text), _PAD)
    out = []
    for el in texts:
        text = el.text or ""
        size = float(el.get("font-size", 16))
        w, h = int(0.8 * size * len(text)) + 24, int(2 * size)
        x0, y0 = int(np.floor(float(el.get("x", 0)))) - w // 2, int(np.floor(float(el.get("y", 0)))) - h // 2
        cands = [text, *_alternatives(text, labels)]
        cand = _candidate_inks(el, bg, cands, (x0, y0, w, h))
        ys, xs = np.nonzero((cand > 0.1).any(axis=0))
        if len(ys) == 0:
            raise RendererUnavailable(
                f"reference renderer drew no glyphs for label {text!r} (fonts missing?)"
            )
        ya, yb, xa, xb = ys.min() - 2, ys.max() + 3, xs.min() - 2, xs.max() + 3
        # the reference patch minus the expected text, plus each candidate: what the PNG would look like
        r_patch = ref_ink[y0 + _PAD : y0 + _PAD + h, x0 + _PAD : x0 + _PAD + w]
        exp = _box((r_patch - cand[0])[None] + cand)[:, ya:yb, xa:xb]
        exp.setflags(write=False)
        where = f"({el.get('x')}, {el.get('y')})"
        out.append((text, where, cands, (y0 + _PAD + ya, x0 + _PAD + xa, yb - ya, xb - xa), exp))
    return tuple(out)


def check_labels(svg_text: str, png: np.ndarray) -> dict[str, Any]:
    """OCR-free label test: is each PNG label closer to its SVG text than to any confusable alternative?

    Returns ``{"issues": [...], "max_ratio": float, "n_labels": int}``; ratio = distance to the expected text /
    distance to the closest alternative (< 1 means the expected text explains the PNG best).
    """
    png_ink = _box(np.pad(1.0 - png, _PAD))
    issues: list[str] = []
    worst = 0.0
    models = _label_models(svg_text)
    for text, where, cands, (wy, wx, h, w), exp in models:
        n_strips = -(-w // STRIP)
        best = np.full((len(cands), n_strips), np.inf)
        for dy in range(-SHIFT_Y, SHIFT_Y + 1):
            for dx in range(-SHIFT_X, SHIFT_X + 1):
                p = png_ink[wy + dy : wy + dy + h, wx + dx : wx + dx + w]
                sq = ((p[None] - exp) ** 2).sum(axis=1)  # (n_cands, width)
                sq = np.pad(sq, ((0, 0), (0, n_strips * STRIP - w)))
                best = np.minimum(best, sq.reshape(len(cands), n_strips, STRIP).sum(axis=2))
        dist = best.sum(axis=1)
        j = int(np.argmin(dist[1:])) + 1
        ratio = float(dist[0] / dist[j]) if dist[j] > 0 else float("inf")
        worst = max(worst, ratio)
        if ratio >= 1.0:
            issues.append(
                f"label {text!r} at {where} reads at least as well as {cands[j]!r} (distance ratio {ratio:.2f})"
            )
    return {"issues": issues, "max_ratio": round(worst, 4), "n_labels": len(models)}


def check_image(svg_text: str, png: bytes, *, labels: bool = True, **kw: Any) -> dict[str, Any]:
    """Mask comparison of the whole drawing, then (if ``labels``) the label classification."""
    ref = render_reference(svg_text)
    lum = _luminance(Image.open(io.BytesIO(png)))
    out = compare(ref, lum, **kw)
    out["max_label_ratio"] = None
    if labels and ref.shape == lum.shape:
        lab = check_labels(svg_text, lum)
        out["issues"] = out["issues"] + lab["issues"]
        out["max_label_ratio"] = lab["max_ratio"]
        out["n_labels"] = lab["n_labels"]
    return out


def check_dataset(root: Path) -> dict[str, Any]:
    """Check every public image of an exported dataset against its scene's SVG. Deterministic output."""
    version = renderer_version()
    if version is None:
        raise RendererUnavailable(MISSING_DEPENDENCY)
    issues: list[str] = []
    pub = [json.loads(x) for x in (root / "public/tasks.jsonl").read_text().splitlines() if x.strip()]
    priv = [json.loads(x) for x in (root / "private/tasks.jsonl").read_text().splitlines() if x.strip()]
    scene_of: dict[str, set[str]] = {}
    for r in priv:
        scene_of.setdefault(r["image"], set()).add(r["scene_id"])
    images = sorted({r["image"] for r in pub})
    per_image: list[dict[str, Any]] = []
    for img in images:
        sids = sorted(scene_of.get(img, set()))
        if len(sids) != 1:
            issues.append(f"{img}: maps to {len(sids)} scenes in private/tasks.jsonl")
            continue
        svg_p, png_p = root / "private/svg" / f"{sids[0]}.svg", root / "public" / img
        if not svg_p.exists() or not png_p.exists():
            issues.append(f"{img}: missing {'SVG' if not svg_p.exists() else 'PNG'}")
            continue
        res = check_image(svg_p.read_text(), png_p.read_bytes())
        per_image.append(
            {
                "image": img,
                "scene_id": sids[0],
                "max_missing_component": res["max_missing"],
                "max_extra_component": res["max_extra"],
                "max_label_ratio": res["max_label_ratio"],
                "labels_checked": res.get("n_labels", 0),
                "issues": res["issues"],
            }
        )
        issues += [f"{img} ({sids[0]}): {m}" for m in res["issues"]]
    flagged = sum(1 for p in per_image if p["issues"])
    mm = [p["max_missing_component"] or 0 for p in per_image]
    me = [p["max_extra_component"] or 0 for p in per_image]
    lr = [p["max_label_ratio"] or 0.0 for p in per_image]
    return {
        "summary": {
            "ok": not issues,
            "images_checked": len(per_image),
            "images_flagged": flagged,
            "n_issues": len(issues),
            "largest_missing_component_px": max(mm, default=0),
            "largest_extra_component_px": max(me, default=0),
            "labels_checked": sum(p["labels_checked"] for p in per_image),
            "largest_label_distance_ratio": max(lr, default=0.0),
        },
        "method": {
            "reference_renderer": f"resvg (resvg-py {version}), fonts: assets/fonts only",
            "ink_luminance": INK,
            "faint_luminance": FAINT,
            "radius_px": RADIUS,
            "min_component_px": MIN_COMPONENT,
            "label_blur_px": BLUR,
            "label_strip_px": STRIP,
            "label_shift_px": [SHIFT_X, SHIFT_Y],
            "label_flag_if_ratio_at_least": 1.0,
        },
        "issues": issues,
        "images": per_image,
    }
