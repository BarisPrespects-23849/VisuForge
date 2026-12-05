"""Counterfactual pair generation.

Sensitivity pairs (answer MUST change): the layout, arrowheads and style are frozen and exactly one
semantic element changes:
  toggle_gate   - one valve/pump flips state (only that symbol's pixels change)
  reverse_pipe  - one pipe's direction flips (only its arrowhead changes)
  remove_pipe   - one pipe is deleted (only that pipe and its arrowhead disappear)
A pair is emitted only if (1) both scenes pass all render validators, (2) the Solver-A answers differ,
and (3) the pixel
difference between the two PNGs lies inside the mutated element's region (localisation check).
Each member is then verified by Solver B on its own reconstructed SVG; a disagreeing member is
written as quarantined (never silently dropped or fixed).

Invariance pairs (answer MUST NOT change): identical graph and states, different presentation:
  relayout      - a different layout attempt (positions, routing, crossings, distractor placement)
  restyle       - a different non-semantic palette (same geometry)
Questions are worded identically within a pair.
"""

from __future__ import annotations

import hashlib
from collections import Counter
from typing import Any

import numpy as np

from visuforge.dataset import (
    DatasetWriter,
    PairInfo,
    RenderedScene,
    make_record,
    render_and_validate,
    task_id,
)
from visuforge.generate import SYMBOL_HALF_WIDTH, GenerationError, derive_seed, generate_scene, scene_hash
from visuforge.questions import Family
from visuforge.render.primitives import ARROW_LEN, RenderError, arrow_positions
from visuforge.scene import GATE_STATES, Mutation, Scene
from visuforge.solvers import primary
from visuforge.tasks import Candidate, enumerate_candidates
from visuforge.validate.pixels import pixel_diff_bbox

SENSITIVITY_KINDS = ("toggle_gate", "reverse_pipe", "remove_pipe")
INVARIANCE_KINDS = ("relayout", "restyle")
PAIR_FAMILIES = [
    Family.FLOW,
    Family.REACH,
    Family.ISOLATION,
    Family.BOTTLENECK,
    Family.ROUTE,
]  # count is opt-in


def _freeze(scene: Scene) -> Scene:
    s = scene.model_copy(deep=True)
    s.arrows = arrow_positions(scene)
    s.scene_id = scene_hash(s)
    return s


def _finish(s: Scene, kind: str, target: str | None, parent: Scene) -> Scene:
    s.mutation = Mutation(kind=kind, target=target or "", parent_scene_id=parent.scene_id)
    s.scene_id = scene_hash(s)
    return s


def mutate(base: Scene, kind: str, target: str) -> tuple[Scene, tuple[float, float, float, float]]:
    """Apply one semantic mutation to a frozen base scene. Returns (variant, expected pixel region)."""
    s = base.model_copy(deep=True)
    assert s.arrows is not None
    if kind == "toggle_gate":
        nodes = []
        region = None
        for n in s.nodes:
            if n.id == target:
                passing, blocking = GATE_STATES[n.type]
                n = n.model_copy(update={"state": blocking if n.state == passing else passing})
                hw = SYMBOL_HALF_WIDTH[n.type]
                region = (n.pos[0] - hw - 4, n.pos[1] - 24, n.pos[0] + hw + 4, n.pos[1] + 24)
            nodes.append(n)
        s.nodes = nodes
    elif kind == "reverse_pipe":
        pipes = []
        for p in s.pipes:
            if p.id == target:
                p = p.model_copy(update={"src": p.dst, "dst": p.src, "route": list(reversed(p.route))})
            pipes.append(p)
        s.pipes = pipes
        cx, cy, d = s.arrows[target]
        s.arrows = {**s.arrows, target: (cx, cy, {"E": "W", "W": "E", "N": "S", "S": "N"}[d])}
        r = ARROW_LEN
        region = (cx - r, cy - r, cx + r, cy + r)
    elif kind == "remove_pipe":
        route = next(p.route for p in s.pipes if p.id == target)
        s.pipes = [p for p in s.pipes if p.id != target]
        s.crossings = [c for c in s.crossings if target not in c.pipes]
        s.arrows = {k: v for k, v in s.arrows.items() if k != target}
        xs = [x for x, _ in route]
        ys = [y for _, y in route]
        region = (min(xs) - 12, min(ys) - 12, max(xs) + 12, max(ys) + 12)
    else:
        raise ValueError(kind)
    assert region is not None
    return _finish(s, kind, target, base), region


