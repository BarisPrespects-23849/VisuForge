"""Fault injection: deliberately corrupt a valid dataset and record which validators detect it.

This is *software* mutation testing of our validators (distinct from the benchmark's semantic
counterfactual mutations). Each fault copies a known-good dataset, corrupts it the way a real bug
would, then re-hashes the manifest so that detection must come from a semantic check, not from a
checksum mismatch. The resulting matrix is committed as evidence (evidence/fault_matrix.json).
"""

from __future__ import annotations

import hashlib
import io
import json
import re
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, PngImagePlugin

from visuforge.dataset import render_and_validate
from visuforge.render.primitives import build_display_list
from visuforge.render.raster import pixel_sha256, png_bytes, rasterize
from visuforge.render.svg import to_svg
from visuforge.scene import NodeType, Scene, State
from visuforge.validate.dataset import validate_dataset


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _records(root: Path) -> list[dict]:
    return [json.loads(x) for x in (root / "private/tasks.jsonl").read_text().splitlines()]


def _write_records(root: Path, recs: list[dict]) -> None:
    (root / "private/tasks.jsonl").write_text(
        "".join(json.dumps(r, separators=(",", ":")) + "\n" for r in recs)
    )


def rehash(root: Path) -> None:
    m = json.loads((root / "manifest.json").read_text())
    m["hashes"]["private_tasks"] = _sha((root / "private/tasks.jsonl").read_bytes())
    m["hashes"]["public_tasks"] = _sha((root / "public/tasks.jsonl").read_bytes())
    (root / "manifest.json").write_text(json.dumps(m, indent=2, sort_keys=True) + "\n")


def _scene(root: Path, sid: str) -> Scene:
    return Scene.model_validate_json((root / "private/scenes" / f"{sid}.json").read_text())


def _rerender(root: Path, scene: Scene, keep_ids: bool = True) -> None:
    """Simulate a generator/renderer bug: write the corrupted scene and its faithful re-render."""
    sid = scene.scene_id
    (root / "private/scenes" / f"{sid}.json").write_text(scene.model_dump_json(indent=1))
    dl = build_display_list(scene)
    (root / "private/svg" / f"{sid}.svg").write_text(to_svg(dl))
    png = png_bytes(rasterize(dl))
    recs = _records(root)
    for r in recs:
        if r["scene_id"] == sid:
            (root / "public" / r["image"]).write_bytes(png)
            r["image_sha256"] = pixel_sha256(png)
            # keep filename (the image path is part of the public file); leakage check will flag content mismatch
    _write_records(root, recs)


def _first(recs, pred):
    for r in recs:
        if pred(r):
            return r
    raise LookupError("no record matches fault precondition")


# --------------------------------------------------------------------------------------------- faults
def f_wrong_reference(root: Path) -> str:
    recs = _records(root)
    r = _first(recs, lambda r: r["family"] == "flow" and not r["pair"])
    r["reference"] = not r["reference"]
    _write_records(root, recs)
    return f"flipped flow reference of {r['task_id']}"


def f_wrong_set_reference(root: Path) -> str:
    recs = _records(root)
    r = _first(recs, lambda r: r["family"] == "reach_set" and not r["pair"])
    r["reference"] = sorted(set(r["reference"]) | {"TK-000"}) if r["reference"] else ["TK-000"]
    _write_records(root, recs)
    return f"added bogus tank to reach_set reference of {r['task_id']}"


def f_reversed_edge_in_scene(root: Path) -> str:
    recs = _records(root)
    sid = _first(recs, lambda r: not r["pair"])["scene_id"]
    s = _scene(root, sid)
    p = s.pipes[0]
    s.pipes[0] = p.model_copy(update={"src": p.dst, "dst": p.src, "route": list(reversed(p.route))})
    (root / "private/scenes" / f"{sid}.json").write_text(s.model_dump_json(indent=1))
    return f"reversed pipe {p.id} in scene JSON only (render unchanged)"


def f_valve_state_flipped_in_scene(root: Path) -> str:
    recs = _records(root)
    for r in recs:
        s = _scene(root, r["scene_id"])
        v = next((n for n in s.nodes if n.type == NodeType.VALVE), None)
        if v:
            i = s.nodes.index(v)
            s.nodes[i] = v.model_copy(
                update={"state": State.OPEN if v.state == State.CLOSED else State.CLOSED}
            )
            (root / "private/scenes" / f"{s.scene_id}.json").write_text(s.model_dump_json(indent=1))
            return f"flipped valve {v.label} in scene JSON only"
    raise LookupError


