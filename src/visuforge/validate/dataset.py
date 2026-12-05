"""Re-validate an exported dataset using only the files on disk.

This is what `visuforge validate` runs and what the fault-injection suite attacks. Every check
recomputes from artifacts (scene JSON, SVG, PNG) rather than trusting stored flags.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from visuforge.questions import ANSWER_TYPE, canonical
from visuforge.reconstruct import ReconstructionError, reconstruct_svg
from visuforge.render.raster import pixel_sha256
from visuforge.scene import Scene
from visuforge.solvers import independent, primary
from visuforge.validate.correspondence import check_correspondence
from visuforge.validate.geometry import check_svg
from visuforge.validate.pixels import check_png

PUBLIC_KEYS = {"task_id", "image", "question", "answer_format"}
FORBIDDEN_PUBLIC_SUBSTRINGS = ("reference", "scene_id", "solver", "traps", "misread", 'answer":')


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _norm(v: Any) -> Any:
    return tuple(v) if isinstance(v, list) else v


def validate_dataset(root: Path, deep: bool = True) -> dict[str, Any]:
    issues: list[str] = []
    checks: Counter[str] = Counter()
    by_check: dict[str, list[str]] = defaultdict(list)

    def fail(check: str, msg: str) -> None:
        issues.append(f"[{check}] {msg}")
        by_check[check].append(msg)

    manifest_p = root / "manifest.json"
    priv_p = root / "private/tasks.jsonl"
    pub_p = root / "public/tasks.jsonl"
    for p in (manifest_p, priv_p, pub_p):
        if not p.exists():
            fail("structure", f"missing {p.relative_to(root)}")
    if issues:
        return _summary(issues, checks, by_check)

    try:
        manifest = json.loads(manifest_p.read_text())
    except json.JSONDecodeError as e:
        fail("schema", f"manifest.json unreadable: {e}")
        return _summary(issues, checks, by_check)
    priv_text, pub_text = priv_p.read_text(), pub_p.read_text()
    checks["manifest_hashes"] += 1
    if manifest.get("hashes", {}).get("private_tasks") != _sha(priv_text.encode()):
        fail("manifest_hashes", "private/tasks.jsonl does not match manifest hash")
    if manifest.get("hashes", {}).get("public_tasks") != _sha(pub_text.encode()):
        fail("manifest_hashes", "public/tasks.jsonl does not match manifest hash")
    scene_ids = sorted(p.stem for p in (root / "private/scenes").glob("*.json"))
    if manifest.get("hashes", {}).get("scenes") != _sha("".join(scene_ids).encode()):
        fail("manifest_hashes", "set of scene files does not match manifest hash")
    img_hashes = sorted(pixel_sha256(p.read_bytes()) for p in (root / "public/images").glob("*.png"))
    if manifest.get("hashes", {}).get("images") != _sha("".join(img_hashes).encode()):
        fail("manifest_hashes", "image contents do not match manifest hash")

    from visuforge.dataset import TaskRecord  # local import: avoid cycle

    records: list[TaskRecord] = []
    for i, line in enumerate(priv_text.splitlines()):
        checks["schema"] += 1
        try:
            records.append(TaskRecord.model_validate_json(line))
        except ValidationError as e:
            fail("schema", f"private line {i + 1}: {e.errors()[0]['msg']}")
    ids = Counter(r.task_id for r in records)
    checks["unique_ids"] += 1
    for tid, n in ids.items():
        if n > 1:
            fail("unique_ids", f"duplicate task_id {tid} x{n}")

    scenes: dict[str, Scene] = {}
    svgs: dict[str, str] = {}
    pngs: dict[str, bytes] = {}
    render_ok: dict[str, bool] = {}
    for r in records:
        if r.scene_id in scenes:
            continue
        sp = root / "private/scenes" / f"{r.scene_id}.json"
        vp = root / "private/svg" / f"{r.scene_id}.svg"
        checks["files"] += 1
        if not sp.exists() or not vp.exists():
            fail("files", f"scene/svg missing for {r.scene_id}")
            continue
        try:
            scenes[r.scene_id] = Scene.model_validate_json(sp.read_text())
        except ValidationError as e:
            fail("schema", f"scene {r.scene_id}: {e.errors()[0]['msg']}")
            continue
        svgs[r.scene_id] = vp.read_text()

    for r in records:
        ip = root / "public" / r.image
        checks["image_checksum"] += 1
        if not ip.exists():
            fail("files", f"{r.task_id}: image missing")
            continue
        data = pngs.get(r.image) or ip.read_bytes()
        pngs[r.image] = data
        if pixel_sha256(data) != r.image_sha256:
            fail("image_checksum", f"{r.task_id}: image sha256 mismatch")
        if Path(r.image).stem != r.image_sha256[:16]:
            fail("leakage", f"{r.task_id}: image filename is not content-derived")

    # render-level checks per scene (artifact-based)
    if deep:
        for sid, scene in scenes.items():
            svg = svgs[sid]
            img_rel = next(r.image for r in records if r.scene_id == sid)
            checks["geometry"] += 1
            g_issues, rg = check_svg(svg)
            for m in g_issues:
                fail("geometry", f"{sid}: {m}")
            if rg is None:
                render_ok[sid] = False
                continue
            checks["correspondence"] += 1
            c_issues = check_correspondence(scene, rg)
            for m in c_issues:
                fail("correspondence", f"{sid}: {m}")
            checks["pixels"] += 1
            p_issues = (
                check_png(pngs.get(img_rel, b""), rg, scene.render.canvas) if img_rel in pngs else ["no png"]
            )
            for m in p_issues:
                fail("pixels", f"{sid}: {m}")
            render_ok[sid] = not (g_issues or c_issues or p_issues)

    # answer-level checks: recompute both solvers
    for r in records:
        if r.scene_id not in scenes:
            continue
        atype = ANSWER_TYPE[r.family]
        ref = _norm(r.reference)
        # answerability first: every label the question names must be visible in the rendered image
        if deep and r.scene_id in svgs:
            checks["answerability"] += 1
            try:
                visible = set(reconstruct_svg(svgs[r.scene_id]).nodes)
                missing = [x for x in (r.spec.src, r.spec.dst, r.spec.gate) if x and x not in visible]
                if missing:
                    fail("answerability", f"{r.task_id}: labels {missing} not visible in image")
            except ReconstructionError:
                pass  # reported by geometry / reference_solver_b
        checks["reference_solver_a"] += 1
        try:
            a = primary.solve(scenes[r.scene_id], r.spec)
        except KeyError as e:
            fail("reference_solver_a", f"{r.task_id}: question references unknown label {e}")
            continue
        a = canonical(a, atype) if a is not None else None
        if a != ref:
            fail("reference_solver_a", f"{r.task_id}: stored reference {ref!r} != solver A {a!r}")
        if deep:
            checks["reference_solver_b"] += 1
            try:
                rg = reconstruct_svg(svgs[r.scene_id])
                missing = [x for x in (r.spec.src, r.spec.dst, r.spec.gate) if x and x not in rg.nodes]
                if missing:
                    fail("answerability", f"{r.task_id}: labels {missing} not visible in image")
                    continue
                b = independent.solve(rg, r.spec)
                b = canonical(b, atype) if b is not None else None
                if b != ref:
                    fail("reference_solver_b", f"{r.task_id}: stored reference {ref!r} != solver B {b!r}")
            except ReconstructionError as e:
                fail("reference_solver_b", f"{r.task_id}: reconstruction failed: {e}")
        checks["question_text"] += 1
        from visuforge.questions import render_question

        if render_question(r.spec) != r.question:
            fail("question_text", f"{r.task_id}: question text does not match its spec")

    # counterfactual pair semantics
    pairs: dict[str, list[Any]] = defaultdict(list)
    for r in records:
        if r.pair:
            pairs[r.pair.pair_id].append(r)
    for pid, members in pairs.items():
        checks["counterfactual"] += 1
        if len(members) != 2:
            fail("counterfactual", f"{pid}: has {len(members)} members")
            continue
        a, b = members
        if a.question != b.question:
            fail("counterfactual", f"{pid}: question wording differs within pair")
        same = _norm(a.reference) == _norm(b.reference)
        if a.pair.kind == "sensitivity" and same:
            fail("counterfactual", f"{pid}: sensitivity pair but answers are identical")
        if a.pair.kind == "invariance" and not same:
            fail("counterfactual", f"{pid}: invariance pair but answers differ")
        if a.scene_id == b.scene_id:
            fail("counterfactual", f"{pid}: both members use the same scene")

    # matched trap-control groups (H3): recomputed from Solver A's misreading mode, not trusted from stored tags
    groups: dict[str, list[Any]] = defaultdict(list)
    for r in records:
        if r.match:
            groups[r.match.group_id].append(r)
    for gid, members in groups.items():
        checks["matched_groups"] += 1
        roles = sorted(m.match.role for m in members)
        if roles != ["control", "trap"]:
            fail("matched_groups", f"{gid}: roles {roles}")
            continue
        t = next(m for m in members if m.match.role == "trap")
        c = next(m for m in members if m.match.role == "control")
        op = t.match.operator
        if c.match.operator != op or t.scene_id != c.scene_id or t.family != c.family:
            fail("matched_groups", f"{gid}: members differ in operator/scene/family")
            continue
        if t.scene_id not in scenes:
            continue
        atype = ANSWER_TYPE[t.family]
        for m, should_flip in ((t, True), (c, False)):
            try:
                truth = canonical(primary.solve(scenes[m.scene_id], m.spec), atype)
                mis = primary.solve(scenes[m.scene_id], m.spec, misreading=op)
                mis = canonical(mis, atype) if mis is not None else None
            except KeyError:
                fail("matched_groups", f"{gid}: unknown label")
                break
            if (mis is not None and mis != truth) != should_flip:
                fail(
                    "matched_groups",
                    f"{gid}: {m.match.role} {'is not' if should_flip else 'is'} flipped by {op}",
                )
        if set(c.traps) != set(t.traps) - {op}:
            fail("matched_groups", f"{gid}: control's tags differ from the trap's other tags")
        if t.family.value == "flow" and _norm(t.reference) != _norm(c.reference):
            fail("matched_groups", f"{gid}: flow trap and control have different answers")

    accepted = {r.task_id for r in records if r.validation.get("status") == "accepted"}
    for i, line in enumerate(pub_text.splitlines()):
        checks["leakage"] += 1
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            fail("schema", f"public line {i + 1} is not JSON")
            continue
        if set(obj) != PUBLIC_KEYS:
            fail("leakage", f"public line {i + 1} has keys {sorted(obj)}")
        low = line.lower()
        for s in FORBIDDEN_PUBLIC_SUBSTRINGS:
            if s in low:
                fail("leakage", f"public line {i + 1} contains '{s}'")
        if obj.get("task_id") not in accepted:
            fail("leakage", f"public task {obj.get('task_id')} is not an accepted private task")
    return _summary(issues, checks, by_check)


def _summary(issues, checks, by_check) -> dict[str, Any]:
    return {
        "summary": {
            "ok": not issues,
            "n_issues": len(issues),
            "checks_run": dict(sorted(checks.items())),
            "failed_checks": {k: len(v) for k, v in sorted(by_check.items())},
        },
        "issues": issues,
        "by_check": dict(by_check),
    }