def _inside(bbox, region) -> bool:
    return bbox[0] >= region[0] and bbox[1] >= region[1] and bbox[2] <= region[2] and bbox[3] <= region[3]


def _mutation_targets(scene: Scene, kind: str) -> list[str]:
    if kind == "toggle_gate":
        return sorted(n.id for n in scene.gates())
    if kind == "reverse_pipe":
        pumps = {n.id for n in scene.nodes if n.type.value == "pump"}
        return sorted(p.id for p in scene.pipes if p.src not in pumps and p.dst not in pumps)
    if kind == "remove_pipe":
        return sorted(p.id for p in scene.pipes)
    raise ValueError(kind)


def _pair_id(*parts: Any) -> str:
    return "pr_" + hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()[:12]


def _emit_pair(
    w: DatasetWriter,
    split: str,
    base_r: RenderedScene,
    var_r: RenderedScene,
    base_c: Candidate,
    var_c: Candidate,
    kind: str,
    pair_kind: str,
    target: str | None,
    extra_validation: dict[str, Any],
    quarantined: list,
) -> None:
    pid = _pair_id(base_r.scene.scene_id, var_r.scene.scene_id, base_c.spec.model_dump_json())
    for role, r, c in (("base", base_r, base_c), ("variant", var_r, var_c)):
        rel = w.add_scene(r)
        rec = make_record(
            r,
            c,
            split,
            rel,
            PairInfo(pair_id=pid, role=role, kind=pair_kind, mutation=kind, mutation_target=target),
        )
        rec.task_id = task_id(r.scene.scene_id, c.spec, salt=pid)
        rec.validation.update(extra_validation)
        if rec.validation["status"] != "accepted":
            quarantined.append({"task_id": rec.task_id, "validation": rec.validation})
        w.records.append(rec)