def f_valve_state_flipped_in_svg(root: Path) -> str:
    recs = _records(root)
    sid = _first(recs, lambda r: not r["pair"])["scene_id"]
    p = root / "private/svg" / f"{sid}.svg"
    svg = p.read_text()
    # flip the fill of the first valve (a <g> with two polygons + text)
    m = re.search(r"<g>\s*<polygon[^>]*/>\s*<polygon[^>]*/>\s*<text", svg)
    if not m:
        raise LookupError("no valve in svg")
    block = m.group(0)
    fills = re.findall(r'fill="(#[0-9a-f]{6})"', block)
    dark, light = "#111111", "#ffffff"
    new_fill = light if fills and fills[0] == dark else dark
    nb = re.sub(r'fill="#[0-9a-f]{6}"', f'fill="{new_fill}"', block)
    p.write_text(svg.replace(block, nb, 1))
    return "flipped first valve fill in SVG only"


def f_closed_valve_painted_open_in_png(root: Path) -> str:
    recs = _records(root)
    for r in recs:
        s = _scene(root, r["scene_id"])
        v = next((n for n in s.nodes if n.type == NodeType.VALVE and n.state == State.CLOSED), None)
        if v:
            ip = root / "public" / r["image"]
            img = Image.open(ip).convert("RGB")
            d = ImageDraw.Draw(img)
            x, y = v.pos
            for sx in (-1, 1):
                d.polygon([(x + sx * 15, y - 8), (x + sx * 15, y + 8), (x + sx * 3, y)], fill="white")
            data = png_bytes(img)
            ip.write_bytes(data)
            for rr in recs:
                if rr["image"] == r["image"]:
                    rr["image_sha256"] = pixel_sha256(data)
            _write_records(root, recs)
            return f"painted closed valve {v.label} as open in PNG only"
    raise LookupError


def f_missing_label_in_svg(root: Path) -> str:
    recs = _records(root)
    sid = recs[0]["scene_id"]
    p = root / "private/svg" / f"{sid}.svg"
    svg = p.read_text()
    m = re.search(r"\s*<text[^>]*font-weight=\"bold\"[^>]*>(TK|XV|P)-\d{3}</text>", svg)
    p.write_text(svg.replace(m.group(0), "", 1))
    return "deleted a component label from the SVG"


def f_junction_dot_dropped_in_svg(root: Path) -> str:
    recs = _records(root)
    for r in recs:
        p = root / "private/svg" / f"{r['scene_id']}.svg"
        svg = p.read_text()
        m = re.search(r"<g>\s*<circle[^>]*r=\"7\"[^>]*/>\s*</g>", svg)
        if m:
            p.write_text(svg.replace(m.group(0), "<g></g>", 1).replace("<g></g>", "", 1))
            return "removed a junction dot from the SVG"
    raise LookupError


def f_junction_dot_erased_in_png(root: Path) -> str:
    recs = _records(root)
    for r in recs:
        s = _scene(root, r["scene_id"])
        j = next((n for n in s.nodes if n.type == NodeType.JUNCTION), None)
        if j:
            ip = root / "public" / r["image"]
            img = Image.open(ip).convert("RGB")
            ImageDraw.Draw(img).ellipse(
                [j.pos[0] - 8, j.pos[1] - 8, j.pos[0] + 8, j.pos[1] + 8], fill="white"
            )
            data = png_bytes(img)
            ip.write_bytes(data)
            for rr in recs:
                if rr["image"] == r["image"]:
                    rr["image_sha256"] = pixel_sha256(data)
            _write_records(root, recs)
            return "erased a junction dot in the PNG only"
    raise LookupError


def f_clipped_component(root: Path) -> str:
    recs = _records(root)
    sid = _first(recs, lambda r: not r["pair"])["scene_id"]
    s = _scene(root, sid)
    t = next(n for n in s.nodes if n.type == NodeType.TANK)
    w = s.render.canvas[0]
    dx = w - 10 - t.pos[0]
    i = s.nodes.index(t)
    s.nodes[i] = t.model_copy(update={"pos": (t.pos[0] + dx, t.pos[1])})
    # move the touching pipe ends with it so the drawing stays connected, i.e. a pure layout bug
    pipes = []
    for p in s.pipes:
        r = list(p.route)
        if p.src == t.id:
            r[0] = (r[0][0] + dx, r[0][1])
        if p.dst == t.id:
            r[-1] = (r[-1][0] + dx, r[-1][1])
        pipes.append(p.model_copy(update={"route": r}))
    s.pipes = pipes
    _rerender(root, s)
    return f"moved {t.label} to the canvas edge (layout bug) and re-rendered"


def f_dot_on_crossing(root: Path) -> str:
    recs = _records(root)
    for r in recs:
        s = _scene(root, r["scene_id"])
        if s.crossings:
            c = s.crossings[0]
            p = root / "private/svg" / f"{s.scene_id}.svg"
            svg = p.read_text()
            dot = f'  <g>\n    <circle cx="{c.at[0]}" cy="{c.at[1]}" r="7" fill="#1a1a1a" stroke="none" stroke-width="0"/>\n  </g>\n'
            p.write_text(svg.replace("</svg>", dot + "</svg>"))
            ip = root / "public" / r["image"]
            img = Image.open(ip).convert("RGB")
            ImageDraw.Draw(img).ellipse([c.at[0] - 7, c.at[1] - 7, c.at[0] + 7, c.at[1] + 7], fill="#1a1a1a")
            data = png_bytes(img)
            ip.write_bytes(data)
            for rr in recs:
                if rr["image"] == r["image"]:
                    rr["image_sha256"] = pixel_sha256(data)
            _write_records(root, recs)
            return "drew a junction dot on an unconnected crossing (ambiguous crossing)"
    raise LookupError("no scene with crossings")


def f_duplicate_task_id(root: Path) -> str:
    recs = _records(root)
    recs.append(dict(recs[0]))
    _write_records(root, recs)
    return "duplicated a task record"


def f_corrupted_metadata(root: Path) -> str:
    recs = _records(root)
    del recs[0]["answer_type"]
    _write_records(root, recs)
    return "deleted answer_type from a record"


def f_bad_image_checksum(root: Path) -> str:
    recs = _records(root)
    recs[0]["image_sha256"] = "0" * 64
    _write_records(root, recs)
    return "wrong image checksum"


def f_question_text_mismatch(root: Path) -> str:
    recs = _records(root)
    r = _first(recs, lambda r: r["spec"].get("src"))
    other = "TK-999" if r["spec"]["src"] != "TK-999" else "TK-998"
    r["question"] = r["question"].replace(r["spec"]["src"], other)
    _write_records(root, recs)
    return "question text names a different tank than its spec"


def f_leak_reference_in_public(root: Path) -> str:
    p = root / "public/tasks.jsonl"
    lines = p.read_text().splitlines()
    obj = json.loads(lines[0])
    obj["reference"] = "yes"
    lines[0] = json.dumps(obj)
    p.write_text("\n".join(lines) + "\n")
    return "added a reference field to a public task"


def f_answer_in_png_metadata(root: Path) -> str:
    recs = _records(root)
    r = recs[0]
    ip = root / "public" / r["image"]
    img = Image.open(ip)
    info = PngImagePlugin.PngInfo()
    info.add_text("answer", json.dumps(r["reference"]))
    buf = io.BytesIO()
    img.save(buf, format="PNG", pnginfo=info)
    ip.write_bytes(buf.getvalue())
    for rr in recs:
        if rr["image"] == r["image"]:
            rr["image_sha256"] = pixel_sha256(buf.getvalue())
    _write_records(root, recs)
    return "embedded the answer in a PNG text chunk"


def f_answer_derived_filename(root: Path) -> str:
    recs = _records(root)
    r = recs[0]
    new = f"images/answer_{str(r['reference']).lower()}.png"
    (root / "public" / r["image"]).rename(root / "public" / new)
    pub = (root / "public/tasks.jsonl").read_text().replace(r["image"], new)
    (root / "public/tasks.jsonl").write_text(pub)
    for rr in recs:
        if rr["image"] == r["image"]:
            rr["image"] = new
    _write_records(root, recs)
    return "renamed an image to an answer-derived filename"


def f_sensitivity_pair_unchanged(root: Path) -> str:
    recs = _records(root)
    var = _first(
        recs, lambda r: r["pair"] and r["pair"]["kind"] == "sensitivity" and r["pair"]["role"] == "variant"
    )
    base = _first(
        recs,
        lambda r: (
            r["pair"] and r["pair"]["pair_id"] == var["pair"]["pair_id"] and r["pair"]["role"] == "base"
        ),
    )
    # point the variant at the base scene/image: the "mutation" is lost but records look plausible
    var["scene_id"], var["image"], var["image_sha256"] = base["scene_id"], base["image"], base["image_sha256"]
    var["reference"] = base["reference"]
    _write_records(root, recs)
    return "sensitivity pair whose variant is identical to its base (answer unchanged)"


def f_invariance_pair_changed(root: Path) -> str:
    recs = _records(root)
    var = _first(
        recs,
        lambda r: r["pair"] and r["pair"]["kind"] == "invariance" and r["pair"]["role"] == "variant",
    )
    ref = var["reference"]
    if isinstance(ref, bool):
        var["reference"] = not ref
    elif isinstance(ref, int):
        var["reference"] = ref + 1
    elif isinstance(ref, list):
        var["reference"] = sorted(set(ref) ^ {"TK-000"})
    else:
        var["reference"] = "XV-000"
    _write_records(root, recs)
    return "invariance pair whose variant answer differs"