def add_pairs(
    w: DatasetWriter, cfg: dict[str, Any], split: str, rejections: Counter, quarantined: list
) -> None:
    master = int(cfg.get("master_seed", 0))
    levels = [int(x) for x in cfg.get("levels", [2, 3, 4])]
    n_sens = int(cfg.get("sensitivity_pairs", 0))
    n_inv = int(cfg.get("invariance_pairs", 0))
    fam_cycle = [Family(f) for f in cfg.get("families", [f.value for f in PAIR_FAMILIES])]
    made_s = made_i = 0
    attempt = 0
    kind_counts: Counter[str] = Counter()
    fam_counts: Counter[str] = Counter()
    flow_yes = flow_no = 0
    inv_yes = inv_no = 0  # invariance pairs are balanced separately from sensitivity pairs
    while (made_s < n_sens or made_i < n_inv) and attempt < 40 * (n_sens + n_inv + 1):
        level = levels[attempt % len(levels)]
        seed = derive_seed(master, split, "cf", level, attempt)
        attempt += 1
        rng = np.random.default_rng(seed)
        try:
            base = _freeze(generate_scene(seed, level))
            base_r = render_and_validate(base)
        except (GenerationError, RenderError):
            rejections["cf_base_generation"] += 1
            continue
        if base_r.issues:
            rejections["cf_base_render_validation"] += 1
            continue
        cands = enumerate_candidates(base, fam_cycle)
        if not cands:
            continue
        want_sens = made_s < n_sens and (made_i >= n_inv or made_s * max(n_inv, 1) <= made_i * max(n_sens, 1))
        if want_sens:
            # least-used mutation kind first, then least-used family
            kinds = sorted(SENSITIVITY_KINDS, key=lambda k: (kind_counts[k], SENSITIVITY_KINDS.index(k)))
            done = False
            for kind in kinds:
                targets = _mutation_targets(base, kind)
                for ti in rng.permutation(len(targets)).tolist():
                    target = targets[ti]
                    var, region = mutate(base, kind, target)
                    ok, why = _semantic_ok(var)
                    if not ok:
                        rejections[f"cf_{why}"] += 1
                        continue
                    changed = []
                    for c in cands:
                        va = primary.solve(var, c.spec)
                        if va is None:
                            continue
                        from visuforge.questions import ANSWER_TYPE, canonical

                        va = canonical(va, ANSWER_TYPE[c.spec.family])
                        if va != c.answer:
                            changed.append((c, va))
                    if not changed:
                        continue
                    # balance families and yes/no for flow
                    changed.sort(
                        key=lambda cv: (fam_counts[cv[0].spec.family.value], cv[0].spec.model_dump_json())
                    )
                    if any(c.spec.family == Family.FLOW for c, _ in changed):
                        want_yes = flow_yes <= flow_no
                        pref = [
                            cv
                            for cv in changed
                            if cv[0].spec.family != Family.FLOW or bool(cv[0].answer) == want_yes
                        ]
                        changed = pref or changed
                    c, va = changed[0]
                    try:
                        var_r = render_and_validate(var)
                    except RenderError:
                        rejections["cf_variant_render_error"] += 1
                        continue
                    if var_r.issues:
                        rejections["cf_variant_render_validation"] += 1
                        continue
                    diff = pixel_diff_bbox(base_r.png, var_r.png)
                    localised = diff is not None and _inside(diff, region)
                    if not localised:
                        rejections["cf_not_localised"] += 1
                        continue
                    var_c = _variant_candidate(var, c, va)
                    _emit_pair(
                        w,
                        split,
                        base_r,
                        var_r,
                        c,
                        var_c,
                        kind,
                        "sensitivity",
                        target,
                        {
                            "pixel_diff_bbox": list(diff),
                            "expected_region": list(region),
                            "localised": True,
                            "answer_changed": True,
                        },
                        quarantined,
                    )
                    kind_counts[kind] += 1
                    fam_counts[c.spec.family.value] += 1
                    if c.spec.family == Family.FLOW:
                        flow_yes += bool(c.answer)
                        flow_no += not bool(c.answer)
                    made_s += 1
                    done = True
                    break
                if done:
                    break
        elif made_i < n_inv:
            kind = INVARIANCE_KINDS[made_i % len(INVARIANCE_KINDS)]
            try:
                if kind == "relayout":
                    var = generate_scene(seed, level, layout_offset=100)
                    var = _freeze(var)
                else:
                    var = base.model_copy(deep=True)
                    var.render = var.render.model_copy(
                        update={"style": ("blueprint", "warm")[made_i // 2 % 2]}
                    )
                var = _finish(var, kind, None, base)
                var_r = render_and_validate(var)
            except (GenerationError, RenderError):
                rejections[f"cf_{kind}_failed"] += 1
                continue
            if var_r.issues or var_r.png_sha256 == base_r.png_sha256:
                rejections[f"cf_{kind}_invalid"] += 1
                continue
            # prefer trap items: they are where presentation could plausibly mislead
            # (flow traps are always "no" because misreadings only add connectivity, so balance yes/no first)
            want_yes = inv_yes <= inv_no
            balanced = [c for c in cands if c.spec.family != Family.FLOW or bool(c.answer) == want_yes]
            pool = sorted(
                balanced or cands,
                key=lambda c: (-len(c.traps), fam_counts[c.spec.family.value], c.spec.model_dump_json()),
            )
            c = pool[int(rng.integers(min(len(pool), 5)))]
            va = primary.solve(var, c.spec)
            from visuforge.questions import ANSWER_TYPE, canonical

            if va is None or canonical(va, ANSWER_TYPE[c.spec.family]) != c.answer:
                rejections["cf_invariance_answer_changed"] += 1  # would indicate a bug; logged
                continue
            var_c = _variant_candidate(var, c, c.answer)
            if c.spec.family == Family.FLOW:
                inv_yes += bool(c.answer)
                inv_no += not bool(c.answer)
            _emit_pair(
                w,
                split,
                base_r,
                var_r,
                c,
                var_c,
                kind,
                "invariance",
                None,
                {"answer_changed": False},
                quarantined,
            )
            fam_counts[c.spec.family.value] += 1
            made_i += 1
    if made_s < n_sens:
        rejections["cf_sensitivity_shortfall"] += n_sens - made_s
    if made_i < n_inv:
        rejections["cf_invariance_shortfall"] += n_inv - made_i


def _semantic_ok(var: Scene) -> tuple[bool, str]:
    # a variant must stay a well-formed scene: every component still touches at least one pipe
    touched = {p.src for p in var.pipes} | {p.dst for p in var.pipes}
    if any(n.id not in touched for n in var.nodes):
        return False, "orphan_component"
    return True, ""


def _variant_candidate(var: Scene, base_c: Candidate, answer) -> Candidate:
    """Recompute traps/misreadings on the variant for the same question spec."""
    for c in enumerate_candidates(var, [base_c.spec.family]):
        if c.spec == base_c.spec:
            return c
    # question may not be enumerated on the variant (e.g. a src lost its outgoing pipe): build directly
    from visuforge.questions import ANSWER_TYPE, canonical

    c = Candidate(base_c.spec, canonical(answer, ANSWER_TYPE[base_c.spec.family]))
    for m in primary.MISREADINGS:
        ma = primary.solve(var, c.spec, misreading=m)
        ma = canonical(ma, ANSWER_TYPE[c.spec.family]) if ma is not None else None
        c.misread_answers[m] = ma
        if ma is not None and ma != c.answer:
            c.traps.append(m)
    return c


# --------------------------------------------------------------------------- Directional Shortcut Challenge (ADR-010)
# Opt-in. reverse_pipe sensitivity pairs where only one arrowhead changes (so any arrow-blind reader answers both
# members identically), and ``reorient`` invariance pairs: the identical graph, labels and states drawn with each
# band mirrored or rotated (a layout-prior reader changes its answer; a correct reader does not).


def _route_pipes(scene: Scene, src_label: str, dst_label: str) -> list[str]:
    import networkx as nx

    g = nx.DiGraph()
    for p in scene.pipes:
        g.add_edge(p.src, p.dst, pid=p.id)
    path = nx.shortest_path(g, scene.by_label(src_label).id, scene.by_label(dst_label).id)
    return [g.edges[u, v]["pid"] for u, v in zip(path, path[1:], strict=False)]


def _emit_challenge_pair(
    w, split, base_r, var_r, base_c, var_c, kind, pair_kind, target, extra, meta, quarantined
):
    pid = _pair_id(base_r.scene.scene_id, var_r.scene.scene_id, base_c.spec.model_dump_json())
    for role, r, c in (("base", base_r, base_c), ("variant", var_r, var_c)):
        rel = w.add_scene(r)
        rec = make_record(
            r,
            c,
            split,
            rel,
            PairInfo(pair_id=pid, role=role, kind=pair_kind, mutation=kind, mutation_target=target),
            extra_derivation={"challenge": {**meta, "plan": r.scene.layout_plan}},
        )
        rec.task_id = task_id(r.scene.scene_id, c.spec, salt=pid)
        rec.validation.update(extra)
        if rec.validation["status"] != "accepted":
            quarantined.append({"task_id": rec.task_id, "validation": rec.validation})
        w.records.append(rec)


def add_challenge_pairs(
    w: DatasetWriter, ch: dict[str, Any], master: int, split: str, rejections: Counter, quarantined: list
) -> None:
    from visuforge.generate import generate_challenge_scene
    from visuforge.questions import QuestionSpec
    from visuforge.tasks import challenge_band, challenge_candidate, flowing_pairs

    max_cross = int(ch.get("max_crossings", 0))
    tries = int(ch.get("max_attempts", 40))
    for i, item in enumerate(ch.get("sensitivity", [])):
        plan, band = item["plan"], int(item.get("band", 0))
        done = False
        for attempt in range(tries):
            seed = derive_seed(master, split, "challenge-sens", i, attempt)
            rng = np.random.default_rng(seed)
            try:
                base = _freeze(generate_challenge_scene(seed, plan, max_crossings=max_cross))
                base_r = render_and_validate(base)
            except (GenerationError, RenderError):
                rejections["cf_base_generation"] += 1
                continue
            if base_r.issues:
                rejections["cf_base_render_validation"] += 1
                continue
            pairs = flowing_pairs(base, band)
            allowed = set(_mutation_targets(base, "reverse_pipe"))
            for pi in rng.permutation(len(pairs)).tolist():
                a, b = pairs[pi]
                targets = [t for t in _route_pipes(base, a, b) if t in allowed]
                if not targets:
                    continue
                target = targets[int(rng.integers(len(targets)))]
                var, region = mutate(base, "reverse_pipe", target)
                spec = QuestionSpec(family=Family.FLOW, src=a, dst=b)
                base_c = challenge_candidate(base, spec)
                var_c = challenge_candidate(var, spec)
                if base_c is None or var_c is None or base_c.answer == var_c.answer:
                    continue
                try:
                    var_r = render_and_validate(var)
                except RenderError:
                    rejections["cf_variant_render_error"] += 1
                    continue
                if var_r.issues:
                    rejections["cf_variant_render_validation"] += 1
                    continue
                diff = pixel_diff_bbox(base_r.png, var_r.png)
                if diff is None or not _inside(diff, region):
                    rejections["cf_not_localised"] += 1
                    continue
                o, fan, shape = parse_band(base, band)
                _emit_challenge_pair(
                    w,
                    split,
                    base_r,
                    var_r,
                    base_c,
                    var_c,
                    "reverse_pipe",
                    "sensitivity",
                    target,
                    {
                        "pixel_diff_bbox": list(diff),
                        "expected_region": list(region),
                        "localised": True,
                        "answer_changed": True,
                    },
                    {"band": band, "band_orient": o, "band_fan": fan, "shape": shape},
                    quarantined,
                )
                done = True
                break
            if done:
                break
        if not done:
            rejections["cf_sensitivity_shortfall"] += 1
    for i, item in enumerate(ch.get("invariance", [])):
        plan, vplan = item["plan"], item["variant_plan"]
        band = int(item.get("band", 0))
        want_yes = bool(item.get("answer", "yes") == "yes")
        done = False
        for attempt in range(tries):
            seed = derive_seed(master, split, "challenge-inv", i, attempt)
            rng = np.random.default_rng(seed)
            try:
                base = _freeze(generate_challenge_scene(seed, plan, max_crossings=max_cross))
                var = _freeze(generate_challenge_scene(seed, vplan, max_crossings=max_cross))
                var = _finish(var, "reorient", None, base)
                base_r, var_r = render_and_validate(base), render_and_validate(var)
            except (GenerationError, RenderError):
                rejections["cf_reorient_failed"] += 1
                continue
            if base_r.issues or var_r.issues:
                rejections["cf_reorient_invalid"] += 1
                continue
            pairs = flowing_pairs(base, band)
            if not pairs:
                rejections["cf_reorient_no_flowing_pair"] += 1
                continue
            a, b = pairs[int(rng.integers(len(pairs)))]
            spec = QuestionSpec(family=Family.FLOW, src=a if want_yes else b, dst=b if want_yes else a)
            base_c, var_c = challenge_candidate(base, spec), challenge_candidate(var, spec)
            if base_c is None or var_c is None or base_c.answer != var_c.answer:
                rejections["cf_invariance_answer_changed"] += 1  # would indicate a bug; logged
                continue
            assert challenge_band(var, var.by_label(spec.src).id) == band
            o, fan, shape = parse_band(base, band)
            vo = parse_band(var, band)[0]
            _emit_challenge_pair(
                w,
                split,
                base_r,
                var_r,
                base_c,
                var_c,
                "reorient",
                "invariance",
                None,
                {"answer_changed": False},
                {"band": band, "band_orient": o, "variant_band_orient": vo, "band_fan": fan, "shape": shape},
                quarantined,
            )
            done = True
            break
        if not done:
            rejections["cf_invariance_shortfall"] += 1


def parse_band(scene: Scene, band: int) -> tuple[str, str, str]:
    from visuforge.generate import parse_plan

    return parse_plan(scene.layout_plan or "")[band]