def f_unanswerable_label(root: Path) -> str:
    recs = _records(root)
    r = _first(recs, lambda r: r["family"] == "flow" and not r["pair"])
    r["spec"]["dst"] = "TK-000"
    from visuforge.questions import QuestionSpec, render_question

    r["question"] = render_question(QuestionSpec.model_validate(r["spec"]))
    _write_records(root, recs)
    return "question refers to a tank that is not in the image"


@dataclass(frozen=True)
class Fault:
    name: str
    category: str
    fn: Callable[[Path], str]
    expected: tuple[str, ...]  # validator checks that should flag it (at least one must)


FAULTS: list[Fault] = [
    Fault(
        "wrong_reference_bool",
        "incorrect reference answer",
        f_wrong_reference,
        ("reference_solver_a", "reference_solver_b"),
    ),
    Fault(
        "wrong_reference_set",
        "incorrect reference answer",
        f_wrong_set_reference,
        ("reference_solver_a", "reference_solver_b"),
    ),
    Fault("reversed_edge_scene_only", "reversed graph edge", f_reversed_edge_in_scene, ("correspondence",)),
    Fault(
        "valve_flipped_scene_only",
        "incorrect valve state",
        f_valve_state_flipped_in_scene,
        ("correspondence",),
    ),
    Fault(
        "valve_flipped_svg_only",
        "broken image-scene correspondence",
        f_valve_state_flipped_in_svg,
        ("correspondence",),
    ),
    Fault(
        "valve_painted_png_only",
        "broken image-scene correspondence",
        f_closed_valve_painted_open_in_png,
        ("pixels",),
    ),
    Fault("missing_label_svg", "missing component label", f_missing_label_in_svg, ("geometry",)),
    Fault(
        "junction_dot_dropped_svg",
        "ambiguous crossing/junction",
        f_junction_dot_dropped_in_svg,
        ("geometry",),
    ),
    Fault(
        "junction_dot_erased_png", "ambiguous crossing/junction", f_junction_dot_erased_in_png, ("pixels",)
    ),
    Fault(
        "dot_on_crossing",
        "ambiguous crossing/junction",
        f_dot_on_crossing,
        ("correspondence", "pixels", "geometry"),
    ),
    Fault("clipped_component", "clipped component", f_clipped_component, ("geometry",)),
    Fault("duplicate_task_id", "duplicate task id", f_duplicate_task_id, ("unique_ids",)),
    Fault("corrupted_metadata", "corrupted metadata", f_corrupted_metadata, ("schema",)),
    Fault("bad_image_checksum", "corrupted metadata", f_bad_image_checksum, ("image_checksum",)),
    Fault("question_text_mismatch", "corrupted metadata", f_question_text_mismatch, ("question_text",)),
    Fault(
        "unanswerable_label",
        "insufficient visual evidence",
        f_unanswerable_label,
        ("answerability",),
    ),
    Fault("reference_leaked_public", "answer leakage", f_leak_reference_in_public, ("leakage",)),
    Fault("answer_in_png_metadata", "answer leakage", f_answer_in_png_metadata, ("pixels",)),
    Fault("answer_derived_filename", "answer leakage", f_answer_derived_filename, ("leakage",)),
    Fault(
        "sensitivity_pair_unchanged",
        "counterfactual answer did not change",
        f_sensitivity_pair_unchanged,
        ("counterfactual",),
    ),
    Fault(
        "invariance_pair_changed",
        "counterfactual invariance broken",
        f_invariance_pair_changed,
        ("counterfactual", "reference_solver_a"),
    ),
]


def run_fault_matrix(clean: Path, work: Path) -> dict[str, Any]:
    baseline = validate_dataset(clean)
    rows = []
    for f in FAULTS:
        d = work / f.name
        if d.exists():
            shutil.rmtree(d)
        shutil.copytree(clean, d)
        try:
            desc = f.fn(d)
        except LookupError as e:
            rows.append({"fault": f.name, "category": f.category, "applied": False, "note": str(e)})
            continue
        rehash(d)
        rep = validate_dataset(d)
        flagged = sorted(rep["summary"]["failed_checks"])
        detected = bool(set(flagged) & set(f.expected))
        rows.append(
            {
                "fault": f.name,
                "category": f.category,
                "applied": True,
                "description": desc,
                "expected_detectors": list(f.expected),
                "flagged_checks": flagged,
                "detected": detected,
                "example_issue": rep["issues"][0] if rep["issues"] else None,
            }
        )
        shutil.rmtree(d)
    applied = [r for r in rows if r["applied"]]
    return {
        "baseline_clean_ok": baseline["summary"]["ok"],
        "faults_total": len(rows),
        "faults_applied": len(applied),
        "faults_detected": sum(r["detected"] for r in applied),
        "detection_rate": round(sum(r["detected"] for r in applied) / max(1, len(applied)), 4),
        "rows": rows,
    }


__all__ = ["FAULTS", "rehash", "run_fault_matrix", "render_and_validate"]
